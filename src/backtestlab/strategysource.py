from dataclasses import dataclass
from typing import Any

from backtestlab.arguments import Options
from backtestlab.errors import SettingsError
from backtestlab.repofetch import checkedOutRepo, findStrategyFile, parseRepo, pathInRepo
from backtestlab.userstrategy import loadStrategyClass


# the strategy class to run, its name, and the pinned repository text when it came from GitHub
@dataclass(frozen=True)
class ChosenStrategy:
    name: str
    strategyClass: Any
    pinned: str | None


# stop early when the options that pick the strategy don't fit together
def checkSource(options: Options, registry: dict[str, Any]) -> None:
    name, path = options.get("--strategy"), options.get("--strategy-file")
    repo = options.get("--strategy-repo")
    if name is None and path is None and repo is None:
        valid = ", ".join(registry)
        raise SettingsError(
            f"--strategy is needed. Valid strategies: {valid}. "
            "Or give your own file with --strategy-file."
        )
    if name is not None and (path is not None or repo is not None):
        raise SettingsError("give one of --strategy and --strategy-file or --strategy-repo.")
    if repo is not None and "--trust" not in options.flags:
        raise SettingsError(
            "--strategy-repo runs code from the repository on this computer. Read the code "
            "first, and add --trust when you are sure about it."
        )
    if options.get("--class") is not None and path is None and repo is None:
        raise SettingsError("--class only works with --strategy-file or --strategy-repo.")


# load the class from a file on this computer, or from a file inside a GitHub repository
def loadFromFile(options: Options) -> ChosenStrategy:
    path, className = options.get("--strategy-file"), options.get("--class")
    repoText = options.get("--strategy-repo")
    if repoText is None:
        name, strategyClass = loadStrategyClass(path or "", className)
        return ChosenStrategy(name, strategyClass, None)
    spec = parseRepo(repoText)
    print(f"Fetching {spec.text(spec.ref)} from GitHub")
    with checkedOutRepo(spec) as (root, commit):
        print(f"Using commit {commit}")
        file = path or spec.path or findStrategyFile(root)
        name, strategyClass = loadStrategyClass(pathInRepo(root, file), className)
    return ChosenStrategy(name, strategyClass, spec.withFile(file).text(commit))


# the strategy the options ask for, from the registry or from a file
def chooseStrategy(options: Options, registry: dict[str, Any]) -> ChosenStrategy:
    checkSource(options, registry)
    name = options.get("--strategy")
    if name is None:
        return loadFromFile(options)
    if name not in registry:
        valid = ", ".join(registry)
        raise SettingsError(f"Unknown strategy '{name}'. Valid strategies: {valid}.")
    return ChosenStrategy(name, registry[name], None)

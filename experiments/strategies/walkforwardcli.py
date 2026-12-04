import sys
from pathlib import Path

from backtestlab.csvsource import loadCsv
from backtestlab.errors import SettingsError
from backtestlab.grid import parseAxis
from backtestlab.objectives import OBJECTIVES
from backtestlab.presets import DEFAULT, INDIA
from backtestlab.strategylist import ALLSTRATEGIES
from backtestlab.walkforward import reportLines, walkForward


# the key=value words given on the command line, with grid repeated
def readWords(words: list[str]) -> tuple[dict[str, str], list[str]]:
    values: dict[str, str] = {}
    grids: list[str] = []
    for word in words:
        key, separator, value = word.partition("=")
        if not separator:
            raise SettingsError(f"'{word}' should look like name=value.")
        if key == "grid":
            grids.append(value)
        else:
            values[key] = value
    return values, grids


# run a walk forward from the command line: csv=, strategy=, grid=name=a/b/c (repeat), train=, test=
def main() -> int:
    values, grids = readWords(sys.argv[1:])
    name = values["strategy"]
    axes = [parseAxis(ALLSTRATEGIES[name], text) for text in grids]
    prices = loadCsv(values["csv"])
    settings = INDIA if values.get("preset") == "india" else DEFAULT
    objective = values.get("objective", "sharpe")
    how = values.get("pick", "plateau")
    if objective not in OBJECTIVES:
        raise SettingsError(f"objective must be one of {', '.join(OBJECTIVES)}.")
    result = walkForward(
        prices,
        name,
        axes,
        settings,
        int(values.get("train", "750")),
        int(values.get("test", "250")),
        objective,
        how,
        values.get("anchored") == "yes",
        int(values.get("holdout", "0")),
    )
    text = "\n".join(reportLines(result, name, objective, how)) + "\n"
    if "out" in values:
        with Path(values["out"]).open("w", encoding="utf-8") as file:
            file.write(text)
    sys.stdout.write(text)
    return 0


sys.exit(main())

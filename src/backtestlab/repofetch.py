import re
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path

from backtestlab.errors import SettingsError

REPOTEXT = re.compile(r"^(?P<owner>[A-Za-z0-9][\w.-]*)/(?P<name>[\w.-]+?)(?:\.git)?$")
REFTEXT = re.compile(r"^[A-Za-z0-9][\w./-]*$")
GITSECONDS = 120
BASEADDRESS = "https://github.com"


# a GitHub repository, the branch, tag or commit to use (None for the default branch), and a file
@dataclass(frozen=True)
class RepoSpec:
    owner: str
    name: str
    ref: str | None
    path: str | None = None

    # the address git fetches from, which is on github.com
    @property
    def address(self) -> str:
        return f"{BASEADDRESS}/{self.owner}/{self.name}.git"

    # the same repository with a file chosen, unless a file was already pasted
    def withFile(self, file: str) -> "RepoSpec":
        return self if self.path else replace(self, path=file)

    # the text that names this repository at a ref again, as a file link when a file was pasted
    def text(self, ref: str | None) -> str:
        if self.path and ref:
            return f"https://github.com/{self.owner}/{self.name}/blob/{ref}/{self.path}"
        return f"{self.owner}/{self.name}" + (f"@{ref}" if ref else "")


# the problem to report for text that is not a github repository
def badRepo(text: str) -> SettingsError:
    return SettingsError(
        f"--strategy-repo '{text}' should look like owner/name, owner/name@ref or a link such "
        "as https://github.com/owner/name/blob/main/file.py, and be on github.com."
    )


# read owner/name, owner/name@ref or a pasted github link to a repository, folder or file
def parseRepo(text: str) -> RepoSpec:
    short = text.strip().removeprefix("https://github.com/").removeprefix("github.com/")
    short, atSign, atRef = short.rstrip("/").partition("@")
    parts = short.split("/")
    ref, path = (atRef if atSign else None), None
    if len(parts) > 2:
        if len(parts) < 4 or parts[2] not in ("blob", "tree") or atSign:
            raise badRepo(text)
        ref = parts[3]
        path = "/".join(parts[4:]) or None if parts[2] == "blob" else None
    match = REPOTEXT.match("/".join(parts[:2]))
    if match is None or ".." in text or (ref is not None and not REFTEXT.match(ref)):
        raise badRepo(text)
    return RepoSpec(match["owner"], match["name"], ref, path)


# run one git command with no password prompt, so a private repository fails instead of asking
def runGit(arguments: list[str], folder: Path) -> str:
    try:
        done = subprocess.run(
            ["git", "-c", "core.askpass=true", *arguments],
            cwd=folder,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=GITSECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SettingsError(f"git could not run: {error}") from error
    if done.returncode != 0:
        raise SettingsError(f"git {arguments[0]} failed: {done.stdout.strip() or 'no details'}")
    return done.stdout.strip()


# fetch the one commit into the folder and return its full hash
def fetchCommit(spec: RepoSpec, folder: Path) -> str:
    runGit(["init", "--quiet"], folder)
    runGit(
        [
            "fetch",
            "--quiet",
            "--depth",
            "1",
            spec.address,
            f"{spec.ref or 'HEAD'}:refs/heads/pinned",
        ],
        folder,
    )
    runGit(["checkout", "--quiet", "pinned"], folder)
    return runGit(["rev-parse", "HEAD"], folder)


# the repository in a temporary folder, with its commit hash, and the folder is deleted afterwards
@contextmanager
def checkedOutRepo(spec: RepoSpec) -> Iterator[tuple[Path, str]]:
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        yield root, fetchCommit(spec, root)


# a path inside the repository, refusing anything that points outside it
def pathInRepo(root: Path, relative: str) -> Path:
    path = (root / relative).resolve()
    if root.resolve() not in path.parents:
        raise SettingsError(f"--strategy-file {relative} points outside the repository.")
    return path


# the file to load when none was named: strategy.py in the top folder, or a plain error
def findStrategyFile(root: Path) -> str:
    if (root / "strategy.py").exists():
        return "strategy.py"
    names = sorted(path.name for path in root.glob("*.py"))
    found = ", ".join(names) if names else "no python files"
    raise SettingsError(
        f"the repository has no strategy.py in its top folder ({found}). "
        "Name the file with --strategy-file, or paste a link to it."
    )

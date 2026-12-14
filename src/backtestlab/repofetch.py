import re
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from backtestlab.errors import SettingsError

REPOTEXT = re.compile(
    r"^(?P<owner>[A-Za-z0-9][\w.-]*)/(?P<name>[\w.-]+?)(?:\.git)?(?:@(?P<ref>[A-Za-z0-9][\w./-]*))?$"
)
GITSECONDS = 120
BASEADDRESS = "https://github.com"


# a GitHub repository and the branch, tag or commit to use, None for the default branch
@dataclass(frozen=True)
class RepoSpec:
    owner: str
    name: str
    ref: str | None

    # the address git fetches from, which is on github.com
    @property
    def address(self) -> str:
        return f"{BASEADDRESS}/{self.owner}/{self.name}.git"

    # the short text for the repository, with the ref when there is one
    def text(self, ref: str | None) -> str:
        return f"{self.owner}/{self.name}" + (f"@{ref}" if ref else "")


# read owner/name or owner/name@ref, also as a full https://github.com address
def parseRepo(text: str) -> RepoSpec:
    short = text.strip().removeprefix("https://github.com/").rstrip("/")
    match = REPOTEXT.match(short)
    if match is None or ".." in short:
        raise SettingsError(
            f"--strategy-repo '{text}' should look like owner/name or owner/name@ref, "
            "and be a repository on github.com."
        )
    return RepoSpec(match["owner"], match["name"], match["ref"])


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

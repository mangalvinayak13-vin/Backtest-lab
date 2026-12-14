import subprocess
from pathlib import Path

import pytest

from backtestlab import repofetch
from backtestlab.cli import main
from backtestlab.errors import SettingsError
from backtestlab.repofetch import (
    RepoSpec,
    checkedOutRepo,
    findStrategyFile,
    parseRepo,
    pathInRepo,
)

STRATEGY = """
from dataclasses import dataclass
import pandas as pd
from backtestlab.api import Strategy


@dataclass(frozen=True)
class FromRepo(Strategy):
    window: int = 5

    def decide(self, history: pd.DataFrame) -> float:
        return 1.0
"""


# run git in a folder for the test setup
def git(folder: Path, *arguments: str) -> str:
    command = ["git", "-c", "user.name=tester", "-c", "user.email=tester@example.com", *arguments]
    done = subprocess.run(
        command, cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=True
    )
    return done.stdout.strip()


# a small local repository that stands in for github.com/owner/name, with two commits
@pytest.fixture
def fakeGithub(workdir: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[str, str]:
    repo = workdir / "owner" / "name.git"
    repo.mkdir(parents=True)
    git(repo, "init", "--quiet", "--initial-branch", "main")
    with (repo / "mine.py").open("w", encoding="utf-8") as file:
        file.write(STRATEGY)
    git(repo, "add", ".")
    git(repo, "commit", "--quiet", "-m", "first")
    first = git(repo, "rev-parse", "HEAD")
    git(repo, "tag", "v1")
    with (repo / "other.py").open("w", encoding="utf-8") as file:
        file.write("x = 1\n")
    git(repo, "add", ".")
    git(repo, "commit", "--quiet", "-m", "second")
    monkeypatch.setattr(repofetch, "BASEADDRESS", f"file://{workdir}")
    return first, git(repo, "rev-parse", "HEAD")


# the short and the long forms of a repository both parse
def testParseRepo() -> None:
    assert parseRepo("owner/name") == RepoSpec("owner", "name", None)
    assert parseRepo("owner/name@v1.2") == RepoSpec("owner", "name", "v1.2")
    assert parseRepo("https://github.com/owner/name.git@feature/x") == RepoSpec(
        "owner", "name", "feature/x"
    )
    assert parseRepo("github.com/owner/name/") == RepoSpec("owner", "name", None)
    assert parseRepo("owner/name").address == f"{repofetch.BASEADDRESS}/owner/name.git"


# a pasted link to a file, a folder or the repository page gives the repository, ref and file
def testParseGithubLinks() -> None:
    blob = parseRepo("https://github.com/owner/name/blob/main/src/mine.py")
    assert blob == RepoSpec("owner", "name", "main", "src/mine.py")
    assert blob.text("abc") == "https://github.com/owner/name/blob/abc/src/mine.py"
    assert parseRepo("https://github.com/owner/name/tree/v1") == RepoSpec("owner", "name", "v1")
    assert parseRepo("https://github.com/owner/name/tree/v1/src") == RepoSpec("owner", "name", "v1")
    assert RepoSpec("owner", "name", None).withFile("a.py").path == "a.py"
    assert blob.withFile("b.py") is blob


# without a file name the top folder must hold strategy.py, or the error lists what is there
def testFindStrategyFile(workdir: Path) -> None:
    with pytest.raises(SettingsError, match="no python files"):
        findStrategyFile(workdir)
    (workdir / "mine.py").touch()
    with pytest.raises(SettingsError, match=r"no strategy\.py in its top folder \(mine\.py\)"):
        findStrategyFile(workdir)
    (workdir / "strategy.py").touch()
    assert findStrategyFile(workdir) == "strategy.py"


# anything that is not owner/name is refused, also tries to reach outside the repository
@pytest.mark.parametrize(
    "text",
    [
        "name",
        "https://example.com/a/b",
        "owner/name@-x",
        "../x/y",
        "a/b/c",
        "o/n@a..b",
        "o/n/blob",
        "o/n/tree/m@x",
    ],
)
def testParseRepoRefusesOddText(text: str) -> None:
    with pytest.raises(SettingsError, match="should look like owner/name"):
        parseRepo(text)


# the checkout is at the asked commit, and the folder is deleted afterwards
def testCheckoutPinsTheCommitAndCleansUp(fakeGithub: tuple[str, str]) -> None:
    first, second = fakeGithub
    with checkedOutRepo(parseRepo("owner/name")) as (root, commit):
        assert commit == second
        assert (root / "other.py").exists()
    assert not root.exists()
    with checkedOutRepo(parseRepo("owner/name@v1")) as (root, commit):
        assert commit == first
        assert not (root / "other.py").exists()
    with checkedOutRepo(parseRepo(f"owner/name@{first}")) as (root, commit):
        assert commit == first


# a ref that does not exist, or a repository that does not exist, is a plain error
def testCheckoutFailures(fakeGithub: tuple[str, str]) -> None:
    with (
        pytest.raises(SettingsError, match="git fetch failed"),
        checkedOutRepo(parseRepo("owner/name@nothing")),
    ):
        pass
    with (
        pytest.raises(SettingsError, match="git fetch failed"),
        checkedOutRepo(parseRepo("owner/missing")),
    ):
        pass


# git that can't start, or that takes too long, is a plain error
def testGitCannotRun(workdir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*arguments: object, **options: object) -> None:
        raise OSError("no git")

    monkeypatch.setattr(subprocess, "run", broken)
    with pytest.raises(SettingsError, match="git could not run"):
        repofetch.runGit(["status"], workdir)


# a path that climbs out of the repository is refused
def testPathMustStayInside(workdir: Path) -> None:
    assert pathInRepo(workdir, "a/b.py") == (workdir / "a" / "b.py").resolve()
    with pytest.raises(SettingsError, match="points outside the repository"):
        pathInRepo(workdir, "../secret.py")


# a run from a repository needs --trust, then prints the commit and saves it in the command
def testRunFromRepo(
    fakeGithub: tuple[str, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    pytestconfig: pytest.Config,
    workdir: Path,
) -> None:
    monkeypatch.chdir(pytestconfig.rootpath)
    sample = ["--csv", "data/sampleprices.csv", "--benchmark", "none"]
    base = ["run", *sample, "--strategy-repo", "owner/name@v1", "--strategy-file", "mine.py"]
    assert main(base) == 1
    assert "add --trust" in capsys.readouterr().err
    output = workdir / "report.html"
    assert main([*base, "--trust", "--output", str(output)]) == 0
    out = capsys.readouterr().out
    assert f"Using commit {fakeGithub[0]}" in out
    with output.open(encoding="utf-8") as file:
        assert f"/owner/name/blob/{fakeGithub[0]}/mine.py" in file.read()


# a pasted link to the file is enough, and the saved command keeps the link at the full commit
def testRunFromPastedLink(
    fakeGithub: tuple[str, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    pytestconfig: pytest.Config,
    workdir: Path,
) -> None:
    monkeypatch.chdir(pytestconfig.rootpath)
    link = "https://github.com/owner/name/blob/v1/mine.py"
    output = workdir / "report.html"
    arguments = ["run", "--csv", "data/sampleprices.csv", "--benchmark", "none", "--trust"]
    assert main([*arguments, "--strategy-repo", link, "--output", str(output)]) == 0
    with output.open(encoding="utf-8") as file:
        assert f"https://github.com/owner/name/blob/{fakeGithub[0]}/mine.py" in file.read()
    assert main([*arguments, "--strategy-repo", "owner/name@v1"]) == 1
    assert "no strategy.py in its top folder" in capsys.readouterr().err

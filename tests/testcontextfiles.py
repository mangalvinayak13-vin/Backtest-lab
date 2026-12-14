from pathlib import Path

import pytest

from backtestlab.contextfiles import gatherContext, looksSecret
from backtestlab.errors import SettingsError


# write a small text file, making its folder when needed
def put(path: Path, text: str) -> None:
    if not path.parent.exists():
        path.parent.mkdir(parents=True)
    with path.open("w", encoding="utf-8") as file:
        file.write(text)


# notes come from text files with readmes first, and secrets, data and hidden folders are left out
def testGatherReadsNotesAndSkipsTheRest(workdir: Path) -> None:
    put(workdir / "README.md", "the idea is a trend rule")
    put(workdir / "model.py", "x = 1")
    put(workdir / "secrets.txt", "hunter2")
    put(workdir / ".env", "KEYVALUE=1")
    put(workdir / "server.key", "abc")
    put(workdir / ".git" / "config", "hidden")
    put(workdir / "data" / "prices.txt", "many numbers")
    put(workdir / "image.png", "not text")
    gathered = gatherContext([str(workdir)])
    names = [Path(name).name for name, size in gathered.files]
    assert names == ["README.md", "model.py"]
    assert "the idea is a trend rule" in gathered.text
    assert "hunter2" not in gathered.text
    assert len(gathered.skipped) >= 4


# a pasted key is removed before anything is sent
def testKeysAreRemoved(workdir: Path) -> None:
    put(workdir / "notes.txt", "my key is AIza" + "x" * 35 + " and sk-" + "y" * 30)
    gathered = gatherContext([str(workdir / "notes.txt")])
    assert gathered.text.count("[removed]") == 2
    assert "AIzax" not in gathered.text


# a single file works, a missing path is an error, and files that can't be read are skipped
def testSinglePathsAndBadPaths(workdir: Path) -> None:
    put(workdir / "one.md", "hello")
    assert gatherContext([str(workdir / "one.md")]).files[0][1] == 5
    with pytest.raises(SettingsError, match="does not exist"):
        gatherContext([str(workdir / "nothing")])
    with (workdir / "binary.txt").open("wb") as file:
        file.write(b"\xff\xfe\x00bad")
    assert gatherContext([str(workdir / "binary.txt")]).skipped == (str(workdir / "binary.txt"),)


# the total is capped, and the files that don't fit are listed as skipped
def testTotalSizeIsCapped(workdir: Path) -> None:
    for number in range(5):
        put(workdir / f"part{number}.txt", "a" * 25000)
    gathered = gatherContext([str(workdir)])
    assert len(gathered.files) == 3
    assert len(gathered.skipped) == 2


# the secret check looks at the name only, ignoring dashes and capitals
def testLooksSecret() -> None:
    assert looksSecret(Path("My-Api-Key.txt"))
    assert looksSecret(Path("passwords.md"))
    assert not looksSecret(Path("monkey.md"))

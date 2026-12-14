from pathlib import Path

import pytest

from backtestlab.errors import StrategyError
from backtestlab.userstrategy import loadStrategyClass

GOOD = """
from dataclasses import dataclass
import pandas as pd
from backtestlab.api import Strategy


@dataclass(frozen=True)
class Always(Strategy):
    window: int = 5

    def decide(self, history: pd.DataFrame) -> float:
        return 1.0
"""


# write a strategy file into the work folder and give its path
def writeFile(folder: Path, text: str) -> Path:
    path = folder / "mine.py"
    with path.open("w", encoding="utf-8") as file:
        file.write(text)
    return path


# a file with one strategy class gives that class and its name
def testLoadsTheOnlyClass(workdir: Path) -> None:
    name, strategyClass = loadStrategyClass(writeFile(workdir, GOOD))
    assert name == "Always"
    assert strategyClass(window=3).window == 3


# the class that the file imported is not counted as the file's own
def testImportedClassesAreIgnored(workdir: Path) -> None:
    found = loadStrategyClass(writeFile(workdir, GOOD))
    assert found[0] == "Always"


# with two classes the name must be given, and a wrong name lists what was found
def testSeveralClassesNeedAName(workdir: Path) -> None:
    second = GOOD + GOOD.replace("Always", "Never")
    path = writeFile(workdir, second)
    with pytest.raises(StrategyError, match=r"several strategy classes \(Always, Never\)"):
        loadStrategyClass(path)
    assert loadStrategyClass(path, "Never")[0] == "Never"
    with pytest.raises(StrategyError, match=r"no strategy class 'Other'\. Found: Always, Never"):
        loadStrategyClass(path, "Other")


# a file with no strategy in it is a plain error
def testNoClass(workdir: Path) -> None:
    with pytest.raises(StrategyError, match="has no strategy class"):
        loadStrategyClass(writeFile(workdir, "x = 1\n"))


# a syntax error or a crash while loading is wrapped, with no traceback
@pytest.mark.parametrize("text", ["def broken(:\n", "raise ValueError('boom')\n"])
def testBrokenFile(workdir: Path, text: str) -> None:
    with pytest.raises(StrategyError, match="failed while loading"):
        loadStrategyClass(writeFile(workdir, text))


# a missing file is a plain error
def testMissingFile(workdir: Path) -> None:
    with pytest.raises(StrategyError, match="can't read the strategy file"):
        loadStrategyClass(workdir / "nothing.py")


# a class that is not a dataclass can't have its settings read
def testNeedsADataclass(workdir: Path) -> None:
    text = GOOD.replace("@dataclass(frozen=True)\n", "")
    with pytest.raises(StrategyError, match="should be a dataclass"):
        loadStrategyClass(writeFile(workdir, text))

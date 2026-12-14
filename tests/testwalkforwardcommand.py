from pathlib import Path

import pytest

from backtestlab.cli import main

SAMPLE = "data/sampleprices.csv"
BASE = ["walkforward", "--csv", SAMPLE, "--strategy", "price-above-ma", "--grid", "window=50/100"]
SHAPE = ["--train", "500", "--test", "250"]
PLAIN = """
from dataclasses import dataclass
import pandas as pd
from backtestlab.api import Strategy


@dataclass(frozen=True)
class Plain(Strategy):
    window: int = 5

    def decide(self, history: pd.DataFrame) -> float:
        return 1.0
"""


# run the command from the repository folder, so the sample file is found
def runIn(monkeypatch: pytest.MonkeyPatch, root: Path, arguments: list[str]) -> int:
    monkeypatch.chdir(root)
    return main(arguments)


# the report is printed, and also saved when --out is given
def testWalkForwardPrintsAndSaves(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    pytestconfig: pytest.Config,
    workdir: Path,
) -> None:
    out = workdir / "walk.md"
    arguments = [*BASE, *SHAPE, "--preset", "india", "--objective", "sharpe", "--pick", "best"]
    assert runIn(monkeypatch, pytestconfig.rootpath, [*arguments, "--out", str(out)]) == 0
    printed = capsys.readouterr().out
    assert "# Walk forward: price-above-ma" in printed
    assert "picked by best" in printed
    with out.open(encoding="utf-8") as file:
        assert file.read() == printed


# the anchored, holdout and file strategy options all reach the walk forward
def testOptionsReachTheWalkForward(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    pytestconfig: pytest.Config,
) -> None:
    root = pytestconfig.rootpath
    arguments = ["walkforward", "--csv", SAMPLE, "--strategy-file", "examples/mystrategy.py"]
    assert runIn(monkeypatch, root, [*arguments, "--grid", "window=50/100", *SHAPE]) == 0
    assert "# Walk forward: AverageRider" in capsys.readouterr().out
    assert runIn(monkeypatch, root, [*BASE, *SHAPE, "--anchored", "--holdout", "100"]) == 0
    assert "Settings tried in total" in capsys.readouterr().out


# the help text is shown and nothing is run
def testWalkForwardHelp(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["walkforward", "--help"]) == 0
    assert "backtestlab walkforward --csv PATH" in capsys.readouterr().out


# every mistake gives a one-line error and exit code 1
@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (["--strategy", "price-above-ma", "--grid", "window=5"], "--csv is needed"),
        (["--csv", SAMPLE, "--grid", "window=5"], "--strategy is needed"),
        (["--csv", SAMPLE, "--strategy", "price-above-ma"], "--grid is needed"),
        ([*BASE[1:], "--objective", "luck"], "--objective must be one of"),
        ([*BASE[1:], "--pick", "luck"], "--pick must be plateau or best"),
        ([*BASE[1:], "--preset", "moon"], "unknown preset 'moon'"),
        ([*BASE[1:], "--train", "0"], "--train and --test must be at least 1"),
        ([*BASE[1:], "--train", "x"], "--train should be a whole number"),
        ([*BASE[1:], "--ticker", "TCS.NS"], "unknown option '--ticker'"),
        ([*BASE[1:], "--grid", "speed=3"], "should look like name=value/value"),
        (
            ["--csv", SAMPLE, "--strategy", "buy-and-hold", "--grid", "x=1"],
            "should look like name=value/value",
        ),
        (
            ["--csv", SAMPLE, "--strategy", "rsi2", "--grid", "rsiWindow=2", "--train", "99999"],
            "no room for a fold",
        ),
    ],
)
def testMistakesAreOneLineErrors(
    arguments: list[str],
    message: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    pytestconfig: pytest.Config,
) -> None:
    assert runIn(monkeypatch, pytestconfig.rootpath, ["walkforward", *arguments]) == 1
    assert message in capsys.readouterr().err


# a strategy file that crashes while loading is a plain error
def testCrashingFileIsRefused(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    pytestconfig: pytest.Config,
) -> None:
    arguments = ["walkforward", "--csv", SAMPLE, "--grid", "window=50/100", *SHAPE]
    file = ["--strategy-file", "examples/customstrategy.py"]
    code = runIn(monkeypatch, pytestconfig.rootpath, [*arguments, *file])
    assert code == 1
    assert "failed while loading" in capsys.readouterr().err


# a strategy that is not a vector strategy can't be walked forward
def testPlainStrategyIsRefused(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    pytestconfig: pytest.Config,
    workdir: Path,
) -> None:
    path = workdir / "plain.py"
    with path.open("w", encoding="utf-8") as file:
        file.write(PLAIN)
    arguments = ["walkforward", "--csv", SAMPLE, "--grid", "window=50/100", "--strategy-file"]
    assert runIn(monkeypatch, pytestconfig.rootpath, [*arguments, str(path)]) == 1
    assert "Plain must extend VectorStrategy" in capsys.readouterr().err


# a report that can't be saved is a plain error
def testUnwritableOut(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    pytestconfig: pytest.Config,
    workdir: Path,
) -> None:
    arguments = [*BASE, *SHAPE, "--out", str(workdir)]
    assert runIn(monkeypatch, pytestconfig.rootpath, arguments) == 1
    assert "could not write" in capsys.readouterr().err

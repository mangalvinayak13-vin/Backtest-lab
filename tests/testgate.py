from pathlib import Path

import pytest

from backtestlab.arguments import parseOptions
from backtestlab.cli import main
from backtestlab.errors import SettingsError
from backtestlab.gate import gateFailures, readGate, reportGate

SAMPLE = "data/sampleprices.csv"


# the limits are read from the options, with none set by default
def testReadGate() -> None:
    assert readGate(parseOptions([])) == (None, False)
    assert readGate(parseOptions(["--min-sharpe", "0.5", "--beat-holding"])) == (0.5, True)
    with pytest.raises(SettingsError, match="--min-sharpe should be a number"):
        readGate(parseOptions(["--min-sharpe", "high"]))


# each missed limit gives one sentence, and met limits give none
def testGateFailures() -> None:
    assert gateFailures(1.0, 0.2, 0.1, (0.5, True)) == []
    assert gateFailures(1.0, 0.2, 0.1, (None, False)) == []
    low = gateFailures(0.2, 0.2, 0.1, (0.5, False))
    assert "Sharpe ratio is 0.20, below the minimum of 0.50" in low[0]
    undefined = gateFailures(None, 0.2, 0.1, (0.5, False))
    assert "not defined" in undefined[0]
    worse = gateFailures(1.0, 0.05, 0.1, (None, True))
    assert "5.0% did not beat holding at 10.0%" in worse[0]


# the exit code is 2 only when something failed, and the sentences are printed
def testReportGate(capsys: pytest.CaptureFixture[str]) -> None:
    assert reportGate([]) == 0
    assert reportGate(["too low."]) == 2
    assert "Check failed: too low." in capsys.readouterr().out


# run and walkforward exit with 2 after writing their files when a limit is missed
def testCommandsExitWithTwo(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    pytestconfig: pytest.Config,
    workdir: Path,
) -> None:
    monkeypatch.chdir(pytestconfig.rootpath)
    report = workdir / "report.html"
    run = ["run", "--csv", SAMPLE, "--strategy", "buy-and-hold", "--benchmark", "none"]
    assert main([*run, "--output", str(report), "--min-sharpe", "99"]) == 2
    assert report.exists()
    assert "Check failed" in capsys.readouterr().out
    assert main([*run, "--output", str(report), "--min-sharpe", "-99", "--beat-holding"]) == 2
    assert main([*run, "--output", str(report), "--min-sharpe", "-99"]) == 0
    walk = ["walkforward", "--csv", SAMPLE, "--strategy", "price-above-ma", "--grid", "window=50"]
    assert main([*walk, "--train", "500", "--test", "250", "--min-sharpe", "99"]) == 2
    assert main([*walk, "--train", "500", "--test", "250", "--min-sharpe", "x"]) == 1

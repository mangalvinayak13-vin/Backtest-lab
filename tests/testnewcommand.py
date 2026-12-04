import json
from pathlib import Path

import pytest

from backtestlab.cli import main


# run the package command on the sample prices with a lab strategy and read the results file
def runCommand(root: Path, folder: Path, strategy: str, *extra: str) -> dict[str, object]:
    report = folder / "report.html"
    code = main(
        [
            "run",
            "--csv",
            str(root / "data" / "sampleprices.csv"),
            "--strategy",
            strategy,
            "--output",
            str(report),
            "--simulations",
            "100",
            *extra,
        ]
    )
    assert code == 0
    assert report.exists()
    with (folder / "report.json").open(encoding="utf-8") as file:
        return dict(json.loads(file.read()))


@pytest.mark.parametrize("strategy", ["rsi2", "turtle", "ewmac"])
def testTheCommandRunsLabStrategies(
    pytestconfig: pytest.Config, workdir: Path, strategy: str
) -> None:
    results = runCommand(pytestconfig.rootpath, workdir, strategy)
    assert "strategy" in results or "metrics" in results or len(results) > 3


def testAnOverlayCanBeBuiltFromTheCommandLine(pytestconfig: pytest.Config, workdir: Path) -> None:
    results = runCommand(
        pytestconfig.rootpath,
        workdir,
        "stop-loss",
        "--param",
        "innerName=ma-crossover",
        "--param",
        "innerParams=shortWindow=20,longWindow=100",
        "--param",
        "percent=0.1",
    )
    assert len(results) > 3

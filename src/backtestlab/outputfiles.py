from pathlib import Path

from backtestlab.arguments import Options
from backtestlab.backtest import BacktestResult
from backtestlab.errors import SettingsError
from backtestlab.gate import gateFailures, readGate, reportGate
from backtestlab.report import writeReport
from backtestlab.resultsfile import writeResultsFile


# the report path and the results path next to it
def outputPaths(options: Options) -> tuple[Path, Path]:
    report = Path(options.get("--output") or "report.html")
    # lower case too, because some computers treat res.JSON and res.json as one file
    if report.suffix.lower() == ".json":
        raise SettingsError(
            "--output is the name of the HTML report, so it can't end in .json. Use a name "
            "such as report.html, and the .json file is written next to it."
        )
    return report, report.parent / f"{report.stem}.json"


# the error for a file that could not be written
def writeFailure(path: str | Path, error: OSError) -> SettingsError:
    return SettingsError(
        f"could not write {path} ({error.strerror}). Check that it is a file you can "
        "write to, and not a folder."
    )


# write the report and then the results file, naming the one that fails
def saveOutputs(result: BacktestResult, report: Path, results: Path, command: str) -> None:
    try:
        writeReport(result, report, command)
    except OSError as error:
        raise writeFailure(report, error) from error
    try:
        writeResultsFile(result, results)
    except OSError as error:
        raise writeFailure(results, error) from error


# the exit code from --min-sharpe and --beat-holding, 0 when there were none or all were met
def checkGate(result: BacktestResult, options: Options) -> int:
    metrics, hold = result.strategyRun.metrics, result.holdRun.metrics
    failures = gateFailures(
        metrics.sharpeRatio, metrics.totalReturn, hold.totalReturn, readGate(options)
    )
    return reportGate(failures)

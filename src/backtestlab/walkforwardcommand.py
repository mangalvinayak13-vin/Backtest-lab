from pathlib import Path
from typing import Any

from backtestlab.arguments import WALKOPTIONS, Options, parseOptions, wholeNumber
from backtestlab.csvsource import loadCsv
from backtestlab.errors import SettingsError
from backtestlab.gate import gateFailures, readGate, reportGate
from backtestlab.grid import Axis, parseAxis
from backtestlab.objectives import OBJECTIVES
from backtestlab.presets import DEFAULT, INDIA
from backtestlab.settings import Settings
from backtestlab.strategylist import ALLSTRATEGIES
from backtestlab.strategysource import chooseStrategy
from backtestlab.vectorstrategy import VectorStrategy
from backtestlab.walkforward import reportLines, walkForwardClass

WALKHELP = (
    "backtestlab walkforward: test a strategy on stretches of prices it has not seen",
    "",
    "It picks the best settings on a training stretch, tests them on the stretch that",
    "follows, and rolls forward. The tests are stitched into one result and compared with",
    "holding.",
    "",
    "Usage:",
    "  backtestlab walkforward --csv PATH --strategy NAME --grid NAME=A/B/C [--grid ...]",
    "                          [--train BARS] [--test BARS] [--objective NAME]",
    "                          [--pick plateau|best] [--anchored] [--holdout BARS]",
    "                          [--preset default|india] [--date-format FORMAT] [--out FILE]",
    "                          [--min-sharpe N] [--beat-holding]",
    "  The last two make the command exit with 2 when the stitched result misses them.",
    "  --strategy-file PATH, with --class NAME if the file has more than one, takes the",
    "  place of --strategy. Its class must extend VectorStrategy.",
    "",
    "Example:",
    "  backtestlab walkforward --csv data/sampleprices.csv --strategy ma-crossover "
    "--grid shortWindow=10/20/50 --grid longWindow=100/200 --train 750 --test 250",
)


# the preset named on the command line
def pickPreset(options: Options) -> Settings:
    name = options.get("--preset") or "default"
    if name not in ("default", "india"):
        raise SettingsError(f"unknown preset '{name}'. Valid presets: default, india.")
    return INDIA if name == "india" else DEFAULT


# a whole number from an option, or the default when the option was not given
def numberOr(options: Options, name: str, default: int) -> int:
    number = wholeNumber(options, name)
    return default if number is None else number


# the bar counts and words that shape the walk forward, with their defaults
def readShape(options: Options) -> tuple[int, int, int, str, str]:
    train = numberOr(options, "--train", 750)
    test = numberOr(options, "--test", 250)
    holdout = numberOr(options, "--holdout", 0)
    objective = options.get("--objective") or "sharpe"
    how = options.get("--pick") or "plateau"
    if objective not in OBJECTIVES:
        raise SettingsError(f"--objective must be one of: {', '.join(OBJECTIVES)}.")
    if how not in ("plateau", "best"):
        raise SettingsError(f"--pick must be plateau or best, but got '{how}'.")
    if train < 1 or test < 1 or holdout < 0:
        raise SettingsError("--train and --test must be at least 1, and --holdout at least 0.")
    return train, test, holdout, objective, how


# the grid axes, which must be there and must name settings of the strategy
def readAxes(options: Options, strategyClass: Any) -> list[Axis]:
    grids = options.repeated["--grid"]
    if not grids:
        raise SettingsError("--grid is needed, for example --grid shortWindow=10/20/50.")
    return [parseAxis(strategyClass, text) for text in grids]


# run a walk forward from the command line and print the report, or save it with --out
def walkforwardCommand(arguments: list[str]) -> int:
    if "--help" in arguments or "-h" in arguments:
        print("\n".join(WALKHELP))
        return 0
    options = parseOptions(arguments, WALKOPTIONS)
    csvPath = options.get("--csv")
    if csvPath is None:
        raise SettingsError("--csv is needed, the price file to test on.")
    chosen = chooseStrategy(options, ALLSTRATEGIES)
    if not issubclass(chosen.strategyClass, VectorStrategy):
        raise SettingsError(f"{chosen.name} must extend VectorStrategy to be walked forward.")
    readGate(options)
    settings, shape = pickPreset(options), readShape(options)
    axes = readAxes(options, chosen.strategyClass)
    prices = loadCsv(csvPath, options.get("--date-format"))
    train, test, holdout, objective, how = shape
    result = walkForwardClass(
        prices,
        chosen.strategyClass,
        axes,
        settings,
        train,
        test,
        objective,
        how,
        "--anchored" in options.flags,
        holdout,
    )  # fmt
    text = "\n".join(reportLines(result, chosen.name, objective, how)) + "\n"
    outPath = options.get("--out")
    if outPath is not None:
        writeText(Path(outPath), text)
    print(text, end="")
    stitched, hold = result.stitched, result.hold
    failures = gateFailures(
        stitched.sharpeRatio, stitched.totalReturn, hold.totalReturn, readGate(options)
    )
    return reportGate(failures)


# save the report text, with a plain error when the file can't be written
def writeText(path: Path, text: str) -> None:
    try:
        with path.open("w", encoding="utf-8") as file:
            file.write(text)
    except OSError as error:
        raise SettingsError(f"could not write {path} ({error.strerror}).") from error

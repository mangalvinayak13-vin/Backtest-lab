import sys
from pathlib import Path

from studycore import PERIODS, Row, runStrategy, summaryLine, writeRows

from backtestlab.csvsource import loadCsv
from backtestlab.secondseries import IndexRegime, RelativeStrengthTrend, withIndex

STOCKS = ("tcs", "reliance", "hdfcbank", "yesbank")
STRATEGIES = {
    "index-regime": IndexRegime(),
    "relative-strength": RelativeStrengthTrend(),
}


# every second series run: each stock with the NIFTY 50 of the same period, both strategies
def runIndexStudy(pricesFolder: Path) -> list[Row]:
    rows = []
    for period, bounds in PERIODS.items():
        tag = bounds[2]
        index = loadCsv(pricesFolder / f"nifty50{tag}.csv")
        for stock in STOCKS:
            path = pricesFolder / f"{stock}{tag}.csv"
            if not path.exists():
                continue
            prices = withIndex(loadCsv(path), index)
            for name, strategy in STRATEGIES.items():
                rows.append(runStrategy(strategy, name, stock, period, prices))
    return rows


# run the study on the price folder given first and write the files into the folder given second
def main() -> int:
    rows = runIndexStudy(Path(sys.argv[1]))
    out = Path(sys.argv[2])
    writeRows(rows, out / "studyindex.csv")
    lines = [summaryLine(name, rows) for name in STRATEGIES]
    with (out / "studyindex-summary.md").open("w", encoding="utf-8") as file:
        file.write("\n".join(lines) + "\n")
    sys.stdout.write("\n".join(lines) + "\n")
    skipped = [row for row in rows if row.status != "ok"]
    sys.stdout.write(f"{len(rows)} runs, {len(skipped)} skipped\n")
    return 0


sys.exit(main())

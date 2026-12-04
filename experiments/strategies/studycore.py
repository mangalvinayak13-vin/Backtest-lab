import csv
import statistics
from dataclasses import dataclass, replace
from pathlib import Path

from backtestlab.baselines import HoldEverything
from backtestlab.csvsource import loadCsv
from backtestlab.errors import BacktestLabError
from backtestlab.metrics import Metrics, runMetrics
from backtestlab.presets import INDIA
from backtestlab.prices import PriceData
from backtestlab.pricewarnings import indexDays
from backtestlab.settings import Settings
from backtestlab.strategylist import NEWSTRATEGIES
from backtestlab.trades import buildRoundTrips
from backtestlab.vectordriver import runVector
from backtestlab.vectorstrategy import VectorStrategy
from backtestlab.window import chooseWindow

PERIODS = {
    "2018to2024": ("2018-01-01", "2024-12-31", "2018"),
    "2008to2017": ("2008-01-01", "2017-12-31", "2008"),
}
# niftybees is left out: its file has a one day price error on 2019-12-19 that fakes huge gains
ASSETS = ("tcs", "reliance", "hdfcbank", "nifty50", "yesbank")
SKIPPED = ("signals-file",)
COLUMNS = [
    "strategy",
    "asset",
    "period",
    "start",
    "days",
    "totalReturn",
    "holdReturn",
    "annualisedReturn",
    "holdAnnualised",
    "sharpe",
    "holdSharpe",
    "maxDrawdown",
    "holdDrawdown",
    "timeInMarket",
    "trades",
    "costsPaid",
    "status",
]


# one strategy on one asset over one period, next to holding the same asset
@dataclass(frozen=True)
class Row:
    strategy: str
    asset: str
    period: str
    start: str
    days: int
    mine: Metrics | None
    hold: Metrics | None
    status: str


# the india preset, with fractional shares for the index
def settingsFor(asset: str) -> Settings:
    return replace(INDIA, wholeShares=False) if asset == "nifty50" else INDIA


# the numbers of one run through the fast driver, with its first date and its number of bars
def measure(
    prices: PriceData, strategy: VectorStrategy, settings: Settings, period: str
) -> tuple[Metrics, str, int]:
    first, last = PERIODS[period][:2]
    window = chooseWindow(prices, strategy.warmupBars, first, last)
    result = runVector(prices, strategy, settings, window)
    days = indexDays(result.bars)
    lastClose = float(prices.frame["close"].iloc[window.last])
    trips = buildRoundTrips(result.fills, days[-1], lastClose)
    return runMetrics(result, trips, settings), days[0].date().isoformat(), len(days)


# one strategy on one asset and period, or the reason it could not run
def runOne(name: str, asset: str, period: str, prices: PriceData) -> Row:
    return runStrategy(NEWSTRATEGIES[name](), name, asset, period, prices)


# a ready made strategy on one asset and period, or the reason it could not run
def runStrategy(
    strategy: VectorStrategy, name: str, asset: str, period: str, prices: PriceData
) -> Row:
    settings = settingsFor(asset)
    try:
        mine, start, days = measure(prices, strategy, settings, period)
        # buy and hold gets the same first bar as the strategy, so the two are comparable
        hold = measure(prices, HoldWithStart(strategy.warmupBars), settings, period)[0]
    except BacktestLabError as error:
        return Row(name, asset, period, "", 0, None, None, f"skipped: {str(error)[:70]}")
    return Row(name, asset, period, start, days, mine, hold, "ok")


# buy and hold that asks for the same warm up as the strategy it is compared with
@dataclass(frozen=True)
class HoldWithStart(HoldEverything):
    bars: int = 0

    # the same warm up as the other strategy
    @property
    def warmupBars(self) -> int:
        return self.bars


# a number written for the csv file, or nothing
def cell(value: float | None) -> str:
    return "" if value is None else f"{value:.6f}"


# the csv line of a row
def line(row: Row) -> list[str]:
    mine, hold = row.mine, row.hold
    if mine is None or hold is None:
        return [row.strategy, row.asset, row.period, *[""] * 13, row.status]
    numbers = [
        cell(mine.totalReturn),
        cell(hold.totalReturn),
        cell(mine.annualisedReturn),
        cell(hold.annualisedReturn),
        cell(mine.sharpeRatio),
        cell(hold.sharpeRatio),
        cell(mine.maxDrawdown),
        cell(hold.maxDrawdown),
        cell(mine.timeInMarket),
        str(mine.completedTrades),
        cell(mine.costsPaid),
    ]
    return [row.strategy, row.asset, row.period, row.start, str(row.days), *numbers, row.status]


# every run of the study, in a fixed order
def runStudy(pricesFolder: Path) -> list[Row]:
    rows = []
    for period, bounds in PERIODS.items():
        tag = bounds[2]
        for asset in ASSETS:
            path = pricesFolder / f"{asset}{tag}.csv"
            if not path.exists():
                continue
            prices = loadCsv(path)
            rows += [
                runOne(name, asset, period, prices) for name in NEWSTRATEGIES if name not in SKIPPED
            ]
    return rows


# write the table of every run
def writeRows(rows: list[Row], path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(COLUMNS)
        writer.writerows(line(row) for row in rows)


# a median written as a percentage, or a dash when there is nothing
def percent(values: list[float]) -> str:
    return f"{100 * statistics.median(values):.1f}%" if values else "-"


# one line of the summary table for one strategy
def summaryLine(name: str, rows: list[Row]) -> str:
    pairs = [(row.mine, row.hold) for row in rows if row.strategy == name]
    good = [(mine, hold) for mine, hold in pairs if mine is not None and hold is not None]
    if not good:
        return f"| {name} | 0 | | | | | | |"
    sharpes = [(m, h) for m, h in good if m.sharpeRatio is not None and h.sharpeRatio is not None]
    returns = sum(1 for m, h in good if m.totalReturn > h.totalReturn)
    ratios = sum(1 for m, h in sharpes if (m.sharpeRatio or 0) > (h.sharpeRatio or 0))
    drawdowns = sum(1 for m, h in good if m.maxDrawdown > h.maxDrawdown)
    gap = [
        (m.annualisedReturn or 0.0) - (h.annualisedReturn or 0.0)
        for m, h in good
        if m.annualisedReturn is not None and h.annualisedReturn is not None
    ]
    held = [m.timeInMarket or 0.0 for m, h in good]
    trades = statistics.median([m.completedTrades or 0 for m, h in good])
    return (
        f"| {name} | {len(good)} | {returns} | {ratios} of {len(sharpes)} | {drawdowns} | "
        f"{percent(gap)} | {percent(held)} | {trades:.0f} |"
    )


# the markdown table that sums up every strategy over every run that worked
def summaryTable(rows: list[Row]) -> list[str]:
    head = [
        "| Strategy | Runs | Return above hold | Sharpe above hold | Shallower worst fall "
        "| Median yearly return minus hold | Median time invested | Median trades |",
        "|---|---|---|---|---|---|---|---|",
    ]
    return head + [summaryLine(name, rows) for name in NEWSTRATEGIES if name not in SKIPPED]

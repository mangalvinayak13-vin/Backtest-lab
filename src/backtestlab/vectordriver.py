import pandas as pd

from backtestlab.engine import EngineResult, Fill, SkippedOrder, runEngine, tradeAtOpen
from backtestlab.prices import PriceData
from backtestlab.pricewarnings import indexDays
from backtestlab.settings import Settings
from backtestlab.strategy import Strategy, checkTarget, strategyLabel
from backtestlab.vectorstrategy import VectorStrategy
from backtestlab.window import Window


# the same loop as the package engine, but the lab strategy works out every target at once
def runVector(
    prices: PriceData, strategy: VectorStrategy, settings: Settings, window: Window
) -> EngineResult:
    frame = prices.frame.iloc[: window.last + 1]
    days = indexDays(frame)
    opens = [float(price) for price in frame["open"].values]
    closes = [float(price) for price in frame["close"].values]
    path = strategy.targets(frame, window.first)
    cash, shares = settings.startingCash, 0.0
    inForce, pending = 0.0, 0.0
    rows: list[tuple[object, float, float, float, float]] = []
    fills: list[Fill] = []
    skipped: list[SkippedOrder] = []
    for position in range(window.first, window.last + 1):
        if pending != inForce:
            outcome = tradeAtOpen(days[position], opens[position], cash, shares, pending, settings)
            cash, shares = outcome.cash, outcome.shares
            fills.extend([outcome.fill] if outcome.fill else [])
            skipped.extend([outcome.skipped] if outcome.skipped else [])
            inForce = pending
        rows.append((days[position], cash, shares, cash + shares * closes[position], inForce))
        pending = checkTarget(
            strategyLabel(strategy), days[position].date().isoformat(), float(path[position])
        )
    index = pd.DatetimeIndex([row[0] for row in rows], name="date")
    table = pd.DataFrame(
        {
            "cash": [row[1] for row in rows],
            "shares": [row[2] for row in rows],
            "equity": [row[3] for row in rows],
            "target": [row[4] for row in rows],
        },
        index=index,
    )
    return EngineResult(table, tuple(fills), tuple(skipped))


# run a strategy the fast way when it is a lab strategy, otherwise through the package engine
def runAny(
    prices: PriceData, strategy: Strategy, settings: Settings, window: Window
) -> EngineResult:
    if isinstance(strategy, VectorStrategy):
        return runVector(prices, strategy, settings, window)
    return runEngine(prices, strategy, settings, window)

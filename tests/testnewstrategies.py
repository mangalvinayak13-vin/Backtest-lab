from dataclasses import replace
from pathlib import Path
from typing import Any, ClassVar

import numpy as np
import pandas as pd
import pytest
from vectorhelpers import businessIndex, isCausal, randomBars, same

from backtestlab.baselines import RandomEntry
from backtestlab.combine import AllOf, AnyOf, Average, Scaled
from backtestlab.engine import runEngine
from backtestlab.errors import DataError, SettingsError
from backtestlab.indicators import Floats, sma
from backtestlab.presets import INDIA
from backtestlab.stops import StopLoss, TimeExit
from backtestlab.strategies import REGISTRY, BuyAndHold, MovingAverageCrossover
from backtestlab.strategylist import NEWSTRATEGIES
from backtestlab.trendrules import PriceAboveMovingAverage
from backtestlab.vectordriver import runVector
from backtestlab.vectorstrategy import VectorStrategy, column, finish
from backtestlab.window import chooseWindow

LATCHED = [
    "donchian-breakout",
    "keltner-breakout",
    "bollinger-squeeze",
    "volume-breakout",
    "rsi-reversion",
    "rsi2",
    "double-sevens",
    "bollinger-reversion",
    "stochastic-reversion",
    "cci-reversion",
    "ibs-reversion",
    "losing-streak",
    "mfi-reversion",
    "turtle",
]
NAMES = [name for name in NEWSTRATEGIES if name != "signals-file"]
SEEDS = (11, 12)


# a strategy that peeks at the future on purpose, to show the causality check works
class Peeker(VectorStrategy):
    description: ClassVar[str] = "uses later prices"

    # a centred average sees bars after today
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = column(frame, "close")
        centred = pd.Series(close).rolling(5, center=True).mean().values
        return finish(np.where(close > np.asarray(centred, dtype=float), 1.0, 0.0))


def testEveryNameIsLowerCaseWithHyphens() -> None:
    for name in NEWSTRATEGIES:
        assert name == name.lower()
        assert "\N{LOW LINE}" not in name
        assert " " not in name


def testRegisterAllAddsToThePackageRegistryAndKeepsTheOriginals() -> None:
    assert REGISTRY["ma-crossover"] is MovingAverageCrossover
    assert REGISTRY["buy-and-hold"] is BuyAndHold
    for name in NEWSTRATEGIES:
        assert name in REGISTRY


@pytest.mark.parametrize("name", NAMES)
def testNoLookAhead(name: str) -> None:
    strategy = NEWSTRATEGIES[name]()
    strategy.check()
    for seed in SEEDS:
        frame = randomBars(seed, strategy.warmupBars + 260).frame
        assert isCausal(strategy, frame, strategy.warmupBars - 1), name


def testThePeekerIsCaught() -> None:
    frame = randomBars(5, 200).frame
    assert not isCausal(Peeker(), frame, 0)


@pytest.mark.parametrize("name", NAMES)
def testTargetsAreInRangeAndFlatBeforeStart(name: str) -> None:
    strategy = NEWSTRATEGIES[name]()
    frame = randomBars(21, strategy.warmupBars + 300).frame
    start = strategy.warmupBars - 1
    path = strategy.targets(frame, start)
    assert len(path) == len(frame)
    assert not np.isnan(path).any()
    assert path.min() >= 0.0
    assert path.max() <= 1.0
    if name in LATCHED:
        assert (path[:start] == 0).all()


@pytest.mark.parametrize("name", NAMES)
def testFastDriverMatchesThePackageEngine(name: str) -> None:
    strategy = NEWSTRATEGIES[name]()
    prices = randomBars(31, strategy.warmupBars + 120)
    window = chooseWindow(prices, strategy.warmupBars)
    fast = runVector(prices, strategy, INDIA, window)
    slow = runEngine(prices, strategy, INDIA, window)
    assert np.allclose(
        np.asarray(fast.bars["equity"].values, dtype=float),
        np.asarray(slow.bars["equity"].values, dtype=float),
        rtol=0,
        atol=1e-9,
    )
    assert fast.fills == slow.fills


@pytest.mark.parametrize("name", NAMES)
def testEveryStrategyHasADescription(name: str) -> None:
    assert len(NEWSTRATEGIES[name].description) > 30
    assert "\N{LOW LINE}" not in NEWSTRATEGIES[name].description


BAD: list[tuple[str, dict[str, Any]]] = [
    ("ema-crossover", {"shortWindow": 50, "longWindow": 20}),
    ("price-above-ma", {"window": 1}),
    ("trend-ensemble", {"windows": "50,x"}),
    ("macd", {"fastWindow": 30}),
    ("momentum", {"skip": 300}),
    ("adx-trend", {"threshold": 150.0}),
    ("ichimoku", {"conversionWindow": 30}),
    ("supertrend", {"multiplier": 0.0}),
    ("parabolic-sar", {"accelerationMaximum": 0.01}),
    ("volatility-target", {"step": 0.0}),
    ("atr-sizing", {"risk": 2.0}),
    ("seasonal-months", {"months": "13"}),
    ("weekday-effect", {"weekdays": "6"}),
    ("random-entry", {"share": 1.5}),
    ("donchian-breakout", {"entryWindow": 1}),
    ("rsi-reversion", {"buyBelow": 80.0}),
    ("rsi2", {"buyBelow": 0.0}),
    ("ibs-reversion", {"sellAbove": 2.0}),
    ("losing-streak", {"trendWindow": 1}),
    ("stop-loss", {"percent": 1.5}),
    ("stop-loss", {"innerName": "nope"}),
    ("atr-stop", {"multiplier": -1.0}),
    ("trailing-stop", {"percent": 0.0}),
    ("time-exit", {"holdBars": 0}),
    ("turtle", {"maxUnits": 0}),
    ("drawdown-brake", {"fall": 1.0}),
    ("delay", {"bars": 0}),
]


@pytest.mark.parametrize(("name", "changes"), BAD)
def testBadSettingsAreRefusedWithTheValues(name: str, changes: dict[str, Any]) -> None:
    with pytest.raises(SettingsError):
        NEWSTRATEGIES[name](**changes).check()


@pytest.mark.parametrize("name", ["obv-trend", "cmf-trend", "mfi-reversion", "volume-breakout"])
def testVolumeRulesNeedVolume(name: str) -> None:
    strategy = NEWSTRATEGIES[name]()
    assert strategy.needsVolume
    with pytest.raises(DataError, match="volume"):
        strategy.targets(randomBars(4, 300, volume=False).frame, 0)
    zero = randomBars(4, 300).frame.assign(volume=0.0)
    with pytest.raises(DataError, match="every volume"):
        strategy.targets(zero, 0)


# bars from a list of opens and closes, with high and low one away
def handBars(opens: list[float], closes: list[float]) -> pd.DataFrame:
    index = businessIndex(len(opens))
    return pd.DataFrame(
        {
            "open": opens,
            "high": [max(a, b) + 1 for a, b in zip(opens, closes, strict=True)],
            "low": [min(a, b) - 1 for a, b in zip(opens, closes, strict=True)],
            "close": closes,
            "volume": 1000.0,
        },
        index=index,
    )


def testStopLossSellsAndStaysOutUntilANewEntry() -> None:
    frame = handBars([100, 100, 100, 95, 92, 98, 100], [100, 100, 100, 89, 95, 100, 101])
    path = StopLoss(innerName="buy-and-hold", percent=0.1).targets(frame, 0)
    assert path.tolist() == [1, 1, 1, 0, 0, 0, 0]


def testStopLossFollowsANewEntryAfterTheInnerGoesFlat() -> None:
    closes = [100.0] * 6 + [80.0] * 3 + [120.0] * 6
    frame = handBars([100.0] * 6 + [90.0] * 3 + [100.0] * 6, closes)
    inner = PriceAboveMovingAverage(window=3).targets(frame, 2)
    guarded = StopLoss(innerName="price-above-ma", innerParams="window=3", percent=0.5).targets(
        frame, 2
    )
    assert same(guarded, inner)


def testTimeExitLeavesAfterTheSetBars() -> None:
    frame = handBars([100.0] * 8, [100.0] * 8)
    path = TimeExit(innerName="buy-and-hold", holdBars=3).targets(frame, 0)
    assert path.tolist() == [1, 1, 1, 0, 0, 0, 0, 0]


def testCombinators() -> None:
    frame = randomBars(8, 400).frame
    first, second = PriceAboveMovingAverage(window=50), PriceAboveMovingAverage(window=150)
    a, b = first.targets(frame, 150), second.targets(frame, 150)
    assert same(AllOf((first, second)).targets(frame, 150)[150:], np.minimum(a, b)[150:])
    assert same(AnyOf((first, second)).targets(frame, 150)[150:], np.maximum(a, b)[150:])
    assert np.allclose(Average((first, second)).targets(frame, 150)[150:], ((a + b) / 2)[150:])
    assert same(Scaled((first, second)).targets(frame, 150)[150:], (a * b)[150:])
    assert AllOf((first, second)).warmupBars == 150
    with pytest.raises(SettingsError):
        AllOf((first,)).check()


def testRandomEntryDoesNotDependOnPricesOrTheDataStart() -> None:
    frame = randomBars(9, 400).frame
    other = randomBars(10, 400).frame
    strategy = RandomEntry(share=0.5, block=14, seed=7)
    assert same(strategy.targets(frame, 0), strategy.targets(other, 0))
    assert same(strategy.targets(frame, 0)[100:], strategy.targets(frame.iloc[100:], 0))
    share = strategy.targets(randomBars(9, 3000).frame, 0).mean()
    assert 0.35 < share < 0.65


def testSignalsFileFollowsItsRows(workdir: Path) -> None:
    from backtestlab.baselines import SignalsFile

    frame = handBars([100.0] * 6, [100.0] * 6)
    file = workdir / "signals.csv"
    with file.open("w", encoding="utf-8") as handle:
        handle.write("date,target\n2020-01-03,1\n2020-01-07,0.5\n")
    path = SignalsFile(path=str(file)).targets(frame, 0)
    assert path.tolist() == [0, 0, 1, 1, 0.5, 0.5]
    with file.open("w", encoding="utf-8") as handle:
        handle.write("date,target\n2020-01-03,2\n")
    other = workdir / "bad.csv"
    with other.open("w", encoding="utf-8") as handle:
        handle.write("date,target\n2020-01-03,2\n")
    with pytest.raises(SettingsError):
        SignalsFile(path=str(other)).check()
    with pytest.raises(SettingsError):
        SignalsFile(path=str(workdir / "missing.csv")).check()


def testTurtleNeverExceedsAllTheMoney() -> None:
    frame = randomBars(2, 700).frame
    path = NEWSTRATEGIES["turtle"]().targets(frame, 250)
    assert path.max() <= 1.0
    assert path.max() > 0


# the state of a path after a shift of the start, which must agree after the warm up
@pytest.mark.parametrize(
    "name",
    ["ema-crossover", "macd", "adx-trend", "rsi-reversion", "atr-sizing", "volatility-target"],
)
def testStartingEarlierOrLaterGivesTheSamePathAfterTheWarmup(name: str) -> None:
    strategy = NEWSTRATEGIES[name]()
    frame = randomBars(41, strategy.warmupBars + 400).frame
    shifted = frame.iloc[30:]
    begin = strategy.warmupBars + 30
    full = strategy.targets(frame, begin)[begin:]
    late = strategy.targets(shifted, begin - 30)[begin - 30 :]
    assert np.mean(np.abs(full - late) < 1e-6) > 0.97


def testReplaceKeepsAStrategyFrozen() -> None:
    strategy = replace(PriceAboveMovingAverage(), window=100)
    assert strategy.window == 100
    assert sma(np.arange(5.0), 2)[-1] == 3.5

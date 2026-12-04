import numpy as np
import pytest
from vectorhelpers import isCausal, randomBars

from backtestlab.engine import runEngine
from backtestlab.errors import DataError, SettingsError
from backtestlab.presets import INDIA
from backtestlab.secondseries import INDEXCOLUMN, IndexRegime, RelativeStrengthTrend, withIndex
from backtestlab.vectordriver import runVector
from backtestlab.window import chooseWindow


def testWithIndexLinesUpByDateAndCarriesTheLastValueForward() -> None:
    stock = randomBars(1, 60)
    index = randomBars(2, 60)
    thinner = index.frame.iloc[::2]
    joined = withIndex(stock, type(index)(thinner, index.source, index.notes))
    column = joined.frame[INDEXCOLUMN]
    assert len(column) == 60
    assert column.iloc[0] == thinner["close"].iloc[0]
    assert column.iloc[1] == thinner["close"].iloc[0]
    assert column.iloc[2] == thinner["close"].iloc[1]


def testBothStrategiesNeedTheIndexColumn() -> None:
    frame = randomBars(3, 400).frame
    for strategy in (IndexRegime(), RelativeStrengthTrend()):
        with pytest.raises(DataError, match="withIndex"):
            strategy.targets(frame, 0)


def testIndexRegimeIsCashWhileTheIndexFalls() -> None:
    stock = randomBars(4, 500)
    falling = randomBars(5, 500)
    frame = withIndex(stock, falling).frame.copy()
    frame[INDEXCOLUMN] = np.linspace(200.0, 50.0, len(frame))
    assert IndexRegime(indexWindow=50).targets(frame, 100).sum() == 0
    frame[INDEXCOLUMN] = np.linspace(50.0, 200.0, len(frame))
    assert IndexRegime(indexWindow=50).targets(frame, 100)[100:].min() == 1


def testNoLookAheadAndTheEngineAgrees() -> None:
    prices = withIndex(randomBars(6, 600), randomBars(7, 600))
    for strategy in (
        IndexRegime(innerName="price-above-ma", innerParams="window=50", indexWindow=100),
        RelativeStrengthTrend(window=60),
    ):
        assert isCausal(strategy, prices.frame, strategy.warmupBars - 1)
        window = chooseWindow(prices, strategy.warmupBars, None, None)
        fast = runVector(prices, strategy, INDIA, window)
        slow = runEngine(prices, strategy, INDIA, window)
        assert fast.fills == slow.fills


def testBadSettings() -> None:
    with pytest.raises(SettingsError):
        IndexRegime(indexWindow=1).check()
    with pytest.raises(SettingsError):
        RelativeStrengthTrend(window=1).check()


def testAnIndexThatStartsLateAddsANote() -> None:
    stock = randomBars(8, 300)
    index = randomBars(9, 300)
    late = type(index)(index.frame.iloc[100:], index.source, index.notes)
    assert any("starts on" in note for note in withIndex(stock, late).notes)
    assert not any("starts on" in note for note in withIndex(stock, index).notes)

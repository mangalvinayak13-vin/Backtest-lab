from typing import Any

import numpy as np
import pandas as pd
import pytest
from vectorhelpers import businessIndex, isCausal, randomBars

from backtestlab.errors import SettingsError
from backtestlab.extras import EWMACSCALARS, EwmacTrend, FaberTiming
from backtestlab.indicators import aroonOscillator, kaufman, trix, vortex
from backtestlab.strategylist import NEWSTRATEGIES

BAD: list[tuple[str, dict[str, Any]]] = [
    ("faber-timing", {"months": 1}),
    ("ewmac", {"fast": 1}),
    ("ewmac", {"fast": 20, "slow": 20}),
    ("ewmac", {"scalar": -1.0}),
    ("kaufman-trend", {"fast": 30}),
    ("aroon-trend", {"window": 1}),
    ("vortex-trend", {"window": 1}),
    ("trix-trend", {"window": 1}),
    ("cumulative-rsi", {"buyBelow": 0.0}),
    ("breakout-ensemble", {"windows": "3"}),
    ("elder-ray", {"window": 1}),
]


@pytest.mark.parametrize(("name", "changes"), BAD)
def testBadExtraSettingsAreRefused(name: str, changes: dict[str, Any]) -> None:
    with pytest.raises(SettingsError):
        NEWSTRATEGIES[name](**changes).check()


def testAroonIsAtItsMaximumInASteadyRise() -> None:
    high = np.arange(1.0, 41.0)
    result = aroonOscillator(high, high - 1, 25)
    assert np.isnan(result[:25]).all()
    assert result[25:] == pytest.approx(100.0)


def testAroonIsNegativeInASteadyFall() -> None:
    high = np.arange(40.0, 0.0, -1.0)
    assert aroonOscillator(high, high - 1, 25)[-1] == pytest.approx(-100.0)


def testVortexLeadsInARise() -> None:
    high = np.arange(1.0, 41.0)
    plus, minus = vortex(high, high - 1, high - 0.5, 14)
    assert plus[-1] > minus[-1]


def testKaufmanLagsAStraightLineByTheFastWeight() -> None:
    close = np.arange(1.0, 101.0)
    result = kaufman(close, 10, 2, 30)
    assert result[10] == close[10]
    assert close[-1] - result[-1] == pytest.approx(1.25)


def testTrixIsPositiveInARiseAndNegativeInAFall() -> None:
    assert trix(np.linspace(100, 200, 200), 15)[-1] > 0
    assert trix(np.linspace(200, 100, 200), 15)[-1] < 0


def testFaberHoldsAWholeMonthAndSwitchesOnTheMonthChange() -> None:
    index = businessIndex(23 * 16)
    close = np.concatenate([np.linspace(100, 200, 23 * 12), np.linspace(200, 50, 23 * 4)])
    frame = pd.DataFrame({"open": close, "high": close, "low": close, "close": close}, index=index)
    path = FaberTiming().targets(frame, 0)
    stamps = pd.DatetimeIndex(frame.index)
    months = np.asarray(stamps.year) * 12 + np.asarray(stamps.month)
    for month in np.unique(months):
        assert len(set(path[months == month])) == 1
    assert path[:100].max() == 0.0
    assert path[23 * 12 - 5] == 1.0
    assert path[-1] == 0.0


def testEwmacAcceptsAnyNumberOfDays() -> None:
    frame = randomBars(5, 600).frame
    for fast in (3, 10, 30):
        strategy = EwmacTrend(fast=fast)
        strategy.check()
        path = strategy.targets(frame, strategy.warmupBars - 1)
        assert not np.isnan(path).any()
        assert path.min() >= 0.0
        assert path.max() <= 1.0


def testEwmacSlowDefaultsToFourTimesFast() -> None:
    assert EwmacTrend(fast=10).slowDays == 40
    assert EwmacTrend(fast=10, slow=70).slowDays == 70


def testEwmacScalarIsCarversValueWhenTabledAndBetweenNeighboursOtherwise() -> None:
    assert EwmacTrend(fast=16).scalarValue() == EWMACSCALARS[16]
    middle = EwmacTrend(fast=24).scalarValue()
    assert EWMACSCALARS[32] < middle < EWMACSCALARS[16]
    assert EwmacTrend(fast=10, scalar=4.0).scalarValue() == 4.0


def testEwmacIsCausalWithCustomDays() -> None:
    strategy = EwmacTrend(fast=10, slow=90)
    assert isCausal(strategy, randomBars(8, 500).frame, strategy.warmupBars - 1)

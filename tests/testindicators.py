import numpy as np
import pytest
from vectorhelpers import randomBars

from backtestlab.indicators import (
    adx,
    atr,
    bollinger,
    cci,
    chaikinMoneyFlow,
    ema,
    internalBarStrength,
    macd,
    moneyFlowIndex,
    onBalanceVolume,
    parabolicSar,
    rsi,
    sma,
    smooth,
    stochastic,
    supertrend,
    trueRange,
    wilder,
)
from backtestlab.signals import crossedAbove, latch, runLength, withinBars


# the same data every time
def series(seed: int = 1, bars: int = 300) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    frame = randomBars(seed, bars).frame
    high = np.asarray(frame["high"].values, dtype=float)
    low = np.asarray(frame["low"].values, dtype=float)
    return high, low, np.asarray(frame["close"].values, dtype=float)


# a slow loop that follows the textbook words, to check the fast version against
def slowSmooth(values: np.ndarray, window: int, alpha: float) -> np.ndarray:
    result = np.full(len(values), np.nan)
    result[window - 1] = values[:window].mean()
    for place in range(window, len(values)):
        result[place] = result[place - 1] + alpha * (values[place] - result[place - 1])
    return result


def testSmoothStartsFromTheSimpleAverage() -> None:
    values = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    result = ema(values, 3)
    assert np.isnan(result[:2]).all()
    assert result[2] == pytest.approx(2.0)
    assert result[3] == pytest.approx(3.0)
    assert result[4] == pytest.approx(4.0)


def testSmoothSkipsLeadingNan() -> None:
    values = np.array([np.nan, np.nan, 1.0, 2.0, 3.0, 4.0, 5.0])
    result = smooth(values, 3, 0.5)
    assert np.isnan(result[:4]).all()
    assert result[4] == pytest.approx(2.0)
    assert result[5] == pytest.approx(3.0)


def testEmaAndWilderMatchASlowLoop() -> None:
    close = series()[2]
    assert np.allclose(ema(close, 10)[9:], slowSmooth(close, 10, 2 / 11)[9:])
    assert np.allclose(wilder(close, 14)[13:], slowSmooth(close, 14, 1 / 14)[13:])


def testTrueRangeByHand() -> None:
    high = np.array([10.0, 12.0, 11.0])
    low = np.array([8.0, 9.0, 7.0])
    close = np.array([9.0, 11.0, 8.0])
    result = trueRange(high, low, close)
    assert np.isnan(result[0])
    assert result[1] == 3.0
    assert result[2] == 4.0


def testAtrIsWilderOfTrueRange() -> None:
    high, low, close = series()
    expected = wilder(trueRange(high, low, close), 14)
    assert np.allclose(atr(high, low, close, 14)[14:], expected[14:])
    assert np.isnan(atr(high, low, close, 14)[:14]).all()
    assert not np.isnan(atr(high, low, close, 14)[14])


# the closes of the well known worked example of the relative strength index
TEXTBOOK = [
    44.34,
    44.09,
    44.15,
    43.61,
    44.33,
    44.83,
    45.10,
    45.42,
    45.84,
    46.08,
    45.89,
    46.03,
    45.61,
    46.28,
    46.28,
    46.00,
    46.03,
    46.41,
    46.22,
    45.64,
]


def testRsiOfTheTextbookExample() -> None:
    result = rsi(np.array(TEXTBOOK), 14)
    assert np.isnan(result[:14]).all()
    assert result[14] == pytest.approx(70.5, abs=0.2)
    assert result[15] == pytest.approx(66.3, abs=0.2)


def testRsiMatchesASlowLoop() -> None:
    close = series()[2]
    change = np.diff(close)
    gains, losses = np.maximum(change, 0), np.maximum(-change, 0)
    gain = slowSmooth(np.concatenate([[np.nan], gains])[1:], 14, 1 / 14)
    loss = slowSmooth(np.concatenate([[np.nan], losses])[1:], 14, 1 / 14)
    expected = 100 - 100 / (1 + gain / loss)
    assert np.allclose(rsi(close, 14)[14:], expected[13:], atol=1e-9)


def testRsiOfAFlatAndRisingSeries() -> None:
    assert rsi(np.arange(1.0, 30.0), 14)[-1] == 100.0
    assert rsi(np.full(30, 5.0), 14)[-1] == 50.0


def testBollingerUsesTheWholeGroupDeviation() -> None:
    close = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    lower, middle, upper = bollinger(close, 5, 2.0)
    assert middle[-1] == 3.0
    assert upper[-1] == pytest.approx(3.0 + 2 * np.sqrt(2.0))
    assert lower[-1] == pytest.approx(3.0 - 2 * np.sqrt(2.0))


def testMacdIsFastMinusSlow() -> None:
    close = series()[2]
    line, signal = macd(close, 12, 26, 9)
    assert np.allclose(line[25:], (ema(close, 12) - ema(close, 26))[25:])
    assert np.isnan(signal[:33]).all()
    assert not np.isnan(signal[33])


def testStochasticByHand() -> None:
    high = np.array([10.0, 11.0, 12.0, 12.0])
    low = np.array([8.0, 9.0, 10.0, 9.0])
    close = np.array([9.0, 10.0, 11.0, 10.0])
    slowK, slowD = stochastic(high, low, close, 3, 1, 1)
    assert slowK[2] == pytest.approx(100 * (11 - 8) / (12 - 8))
    assert slowK[3] == pytest.approx(100 * (10 - 9) / (12 - 9))
    assert slowD[3] == slowK[3]


def testCciMatchesASlowLoop() -> None:
    high, low, close = series()
    typical = (high + low + close) / 3
    window = typical[100:120]
    expected = (window[-1] - window.mean()) / (0.015 * np.abs(window - window.mean()).mean())
    assert cci(high, low, close, 20)[119] == pytest.approx(expected)


def testAdxMatchesWildersSumMethod() -> None:
    high, low, close = series(3, 200)
    window = 14
    plus = np.maximum(np.diff(high), 0)
    minus = np.maximum(-np.diff(low), 0)
    both = np.diff(high) > -np.diff(low)
    plus, minus = np.where(both, plus, 0.0), np.where(~both, minus, 0.0)
    trueRanges = trueRange(high, low, close)[1:]

    def total(values: np.ndarray) -> np.ndarray:
        result = np.full(len(values), np.nan)
        result[window - 1] = values[:window].sum()
        for place in range(window, len(values)):
            result[place] = result[place - 1] - result[place - 1] / window + values[place]
        return result

    plusIndex = 100 * total(plus) / total(trueRanges)
    minusIndex = 100 * total(minus) / total(trueRanges)
    movement = 100 * np.abs(plusIndex - minusIndex) / (plusIndex + minusIndex)
    expected = slowSmooth(movement[window - 1 :], window, 1 / window)
    strength, plusLine, minusLine = adx(high, low, close, window)
    assert np.allclose(plusLine[window:], plusIndex[window - 1 :])
    assert np.allclose(minusLine[window:], minusIndex[window - 1 :])
    assert np.allclose(strength[2 * window - 1 :], expected[window - 1 :], atol=1e-9)


def testParabolicSarByHand() -> None:
    high = np.array([10.0, 11.0, 12.0, 13.0, 9.0])
    low = np.array([9.0, 10.0, 11.0, 12.0, 8.0])
    close = np.array([9.5, 10.5, 11.5, 12.5, 8.5])
    rising, dots = parabolicSar(high, low, close, 0.02, 0.02, 0.2)
    assert rising.tolist() == [False, True, True, True, False]
    assert dots[1] == 9.0
    assert dots[2] == 9.0
    assert dots[3] == pytest.approx(9.12)
    assert dots[4] == 13.0


def testSupertrendFollowsATrend() -> None:
    steps = np.arange(120.0)
    close = np.concatenate([100 + steps, 220 - steps])
    high, low = close + 1, close - 1
    line, rising = supertrend(high, low, close, 10, 3.0)
    assert rising[100]
    assert not rising[-1]
    assert line[100] < close[100]
    assert line[-1] > close[-1]


def testVolumeIndicatorsByHand() -> None:
    close = np.array([10.0, 11.0, 10.0, 12.0])
    volume = np.array([100.0, 200.0, 300.0, 400.0])
    assert onBalanceVolume(close, volume).tolist() == [0.0, 200.0, -100.0, 300.0]
    high, low = close + 1, close - 1
    assert chaikinMoneyFlow(high, low, close, volume, 2)[1] == 0.0
    result = moneyFlowIndex(high, low, close, volume, 2)
    assert result[2] == pytest.approx(100 - 100 / (1 + (11 * 200) / (10 * 300)))


def testInternalBarStrength() -> None:
    result = internalBarStrength(
        np.array([12.0, 10.0]), np.array([8.0, 10.0]), np.array([11.0, 10.0])
    )
    assert result[0] == 0.75
    assert np.isnan(result[1])


def testLatchHoldsFromEntryToExitAndExitWins() -> None:
    entries = np.array([0, 1, 0, 0, 1, 1, 0, 1], dtype=bool)
    exits = np.array([0, 0, 0, 1, 0, 1, 0, 0], dtype=bool)
    assert latch(entries, exits, 0).tolist() == [0, 1, 1, 0, 1, 0, 0, 1]
    assert latch(entries, exits, 5).tolist() == [0, 0, 0, 0, 0, 0, 0, 1]


def testSignalHelpers() -> None:
    fast = np.array([1.0, 2.0, 3.0, 2.0])
    slow = np.array([2.0, 2.0, 2.0, 2.0])
    assert crossedAbove(fast, slow).tolist() == [False, False, True, False]
    assert runLength(np.array([0, 1, 1, 0, 1], dtype=bool)).tolist() == [0, 1, 2, 0, 1]
    assert withinBars(np.array([1, 0, 0, 0, 0], dtype=bool), 3).tolist() == [
        True,
        True,
        True,
        False,
        False,
    ]


def testSmaIsNanUntilFull() -> None:
    result = sma(np.array([1.0, 2.0, 3.0, 4.0]), 3)
    assert np.isnan(result[:2]).all()
    assert result[2:].tolist() == [2.0, 3.0]

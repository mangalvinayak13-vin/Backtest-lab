from dataclasses import dataclass
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd

Floats = npt.NDArray[np.float64]
Flags = npt.NDArray[np.bool]

DAYSPERYEAR = 252
SQUEEZE = 0.015


# a pandas result as a plain array of floats
def asFloats(values: Any) -> Floats:
    return np.asarray(values, dtype=np.float64)


# the values moved later by some bars, so each bar sees an earlier one (nan at the start)
def earlier(values: Floats, bars: int) -> Floats:
    result = np.full(len(values), np.nan)
    if bars < len(values):
        result[bars:] = values[: len(values) - bars]
    return result


# a divided by b, with nan wherever b is zero
def divide(top: Floats, bottom: Floats) -> Floats:
    with np.errstate(divide="ignore", invalid="ignore"):
        return asFloats(np.where(bottom != 0, top / bottom, np.nan))


# the position of the first real number, or the length when there is none
def firstValid(values: Floats) -> int:
    found = np.flatnonzero(~np.isnan(values))
    return int(found[0]) if len(found) else len(values)


# the simple average of the last window values, nan until there are window of them
def sma(values: Floats, window: int) -> Floats:
    return asFloats(pd.Series(values).rolling(window).mean().values)


# the highest of the last window values, today included
def highest(values: Floats, window: int) -> Floats:
    return asFloats(pd.Series(values).rolling(window).max().values)


# the lowest of the last window values, today included
def lowest(values: Floats, window: int) -> Floats:
    return asFloats(pd.Series(values).rolling(window).min().values)


# the sum of the last window values
def rollingSum(values: Floats, window: int) -> Floats:
    return asFloats(pd.Series(values).rolling(window).sum().values)


# the median of the last window values
def rollingMedian(values: Floats, window: int) -> Floats:
    return asFloats(pd.Series(values).rolling(window).median().values)


# the standard deviation of the last window values, from a sample or from the whole group
def deviation(values: Floats, window: int, sample: bool) -> Floats:
    return asFloats(pd.Series(values).rolling(window).std(ddof=1 if sample else 0).values)


# an exponential average that starts from the simple average of the first window values
def smooth(values: Floats, window: int, alpha: float) -> Floats:
    result = np.full(len(values), np.nan)
    valid = np.flatnonzero(~np.isnan(values))
    if len(valid) < window:
        return result
    seed = int(valid[0]) + window - 1
    prepared = np.full(len(values), np.nan)
    prepared[seed] = values[valid[0] : seed + 1].mean()
    prepared[seed + 1 :] = values[seed + 1 :]
    return asFloats(pd.Series(prepared).ewm(alpha=alpha, adjust=False).mean().values)


# the usual exponential moving average, with weight 2 divided by (window + 1)
def ema(values: Floats, window: int) -> Floats:
    return smooth(values, window, 2.0 / (window + 1))


# Wilder's smoothing, an exponential average with weight 1 divided by the window
def wilder(values: Floats, window: int) -> Floats:
    return smooth(values, window, 1.0 / window)


# the biggest of today's range and the two gaps from yesterday's close (nan on the first bar)
def trueRange(high: Floats, low: Floats, close: Floats) -> Floats:
    previous = earlier(close, 1)
    return asFloats(
        np.maximum.reduce([high - low, np.abs(high - previous), np.abs(low - previous)])
    )


# the average true range, Wilder's smoothing of the true range
def atr(high: Floats, low: Floats, close: Floats, window: int) -> Floats:
    return wilder(trueRange(high, low, close), window)


# the typical price of a bar, the mean of high, low and close
def typicalPrice(high: Floats, low: Floats, close: Floats) -> Floats:
    return (high + low + close) / 3


# Wilder's relative strength index, from 0 to 100
def rsi(close: Floats, window: int) -> Floats:
    change = close - earlier(close, 1)
    gains = wilder(np.maximum(change, 0.0), window)
    losses = wilder(np.maximum(-change, 0.0), window)
    strength = 100 - 100 / (1 + divide(gains, losses))
    flat = np.where(gains == 0, 50.0, 100.0)
    return asFloats(np.where(losses == 0, flat, strength))


# the MACD line (fast average minus slow average) and its signal line
def macd(close: Floats, fast: int, slow: int, signal: int) -> tuple[Floats, Floats]:
    line = ema(close, fast) - ema(close, slow)
    return line, ema(line, signal)


# the lower, middle and upper Bollinger bands, using the standard deviation of the whole group
def bollinger(close: Floats, window: int, widths: float) -> tuple[Floats, Floats, Floats]:
    middle = sma(close, window)
    wiggle = deviation(close, window, False)
    return middle - widths * wiggle, middle, middle + widths * wiggle


# how wide the Bollinger bands are compared with the middle line
def bandWidth(close: Floats, window: int, widths: float) -> Floats:
    lower, middle, upper = bollinger(close, window, widths)
    return divide(upper - lower, middle)


# the slow stochastic lines K and D, from 0 to 100
def stochastic(
    high: Floats, low: Floats, close: Floats, window: int, kSmoothing: int, dSmoothing: int
) -> tuple[Floats, Floats]:
    floor = lowest(low, window)
    raw = 100 * divide(close - floor, highest(high, window) - floor)
    slowK = sma(raw, kSmoothing)
    return slowK, sma(slowK, dSmoothing)


# every window of values as a row, each row ending on one bar, for the first full window on
def windows(values: Floats, window: int) -> Floats:
    rows = np.arange(len(values) - window + 1)[:, None] + np.arange(window)[None, :]
    return asFloats(values[rows])


# the Commodity Channel Index: how far the typical price is from its average, in mean deviations
def cci(high: Floats, low: Floats, close: Floats, window: int) -> Floats:
    typical = typicalPrice(high, low, close)
    result = np.full(len(close), np.nan)
    if len(close) < window:
        return result
    grid = windows(typical, window)
    middle = grid.mean(axis=1)
    meanMove = np.abs(grid - middle[:, None]).mean(axis=1)
    result[window - 1 :] = divide(grid[:, -1] - middle, SQUEEZE * meanMove)
    return result


# Wilder's directional movement: how far today's high rose above, or low fell below, yesterday's
def directionalMovement(high: Floats, low: Floats) -> tuple[Floats, Floats]:
    up = high - earlier(high, 1)
    down = earlier(low, 1) - low
    plus = asFloats(np.where((up > down) & (up > 0), up, 0.0))
    minus = asFloats(np.where((down > up) & (down > 0), down, 0.0))
    plus[:1] = np.nan
    minus[:1] = np.nan
    return plus, minus


# Wilder's average directional index with the plus and minus directional indexes
def adx(high: Floats, low: Floats, close: Floats, window: int) -> tuple[Floats, Floats, Floats]:
    plusMove, minusMove = directionalMovement(high, low)
    averageRange = atr(high, low, close, window)
    plusIndex = 100 * divide(wilder(plusMove, window), averageRange)
    minusIndex = 100 * divide(wilder(minusMove, window), averageRange)
    total = plusIndex + minusIndex
    ratio = 100 * divide(np.abs(plusIndex - minusIndex), total)
    movement = asFloats(np.where(total == 0, 0.0, ratio))
    return wilder(movement, window), plusIndex, minusIndex


# the highest high of the previous window bars, today left out
def previousHighest(high: Floats, window: int) -> Floats:
    return earlier(highest(high, window), 1)


# the lowest low of the previous window bars, today left out
def previousLowest(low: Floats, window: int) -> Floats:
    return earlier(lowest(low, window), 1)


# the Keltner channel: an exponential average of the close with bands of average true ranges
def keltner(
    high: Floats, low: Floats, close: Floats, emaWindow: int, atrWindow: int, widths: float
) -> tuple[Floats, Floats, Floats]:
    middle = ema(close, emaWindow)
    reach = widths * atr(high, low, close, atrWindow)
    return middle - reach, middle, middle + reach


# the middle of the highest high and the lowest low of the last window bars
def midpoint(high: Floats, low: Floats, window: int) -> Floats:
    return (highest(high, window) + lowest(low, window)) / 2


# the four Ichimoku lines that matter: conversion, base, and today's two cloud edges
def ichimoku(
    high: Floats, low: Floats, conversionWindow: int, baseWindow: int, spanWindow: int
) -> tuple[Floats, Floats, Floats, Floats]:
    conversion = midpoint(high, low, conversionWindow)
    base = midpoint(high, low, baseWindow)
    cloudA = earlier((conversion + base) / 2, baseWindow)
    cloudB = earlier(midpoint(high, low, spanWindow), baseWindow)
    return conversion, base, cloudA, cloudB


# where the close sits inside the day's range, 0 at the low and 1 at the high
def internalBarStrength(high: Floats, low: Floats, close: Floats) -> Floats:
    return divide(close - low, high - low)


# on-balance volume: a running total that adds the volume on up days and takes it off on down days
def onBalanceVolume(close: Floats, volume: Floats) -> Floats:
    direction = np.sign(np.diff(close, prepend=close[:1]))
    return asFloats(np.cumsum(direction * volume))


# the Money Flow Index, a volume weighted relative strength index from 0 to 100
def moneyFlowIndex(high: Floats, low: Floats, close: Floats, volume: Floats, window: int) -> Floats:
    typical = typicalPrice(high, low, close)
    flow = typical * volume
    change = typical - earlier(typical, 1)
    gained = rollingSum(flow * (change > 0), window)
    lost = rollingSum(flow * (change < 0), window)
    strength = 100 - 100 / (1 + divide(gained, lost))
    flat = np.where(gained == 0, 50.0, 100.0)
    return asFloats(np.where(lost == 0, flat, strength))


# Chaikin Money Flow: the share of the volume that closed near the high, from -1 to 1
def chaikinMoneyFlow(
    high: Floats, low: Floats, close: Floats, volume: Floats, window: int
) -> Floats:
    multiplier = divide((close - low) - (high - close), high - low)
    multiplier = asFloats(np.where(high > low, multiplier, 0.0))
    return divide(rollingSum(multiplier * volume, window), rollingSum(volume, window))


# the log return of each bar compared with the one before
def logReturns(close: Floats) -> Floats:
    return asFloats(np.log(close / earlier(close, 1)))


# the yearly volatility from the last window log returns
def realisedVolatility(close: Floats, window: int) -> Floats:
    return asFloats(deviation(logReturns(close), window, True) * np.sqrt(DAYSPERYEAR))


# the return over the last bars, close now divided by the close that many bars ago, minus one
def rollingReturn(close: Floats, bars: int) -> Floats:
    return close / earlier(close, bars) - 1


# the state of a Parabolic Stop And Reverse after one bar
@dataclass(frozen=True)
class SarState:
    rising: bool
    dot: float
    extreme: float
    factor: float


# one bar of the Parabolic Stop And Reverse while the trend is up
def stepUp(
    state: SarState, high: float, low: float, floor: float, steps: tuple[float, float, float]
) -> SarState:
    start, step, maximum = steps
    dot = min(state.dot + state.factor * (state.extreme - state.dot), floor)
    if low < dot:
        return SarState(False, state.extreme, low, start)
    if high > state.extreme:
        return SarState(True, dot, high, min(state.factor + step, maximum))
    return SarState(True, dot, state.extreme, state.factor)


# one bar of the Parabolic Stop And Reverse while the trend is down
def stepDown(
    state: SarState, high: float, low: float, ceiling: float, steps: tuple[float, float, float]
) -> SarState:
    start, step, maximum = steps
    dot = max(state.dot + state.factor * (state.extreme - state.dot), ceiling)
    if high > dot:
        return SarState(True, state.extreme, high, start)
    if low < state.extreme:
        return SarState(False, dot, low, min(state.factor + step, maximum))
    return SarState(False, dot, state.extreme, state.factor)


# Wilder's Parabolic Stop And Reverse: whether the trend is up on each bar, and the dot
def parabolicSar(
    high: Floats, low: Floats, close: Floats, start: float, step: float, maximum: float
) -> tuple[Flags, Floats]:
    count = len(close)
    rising = np.zeros(count, dtype=bool)
    dots = np.full(count, np.nan)
    if count < 3:
        return rising, dots
    up = bool(close[1] >= close[0])
    state = SarState(
        up,
        float(low[0]) if up else float(high[0]),
        float(max(high[0], high[1])) if up else float(min(low[0], low[1])),
        start,
    )
    rising[1], dots[1] = state.rising, state.dot
    steps = (start, step, maximum)
    for t in range(2, count):
        if state.rising:
            state = stepUp(state, high[t], low[t], min(low[t - 1], low[t - 2]), steps)
        else:
            state = stepDown(state, high[t], low[t], max(high[t - 1], high[t - 2]), steps)
        rising[t], dots[t] = state.rising, state.dot
    return rising, dots


# the lower Supertrend band moves up with the price but never down while the close stays above it
def nextLower(basic: float, previous: float, previousClose: float) -> float:
    return basic if basic > previous or previousClose < previous else previous


# the upper Supertrend band moves down with the price but never up while the close stays below it
def nextUpper(basic: float, previous: float, previousClose: float) -> float:
    return basic if basic < previous or previousClose > previous else previous


# the Supertrend line and whether the close is above it (an up trend) on each bar
def supertrend(
    high: Floats, low: Floats, close: Floats, window: int, multiplier: float
) -> tuple[Floats, Flags]:
    average = atr(high, low, close, window)
    middle = (high + low) / 2
    upperBasic = middle + multiplier * average
    lowerBasic = middle - multiplier * average
    upper, lower = upperBasic.copy(), lowerBasic.copy()
    rising = np.zeros(len(close), dtype=bool)
    for t in range(firstValid(average) + 1, len(close)):
        lower[t] = nextLower(lowerBasic[t], lower[t - 1], close[t - 1])
        upper[t] = nextUpper(upperBasic[t], upper[t - 1], close[t - 1])
        rising[t] = close[t] >= lower[t] if rising[t - 1] else close[t] > upper[t]
    line = np.where(rising, lower, upper)
    return asFloats(np.where(np.isnan(average), np.nan, line)), rising


# Kaufman's adaptive moving average: it follows the price fast in a trend and slowly in a mess
def kaufman(close: Floats, window: int, fast: int, slow: int) -> Floats:
    result = np.full(len(close), np.nan)
    if len(close) <= window:
        return result
    travel = rollingSum(np.abs(close - earlier(close, 1)), window)
    efficiency = divide(np.abs(close - earlier(close, window)), travel)
    fastWeight, slowWeight = 2.0 / (fast + 1), 2.0 / (slow + 1)
    weight = (efficiency * (fastWeight - slowWeight) + slowWeight) ** 2
    result[window] = close[window]
    weight = np.where(np.isnan(weight), slowWeight**2, weight)
    for t in range(window + 1, len(close)):
        result[t] = result[t - 1] + weight[t] * (close[t] - result[t - 1])
    return result


# how many bars ago the highest value of the last window + 1 bars was, most recent one if tied
def barsSinceHighest(values: Floats, window: int) -> Floats:
    result = np.full(len(values), np.nan)
    if len(values) > window:
        grid = windows(values, window + 1)
        result[window:] = np.argmax(grid[:, ::-1], axis=1)
    return result


# Chande's Aroon oscillator: how recent the highest high is minus how recent the lowest low is
def aroonOscillator(high: Floats, low: Floats, window: int) -> Floats:
    up = 100 * (window - barsSinceHighest(high, window)) / window
    down = 100 * (window - barsSinceHighest(-low, window)) / window
    return up - down


# the Vortex indicator lines: upward and downward movement compared with the true range
def vortex(high: Floats, low: Floats, close: Floats, window: int) -> tuple[Floats, Floats]:
    total = rollingSum(trueRange(high, low, close), window)
    plus = rollingSum(np.abs(high - earlier(low, 1)), window)
    minus = rollingSum(np.abs(low - earlier(high, 1)), window)
    return divide(plus, total), divide(minus, total)


# TRIX: the one bar change of a triple smoothed exponential average
def trix(close: Floats, window: int) -> Floats:
    third = ema(ema(ema(close, window), window), window)
    return third / earlier(third, 1) - 1

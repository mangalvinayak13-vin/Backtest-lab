from dataclasses import dataclass
from typing import ClassVar

import numpy as np
import pandas as pd

from backtestlab.errors import SettingsError
from backtestlab.indicators import (
    Floats,
    aroonOscillator,
    earlier,
    ema,
    kaufman,
    previousHighest,
    previousLowest,
    rollingSum,
    rsi,
    sma,
    trix,
    vortex,
)
from backtestlab.signals import latch
from backtestlab.vectorstrategy import (
    VectorStrategy,
    column,
    emaWarmup,
    finish,
    parseWhole,
    wilderWarmup,
)

# Carver's scalars that bring each EWMAC speed to the same average size, written from memory
EWMACSCALARS = {2: 10.6, 4: 7.5, 8: 5.3, 16: 3.75, 32: 2.65, 64: 1.87}
FORECASTCAP = 20.0
VOLATILITYSPAN = 35


# Connors and Alvarez: buy when the 2 day sum of the 2 period relative strength index is low
@dataclass(frozen=True)
class CumulativeRSI(VectorStrategy):
    description: ClassVar[str] = (
        "Buys when the Relative Strength Index, added up over a few days, is low while the "
        "close is above its 200 day average, and sells when the 2 period index is high."
    )
    rsiWindow: int = 2
    days: int = 2
    buyBelow: float = 35.0
    sellAbove: float = 65.0
    trendWindow: int = 200

    # the long trend average is the longest need
    @property
    def warmupBars(self) -> int:
        return max(self.trendWindow, wilderWarmup(self.rsiWindow) + self.days)

    # windows at least 1 and the levels in order
    def check(self) -> None:
        if min(self.rsiWindow, self.days, self.trendWindow) < 1 or not (
            0 < self.buyBelow < self.days * 100 and 0 < self.sellAbove < 100
        ):
            raise SettingsError(
                f"cumulative-rsi needs windows of 1 or more, a buyBelow above 0 and a sellAbove "
                f"from 0 to 100, but they are {self.rsiWindow}, {self.days}, {self.trendWindow}, "
                f"{self.buyBelow} and {self.sellAbove}."
            )

    # buy a low sum in an up trend, sell a high reading
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = column(frame, "close")
        strength = rsi(close, self.rsiWindow)
        entries = (close > sma(close, self.trendWindow)) & (
            rollingSum(strength, self.days) < self.buyBelow
        )
        return latch(entries, strength > self.sellAbove, start)


# Faber: invested during a month when the last month end close was above its 10 month average
@dataclass(frozen=True)
class FaberTiming(VectorStrategy):
    description: ClassVar[str] = (
        "Invested for a whole month when the last month end close was above the average of the "
        "last 10 month end closes (Faber's timing rule). The switch happens on the second "
        "trading day of the month."
    )
    months: int = 10

    # about 23 trading days in a month
    @property
    def warmupBars(self) -> int:
        return (self.months + 1) * 23

    # at least 2 months
    def check(self) -> None:
        if self.months < 2:
            raise SettingsError(f"faber-timing needs months >= 2, but months is {self.months}.")

    # the signal of the month before decides the month now
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        stamps = pd.DatetimeIndex(frame.index)
        keys = np.asarray(stamps.year) * 12 + np.asarray(stamps.month)
        ends = pd.Series(column(frame, "close")).groupby(keys).last()
        average = ends.rolling(self.months).mean()
        signal = np.asarray((ends > average).values, dtype=float)
        position = np.searchsorted(np.asarray(ends.index), keys)
        before = np.concatenate([[0.0], signal])[position]
        return finish(before)


# Kaufman: invested while the close is above his adaptive moving average
@dataclass(frozen=True)
class KaufmanTrend(VectorStrategy):
    description: ClassVar[str] = (
        "Invested while the close is above Kaufman's adaptive moving average, which speeds up "
        "in smooth trends and slows down in choppy markets."
    )
    window: int = 10
    fast: int = 2
    slow: int = 30

    # the average forgets its start slowly
    @property
    def warmupBars(self) -> int:
        return self.window + 10 * self.slow

    # the speeds must be ordered
    def check(self) -> None:
        if not 1 <= self.fast < self.slow or self.window < 2:
            raise SettingsError(
                f"kaufman-trend needs window >= 2 and 1 <= fast < slow, but they are "
                f"{self.window}, {self.fast} and {self.slow}."
            )

    # fully invested while the close is above the adaptive average
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = column(frame, "close")
        return finish(np.where(close > kaufman(close, self.window, self.fast, self.slow), 1.0, 0.0))


# Chande: invested while the highest high is more recent than the lowest low
@dataclass(frozen=True)
class AroonTrend(VectorStrategy):
    description: ClassVar[str] = (
        "Invested while the Aroon oscillator is above zero, which means the highest high of "
        "the window is more recent than its lowest low."
    )
    window: int = 25

    # one window plus the bar before
    @property
    def warmupBars(self) -> int:
        return self.window + 1

    # at least 2 bars
    def check(self) -> None:
        if self.window < 2:
            raise SettingsError(f"aroon-trend needs window >= 2, but window is {self.window}.")

    # fully invested while highs are newer than lows
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        oscillator = aroonOscillator(column(frame, "high"), column(frame, "low"), self.window)
        return finish(np.where(oscillator > 0, 1.0, 0.0))


# Botes and Siepman: invested while upward movement beats downward movement
@dataclass(frozen=True)
class VortexTrend(VectorStrategy):
    description: ClassVar[str] = (
        "Invested while the positive Vortex line is above the negative one, which means "
        "upward movement is larger than downward movement."
    )
    window: int = 14

    # one window plus the bar before
    @property
    def warmupBars(self) -> int:
        return self.window + 1

    # at least 2 bars
    def check(self) -> None:
        if self.window < 2:
            raise SettingsError(f"vortex-trend needs window >= 2, but window is {self.window}.")

    # fully invested while the positive line leads
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        plus, minus = vortex(
            column(frame, "high"), column(frame, "low"), column(frame, "close"), self.window
        )
        return finish(np.where(plus > minus, 1.0, 0.0))


# Hutson: invested while the triple smoothed average is rising
@dataclass(frozen=True)
class TrixTrend(VectorStrategy):
    description: ClassVar[str] = (
        "Invested while TRIX, the one day change of a triple smoothed exponential average, "
        "is above zero."
    )
    window: int = 15

    # three nested averages
    @property
    def warmupBars(self) -> int:
        return 3 * emaWarmup(self.window)

    # at least 2 bars
    def check(self) -> None:
        if self.window < 2:
            raise SettingsError(f"trix-trend needs window >= 2, but window is {self.window}.")

    # fully invested while the smoothed average rises
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        return finish(np.where(trix(column(frame, "close"), self.window) > 0, 1.0, 0.0))


# the Turtle breakout rule at several speeds, averaged, as trend followers do with many lookbacks
@dataclass(frozen=True)
class BreakoutEnsemble(VectorStrategy):
    description: ClassVar[str] = (
        "Runs the Donchian breakout rule at several window lengths (exit at half the window) "
        "and invests the share of them that are in a trade."
    )
    windows: str = "20,50,100,200"

    # the longest window decides
    @property
    def warmupBars(self) -> int:
        return max(parseWhole(self.windows, "windows")) + 1

    # every window at least 4
    def check(self) -> None:
        if min(parseWhole(self.windows, "windows")) < 4:
            raise SettingsError(f"breakout-ensemble needs windows >= 4, but it is {self.windows}.")

    # the average of the latched breakout states
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close, high, low = column(frame, "close"), column(frame, "high"), column(frame, "low")
        states = [
            latch(
                close > previousHighest(high, size),
                close < previousLowest(low, size // 2),
                start,
            )
            for size in parseWhole(self.windows, "windows")
        ]
        return finish(np.mean(states, axis=0), start)


# Carver: the gap between a fast and a slow average, measured in daily price moves
@dataclass(frozen=True)
class EwmacTrend(VectorStrategy):
    description: ClassVar[str] = (
        "Carver's exponentially weighted moving average crossover: the gap between a fast and "
        "a slow average (slow 0 means 4 times fast) divided by the daily price volatility, "
        "scaled and capped. Any number of days can be chosen. Speeds outside Carver's table "
        "use an estimated scalar unless one is given. Long only, so a negative forecast is cash."
    )
    fast: int = 16
    slow: int = 0
    scalar: float = 0.0

    # the slow average is four times as long unless it is given
    @property
    def slowDays(self) -> int:
        return self.slow if self.slow > 0 else 4 * self.fast

    @property
    def warmupBars(self) -> int:
        return emaWarmup(self.slowDays)

    # any fast speed of 2 or more is allowed, and slow must be longer than fast
    def check(self) -> None:
        if self.fast < 2:
            raise SettingsError(f"ewmac needs fast to be at least 2, but fast is {self.fast}.")
        if self.slowDays <= self.fast:
            raise SettingsError(
                f"ewmac needs slow to be above fast, but fast is {self.fast} and slow is "
                f"{self.slowDays}."
            )
        if self.scalar < 0:
            raise SettingsError(f"ewmac needs scalar to be 0 or more, but it is {self.scalar}.")

    # the scalar given, else Carver's value, else a straight line between his values on a log scale
    def scalarValue(self) -> float:
        if self.scalar > 0:
            return self.scalar
        if self.fast in EWMACSCALARS and self.slow == 0:
            return EWMACSCALARS[self.fast]
        speeds = sorted(EWMACSCALARS)
        logs = [float(np.log2(speed)) for speed in speeds]
        values = [float(np.log(EWMACSCALARS[speed])) for speed in speeds]
        point = float(np.log2(self.fast))
        return float(np.exp(np.interp(point, logs, values)))

    # the forecast scaled to 0 to 1 by dividing by its cap
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = column(frame, "close")
        change = close - earlier(close, 1)
        spread = np.sqrt(ema(change**2, VOLATILITYSPAN))
        gap = ema(close, self.fast) - ema(close, self.slowDays)
        with np.errstate(divide="ignore", invalid="ignore"):
            forecast = gap / spread * self.scalarValue()
        return finish(np.clip(forecast, 0.0, FORECASTCAP) / FORECASTCAP)


# Elder: buy a pullback inside a rising trend
@dataclass(frozen=True)
class ElderRay(VectorStrategy):
    description: ClassVar[str] = (
        "Buys when the exponential average is rising and bear power (the low minus the "
        "average) is below zero but rising, and sells when the average turns down."
    )
    window: int = 13

    # the average needs time to settle
    @property
    def warmupBars(self) -> int:
        return emaWarmup(self.window)

    # at least 2 bars
    def check(self) -> None:
        if self.window < 2:
            raise SettingsError(f"elder-ray needs window >= 2, but window is {self.window}.")

    # hold from a rising pullback to a falling average
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        average = ema(column(frame, "close"), self.window)
        bear = column(frame, "low") - average
        rising = average > earlier(average, 1)
        entries = rising & (bear < 0) & (bear > earlier(bear, 1))
        return latch(entries, average < earlier(average, 1), start)

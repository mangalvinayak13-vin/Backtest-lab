from dataclasses import dataclass
from typing import ClassVar

import pandas as pd

from backtestlab.errors import SettingsError
from backtestlab.indicators import (
    Floats,
    bollinger,
    cci,
    earlier,
    highest,
    internalBarStrength,
    lowest,
    rsi,
    sma,
    stochastic,
)
from backtestlab.signals import crossedAbove, latch, runLength
from backtestlab.vectorstrategy import VectorStrategy, column, wilderWarmup


# stop when the buy level is not below the sell level
def checkLevels(name: str, buyBelow: float, sellAbove: float) -> None:
    if not buyBelow < sellAbove:
        raise SettingsError(
            f"{name} needs buyBelow < sellAbove, but buyBelow is {buyBelow} and "
            f"sellAbove is {sellAbove}."
        )


# buy when the relative strength index is low, sell when it is high
@dataclass(frozen=True)
class RSIReversion(VectorStrategy):
    description: ClassVar[str] = (
        "Buys when the Relative Strength Index falls below a low level and sells when it rises "
        "above a high level."
    )
    window: int = 14
    buyBelow: float = 30.0
    sellAbove: float = 70.0

    # the index is a Wilder average
    @property
    def warmupBars(self) -> int:
        return wilderWarmup(self.window) + 1

    # the window must be at least 2 and the levels in order
    def check(self) -> None:
        if self.window < 2:
            raise SettingsError(f"rsi-reversion needs window >= 2, but window is {self.window}.")
        checkLevels("rsi-reversion", self.buyBelow, self.sellAbove)

    # hold from a low reading until a high reading
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        strength = rsi(column(frame, "close"), self.window)
        return latch(strength < self.buyBelow, strength > self.sellAbove, start)


# Connors and Alvarez: buy a very short term dip inside a long term up trend
@dataclass(frozen=True)
class ConnorsRSI2(VectorStrategy):
    description: ClassVar[str] = (
        "Buys when the 2 day Relative Strength Index is very low while the close is above its "
        "200 day average, and sells when the close is back above its 5 day average."
    )
    rsiWindow: int = 2
    buyBelow: float = 10.0
    trendWindow: int = 200
    exitWindow: int = 5

    # the long trend average is the longest need
    @property
    def warmupBars(self) -> int:
        return max(self.trendWindow, wilderWarmup(self.rsiWindow) + 1)

    # windows must be at least 1 and the buy level from 0 to 100
    def check(self) -> None:
        if min(self.rsiWindow, self.trendWindow, self.exitWindow) < 1 or not (
            0 < self.buyBelow < 100
        ):
            raise SettingsError(
                f"rsi2 needs windows of 1 or more and a buyBelow from 0 to 100, but they are "
                f"{self.rsiWindow}, {self.trendWindow}, {self.exitWindow} and {self.buyBelow}."
            )

    # a dip in an up trend is bought, a bounce above the short average is sold
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = column(frame, "close")
        trend = close > sma(close, self.trendWindow)
        entries = trend & (rsi(close, self.rsiWindow) < self.buyBelow)
        return latch(entries, close > sma(close, self.exitWindow), start)


# Connors and Alvarez: buy a 7 day low in an up trend, sell a 7 day high
@dataclass(frozen=True)
class DoubleSevens(VectorStrategy):
    description: ClassVar[str] = (
        "Buys when the close is the lowest of the last 7 closes while it is above its 200 day "
        "average, and sells when the close is the highest of the last 7."
    )
    window: int = 7
    trendWindow: int = 200

    # the long trend average is the longest need
    @property
    def warmupBars(self) -> int:
        return max(self.window, self.trendWindow)

    # both windows must be at least 2
    def check(self) -> None:
        if min(self.window, self.trendWindow) < 2:
            raise SettingsError(
                f"double-sevens needs windows of 2 or more, but window is {self.window} and "
                f"trendWindow is {self.trendWindow}."
            )

    # buy the low of the window in an up trend and sell its high
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = column(frame, "close")
        entries = (close > sma(close, self.trendWindow)) & (close <= lowest(close, self.window))
        return latch(entries, close >= highest(close, self.window), start)


# buy below the lower Bollinger band, sell back at the middle line
@dataclass(frozen=True)
class BollingerReversion(VectorStrategy):
    description: ClassVar[str] = (
        "Buys when the close falls below the lower Bollinger band and sells when it is back "
        "above the middle line."
    )
    window: int = 20
    deviations: float = 2.0

    # the bands need one window
    @property
    def warmupBars(self) -> int:
        return self.window

    # the window must be at least 2 and the band width above 0
    def check(self) -> None:
        if self.window < 2 or not self.deviations > 0:
            raise SettingsError(
                f"bollinger-reversion needs window >= 2 and deviations > 0, but window is "
                f"{self.window} and deviations is {self.deviations}."
            )

    # hold from a close under the lower band to a close over the middle line
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = column(frame, "close")
        lower, middle = bollinger(close, self.window, self.deviations)[:2]
        return latch(close < lower, close > middle, start)


# buy when the stochastic lines turn up from oversold, sell when they are overbought
@dataclass(frozen=True)
class StochasticReversion(VectorStrategy):
    description: ClassVar[str] = (
        "Buys when the stochastic K line crosses above the D line while both are low, and "
        "sells when the K line is high."
    )
    window: int = 14
    kSmoothing: int = 3
    dSmoothing: int = 3
    buyBelow: float = 20.0
    sellAbove: float = 80.0

    # the lines need the window plus both smoothings
    @property
    def warmupBars(self) -> int:
        return self.window + self.kSmoothing + self.dSmoothing

    # windows must be at least 1 and the levels in order
    def check(self) -> None:
        if min(self.window, self.kSmoothing, self.dSmoothing) < 1:
            raise SettingsError(
                f"stochastic-reversion needs windows of 1 or more, but they are {self.window}, "
                f"{self.kSmoothing} and {self.dSmoothing}."
            )
        checkLevels("stochastic-reversion", self.buyBelow, self.sellAbove)

    # a turn up from a low reading is bought, a high reading is sold
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        slowK, slowD = stochastic(
            column(frame, "high"),
            column(frame, "low"),
            column(frame, "close"),
            self.window,
            self.kSmoothing,
            self.dSmoothing,
        )
        low = (slowK < self.buyBelow) & (slowD < self.buyBelow)
        return latch(crossedAbove(slowK, slowD) & low, slowK > self.sellAbove, start)


# buy when the Commodity Channel Index is very low, sell when it is very high
@dataclass(frozen=True)
class CCIReversion(VectorStrategy):
    description: ClassVar[str] = (
        "Buys when the Commodity Channel Index falls below a low level and sells when it rises "
        "above a high level."
    )
    window: int = 20
    buyBelow: float = -100.0
    sellAbove: float = 100.0

    # the index needs one window
    @property
    def warmupBars(self) -> int:
        return self.window

    # the window must be at least 2 and the levels in order
    def check(self) -> None:
        if self.window < 2:
            raise SettingsError(f"cci-reversion needs window >= 2, but window is {self.window}.")
        checkLevels("cci-reversion", self.buyBelow, self.sellAbove)

    # hold from a low reading until a high reading
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        reading = cci(
            column(frame, "high"), column(frame, "low"), column(frame, "close"), self.window
        )
        return latch(reading < self.buyBelow, reading > self.sellAbove, start)


# buy when the close is near the low of its day, sell when it is near the high
@dataclass(frozen=True)
class IBSReversion(VectorStrategy):
    description: ClassVar[str] = (
        "Buys when the close is near the bottom of the day's range (internal bar strength below "
        "a low level) and sells when it is near the top."
    )
    buyBelow: float = 0.2
    sellAbove: float = 0.8

    # one bar is enough
    @property
    def warmupBars(self) -> int:
        return 1

    # the levels must be in order inside 0 to 1
    def check(self) -> None:
        if not 0 <= self.buyBelow < self.sellAbove <= 1:
            raise SettingsError(
                f"ibs-reversion needs 0 <= buyBelow < sellAbove <= 1, but they are "
                f"{self.buyBelow} and {self.sellAbove}."
            )

    # hold from a weak close until a strong close
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        strength = internalBarStrength(
            column(frame, "high"), column(frame, "low"), column(frame, "close")
        )
        return latch(strength < self.buyBelow, strength > self.sellAbove, start)


# buy after several lower closes in a row, sell on the first higher close
@dataclass(frozen=True)
class LosingStreak(VectorStrategy):
    description: ClassVar[str] = (
        "Buys after a number of lower closes in a row (optionally only above a long average) "
        "and sells on the first higher close."
    )
    days: int = 3
    trendWindow: int = 0

    # the trend average is optional
    @property
    def warmupBars(self) -> int:
        return max(self.days + 1, self.trendWindow)

    # at least one day, and a trend window of 0 (off) or 2 or more
    def check(self) -> None:
        if self.days < 1 or self.trendWindow == 1 or self.trendWindow < 0:
            raise SettingsError(
                f"losing-streak needs days >= 1 and trendWindow of 0 or 2 or more, but days is "
                f"{self.days} and trendWindow is {self.trendWindow}."
            )

    # hold from the end of a losing streak to the first rise
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = column(frame, "close")
        previous = earlier(close, 1)
        entries = runLength(close < previous) >= self.days
        if self.trendWindow:
            entries = entries & (close > sma(close, self.trendWindow))
        return latch(entries, close > previous, start)

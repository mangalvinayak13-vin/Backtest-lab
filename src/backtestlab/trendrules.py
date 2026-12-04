from dataclasses import dataclass
from typing import ClassVar

import numpy as np
import pandas as pd

from backtestlab.errors import SettingsError
from backtestlab.indicators import (
    Floats,
    adx,
    earlier,
    ema,
    ichimoku,
    macd,
    parabolicSar,
    sma,
    supertrend,
)
from backtestlab.vectorstrategy import (
    VectorStrategy,
    column,
    emaWarmup,
    finish,
    parseWhole,
    wilderWarmup,
)


# invested while the short exponential average is above the long one
@dataclass(frozen=True)
class EmaCrossover(VectorStrategy):
    description: ClassVar[str] = (
        "Invested while the short exponential moving average of the close is above the long one."
    )
    shortWindow: int = 20
    longWindow: int = 50

    # the long average needs several times its length before its start is forgotten
    @property
    def warmupBars(self) -> int:
        return emaWarmup(self.longWindow)

    # the short window must be at least 1 and shorter than the long one
    def check(self) -> None:
        if not 1 <= self.shortWindow < self.longWindow:
            raise SettingsError(
                f"ema-crossover needs 1 <= shortWindow < longWindow, but shortWindow is "
                f"{self.shortWindow} and longWindow is {self.longWindow}."
            )

    # fully invested when the short average is above the long average
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = column(frame, "close")
        return finish(
            np.where(ema(close, self.shortWindow) > ema(close, self.longWindow), 1.0, 0.0)
        )


# invested while the close is above its long simple average
@dataclass(frozen=True)
class PriceAboveMovingAverage(VectorStrategy):
    description: ClassVar[str] = "Invested while the close is above its long simple moving average."
    window: int = 200

    # the average needs this many bars
    @property
    def warmupBars(self) -> int:
        return self.window

    # the window must be at least 2
    def check(self) -> None:
        if self.window < 2:
            raise SettingsError(f"price-above-ma needs window >= 2, but window is {self.window}.")

    # fully invested when the close is above the average
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = column(frame, "close")
        return finish(np.where(close > sma(close, self.window), 1.0, 0.0))


# the share of several averages that the close is above
@dataclass(frozen=True)
class TrendEnsemble(VectorStrategy):
    description: ClassVar[str] = (
        "Invests the share of several moving averages (different lengths) that the close is above."
    )
    windows: str = "50,100,150,200"

    # the longest average decides
    @property
    def warmupBars(self) -> int:
        return max(parseWhole(self.windows, "windows"))

    # every window must be a whole number of at least 2
    def check(self) -> None:
        if min(parseWhole(self.windows, "windows")) < 2:
            raise SettingsError(
                f"trend-ensemble needs every window >= 2, but windows is {self.windows}."
            )

    # the target is the share of averages below the close
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = column(frame, "close")
        sizes = parseWhole(self.windows, "windows")
        above = [np.where(close > sma(close, size), 1.0, 0.0) for size in sizes]
        return finish(np.mean(above, axis=0))


# invested while the MACD line is above its signal line
@dataclass(frozen=True)
class MACDTrend(VectorStrategy):
    description: ClassVar[str] = (
        "Invested while the Moving Average Convergence Divergence line is above its signal line."
    )
    fastWindow: int = 12
    slowWindow: int = 26
    signalWindow: int = 9

    # the slow average and the signal average both need time to settle
    @property
    def warmupBars(self) -> int:
        return emaWarmup(self.slowWindow) + self.signalWindow

    # the windows must be at least 1 and the fast one shorter than the slow one
    def check(self) -> None:
        if not 1 <= self.fastWindow < self.slowWindow or self.signalWindow < 1:
            raise SettingsError(
                f"macd needs 1 <= fastWindow < slowWindow and signalWindow >= 1, but they are "
                f"{self.fastWindow}, {self.slowWindow} and {self.signalWindow}."
            )

    # fully invested while the line is above its signal
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        line, signal = macd(
            column(frame, "close"), self.fastWindow, self.slowWindow, self.signalWindow
        )
        return finish(np.where(line > signal, 1.0, 0.0))


# invested while the return over the lookback is above a minimum
@dataclass(frozen=True)
class TimeSeriesMomentum(VectorStrategy):
    description: ClassVar[str] = (
        "Invested while the return over the lookback period (leaving out the latest days) "
        "is above a minimum."
    )
    lookback: int = 252
    skip: int = 0
    minimum: float = 0.0

    # the oldest close needed is lookback bars back
    @property
    def warmupBars(self) -> int:
        return self.lookback + 1

    # skip must be from 0 up to below the lookback
    def check(self) -> None:
        if not 0 <= self.skip < self.lookback:
            raise SettingsError(
                f"momentum needs 0 <= skip < lookback, but skip is {self.skip} and "
                f"lookback is {self.lookback}."
            )

    # fully invested when the return from lookback bars ago to skip bars ago is above the minimum
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = column(frame, "close")
        gain = earlier(close, self.skip) / earlier(close, self.lookback) - 1
        return finish(np.where(gain > self.minimum, 1.0, 0.0))


# invested while the trend is strong and pointing up
@dataclass(frozen=True)
class ADXTrend(VectorStrategy):
    description: ClassVar[str] = (
        "Invested while the Average Directional Index is above a threshold and the plus "
        "directional line is above the minus line."
    )
    window: int = 14
    threshold: float = 25.0

    # two rounds of Wilder smoothing
    @property
    def warmupBars(self) -> int:
        return wilderWarmup(self.window) + self.window

    # the window must be at least 2 and the threshold from 0 to 100
    def check(self) -> None:
        if self.window < 2 or not 0 <= self.threshold <= 100:
            raise SettingsError(
                f"adx-trend needs window >= 2 and a threshold from 0 to 100, but window is "
                f"{self.window} and threshold is {self.threshold}."
            )

    # fully invested in a strong up trend
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        strength, plus, minus = adx(
            column(frame, "high"), column(frame, "low"), column(frame, "close"), self.window
        )
        return finish(np.where((strength > self.threshold) & (plus > minus), 1.0, 0.0))


# invested while the close is above the Ichimoku cloud and the conversion line leads
@dataclass(frozen=True)
class IchimokuCloud(VectorStrategy):
    description: ClassVar[str] = (
        "Invested while the close is above today's Ichimoku cloud and the conversion line is "
        "above the base line."
    )
    conversionWindow: int = 9
    baseWindow: int = 26
    spanWindow: int = 52

    # the cloud shown today was worked out a base window ago
    @property
    def warmupBars(self) -> int:
        return self.spanWindow + self.baseWindow

    # the windows must grow from conversion to base to span
    def check(self) -> None:
        if not 1 <= self.conversionWindow < self.baseWindow < self.spanWindow:
            raise SettingsError(
                f"ichimoku needs 1 <= conversionWindow < baseWindow < spanWindow, but they are "
                f"{self.conversionWindow}, {self.baseWindow} and {self.spanWindow}."
            )

    # fully invested above the cloud with the conversion line leading
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = column(frame, "close")
        conversion, base, cloudA, cloudB = ichimoku(
            column(frame, "high"),
            column(frame, "low"),
            self.conversionWindow,
            self.baseWindow,
            self.spanWindow,
        )
        top = np.maximum(cloudA, cloudB)
        return finish(np.where((close > top) & (conversion > base), 1.0, 0.0))


# invested while the close is above the Supertrend line
@dataclass(frozen=True)
class Supertrend(VectorStrategy):
    description: ClassVar[str] = (
        "Invested while the close is above the Supertrend line, which sits a few average true "
        "ranges under the price and only moves up while the trend lasts."
    )
    window: int = 10
    multiplier: float = 3.0

    # the average true range is a Wilder average
    @property
    def warmupBars(self) -> int:
        return wilderWarmup(self.window)

    # the window must be at least 1 and the multiplier above 0
    def check(self) -> None:
        if self.window < 1 or not self.multiplier > 0:
            raise SettingsError(
                f"supertrend needs window >= 1 and multiplier > 0, but window is "
                f"{self.window} and multiplier is {self.multiplier}."
            )

    # fully invested in an up trend
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        rising = supertrend(
            column(frame, "high"),
            column(frame, "low"),
            column(frame, "close"),
            self.window,
            self.multiplier,
        )[1]
        return finish(np.where(rising, 1.0, 0.0))


# invested while the Parabolic Stop And Reverse dot is below the price
@dataclass(frozen=True)
class ParabolicSAR(VectorStrategy):
    description: ClassVar[str] = (
        "Invested while the Parabolic Stop And Reverse dot is below the price (an up trend), "
        "and in cash after it flips above."
    )
    accelerationStart: float = 0.02
    accelerationStep: float = 0.02
    accelerationMaximum: float = 0.2

    # the trend state needs a stretch of bars to forget its first guess, our choice
    @property
    def warmupBars(self) -> int:
        return 50

    # all three numbers must be above 0 and the start and step must not be above the maximum
    def check(self) -> None:
        values = (self.accelerationStart, self.accelerationStep, self.accelerationMaximum)
        if min(values) <= 0 or max(self.accelerationStart, self.accelerationStep) > values[2]:
            raise SettingsError(
                f"parabolic-sar needs all three accelerations above 0 and a maximum that is not "
                f"below the start or the step, but they are {values}."
            )

    # fully invested while the trend is up
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        rising = parabolicSar(
            column(frame, "high"),
            column(frame, "low"),
            column(frame, "close"),
            self.accelerationStart,
            self.accelerationStep,
            self.accelerationMaximum,
        )[0]
        return finish(np.where(rising, 1.0, 0.0))

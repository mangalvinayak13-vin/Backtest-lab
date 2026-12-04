from dataclasses import dataclass
from typing import ClassVar

import pandas as pd

from backtestlab.errors import SettingsError
from backtestlab.indicators import (
    Floats,
    bandWidth,
    bollinger,
    keltner,
    lowest,
    previousHighest,
    previousLowest,
)
from backtestlab.signals import latch, withinBars
from backtestlab.vectorstrategy import VectorStrategy, column, emaWarmup, wilderWarmup


# buy a new high of the last entry bars, sell a new low of the last exit bars
@dataclass(frozen=True)
class DonchianBreakout(VectorStrategy):
    description: ClassVar[str] = (
        "Buys when the close is above the highest high of the previous entry window and sells "
        "when it is below the lowest low of the previous exit window (the Turtle rules)."
    )
    entryWindow: int = 20
    exitWindow: int = 10

    # the longer window decides
    @property
    def warmupBars(self) -> int:
        return max(self.entryWindow, self.exitWindow) + 1

    # both windows must be at least 2
    def check(self) -> None:
        if min(self.entryWindow, self.exitWindow) < 2:
            raise SettingsError(
                f"donchian-breakout needs windows of 2 or more, but entryWindow is "
                f"{self.entryWindow} and exitWindow is {self.exitWindow}."
            )

    # hold from a breakout up to a breakdown
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = column(frame, "close")
        top = previousHighest(column(frame, "high"), self.entryWindow)
        bottom = previousLowest(column(frame, "low"), self.exitWindow)
        return latch(close > top, close < bottom, start)


# buy a close above the upper Keltner band, sell a close back under the middle line
@dataclass(frozen=True)
class KeltnerBreakout(VectorStrategy):
    description: ClassVar[str] = (
        "Buys when the close is above the exponential average plus a number of average true "
        "ranges and sells when it falls back under the average."
    )
    emaWindow: int = 20
    atrWindow: int = 10
    multiplier: float = 2.0

    # both averages need time to settle
    @property
    def warmupBars(self) -> int:
        return max(emaWarmup(self.emaWindow), wilderWarmup(self.atrWindow))

    # windows at least 1 and a multiplier above 0
    def check(self) -> None:
        if min(self.emaWindow, self.atrWindow) < 1 or not self.multiplier > 0:
            raise SettingsError(
                f"keltner-breakout needs windows of 1 or more and multiplier > 0, but they are "
                f"{self.emaWindow}, {self.atrWindow} and {self.multiplier}."
            )

    # hold from a close above the upper band to a close under the middle line
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = column(frame, "close")
        middle, upper = keltner(
            column(frame, "high"),
            column(frame, "low"),
            close,
            self.emaWindow,
            self.atrWindow,
            self.multiplier,
        )[1:]
        return latch(close > upper, close < middle, start)


# buy the break out of a quiet spell, when the Bollinger bands have been very narrow
@dataclass(frozen=True)
class BollingerSqueeze(VectorStrategy):
    description: ClassVar[str] = (
        "Buys when the close breaks above the upper Bollinger band soon after the bands were "
        "their narrowest in months, and sells when the close falls under the middle line."
    )
    window: int = 20
    deviations: float = 2.0
    squeezeWindow: int = 125
    within: int = 10

    # the band width needs its own long look back
    @property
    def warmupBars(self) -> int:
        return self.window + self.squeezeWindow

    # windows at least 2, a band width above 0 and within at least 1
    def check(self) -> None:
        if min(self.window, self.squeezeWindow) < 2 or self.within < 1 or not self.deviations > 0:
            raise SettingsError(
                f"bollinger-squeeze needs windows of 2 or more, within >= 1 and deviations > 0, "
                f"but they are {self.window}, {self.squeezeWindow}, {self.within} and "
                f"{self.deviations}."
            )

    # hold from a break above the bands after a squeeze to a close under the middle
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = column(frame, "close")
        middle, upper = bollinger(close, self.window, self.deviations)[1:]
        width = bandWidth(close, self.window, self.deviations)
        narrow = width <= lowest(width, self.squeezeWindow)
        entries = (close > upper) & withinBars(narrow, self.within)
        return latch(entries, close < middle, start)

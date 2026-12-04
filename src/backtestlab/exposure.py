from dataclasses import dataclass
from typing import ClassVar

import numpy as np
import pandas as pd

from backtestlab.errors import SettingsError
from backtestlab.indicators import Floats, atr, realisedVolatility, rollingMedian
from backtestlab.vectorstrategy import VectorStrategy, column, finish, wilderWarmup


# size the position so the strategy's risk stays near a target
@dataclass(frozen=True)
class VolatilityTarget(VectorStrategy):
    description: ClassVar[str] = (
        "Holds the share of the money that keeps yearly volatility near a target (never more "
        "than all of it), rounded to a step so it does not trade every day."
    )
    targetVolatility: float = 0.15
    window: int = 20
    step: float = 0.1

    # the volatility needs one window of returns
    @property
    def warmupBars(self) -> int:
        return self.window + 1

    # the target must be above 0, the window at least 2 and the step from 0 to 1
    def check(self) -> None:
        if not self.targetVolatility > 0 or self.window < 2 or not 0 < self.step <= 1:
            raise SettingsError(
                f"volatility-target needs targetVolatility > 0, window >= 2 and a step above 0 "
                f"up to 1, but they are {self.targetVolatility}, {self.window} and {self.step}."
            )

    # the target divided by the recent volatility, capped at 1
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        volatility = realisedVolatility(column(frame, "close"), self.window)
        with np.errstate(divide="ignore", invalid="ignore"):
            share = np.minimum(self.targetVolatility / volatility, 1.0)
        return finish(np.round(share / self.step) * self.step)


# invested only while recent volatility is below its own long run median
@dataclass(frozen=True)
class VolatilityFilter(VectorStrategy):
    description: ClassVar[str] = (
        "Invested while recent volatility is below its median over a long period, and in cash "
        "while the market is unusually jumpy."
    )
    window: int = 20
    medianWindow: int = 252

    # the median needs a full window of volatility readings
    @property
    def warmupBars(self) -> int:
        return self.window + self.medianWindow

    # both windows must be at least 2
    def check(self) -> None:
        if min(self.window, self.medianWindow) < 2:
            raise SettingsError(
                f"volatility-filter needs windows of 2 or more, but window is {self.window} "
                f"and medianWindow is {self.medianWindow}."
            )

    # fully invested while volatility is calm
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        volatility = realisedVolatility(column(frame, "close"), self.window)
        return finish(np.where(volatility < rollingMedian(volatility, self.medianWindow), 1.0, 0.0))


# size the position so that one average true range of movement costs a set share of the money
@dataclass(frozen=True)
class ATRSizing(VectorStrategy):
    description: ClassVar[str] = (
        "Holds the share of the money at which one average true range of movement changes the "
        "value by a set risk, never more than all of it."
    )
    risk: float = 0.01
    window: int = 20

    # the average true range is a Wilder average
    @property
    def warmupBars(self) -> int:
        return wilderWarmup(self.window)

    # the risk must be above 0 and below 1, the window at least 1
    def check(self) -> None:
        if not 0 < self.risk < 1 or self.window < 1:
            raise SettingsError(
                f"atr-sizing needs 0 < risk < 1 and window >= 1, but risk is {self.risk} "
                f"and window is {self.window}."
            )

    # the risk divided by the average true range as a share of the price, capped at 1
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = column(frame, "close")
        movement = atr(column(frame, "high"), column(frame, "low"), close, self.window) / close
        with np.errstate(divide="ignore", invalid="ignore"):
            return finish(np.minimum(self.risk / movement, 1.0))

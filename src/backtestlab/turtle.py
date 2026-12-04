from dataclasses import dataclass
from typing import ClassVar

import numpy as np
import pandas as pd

from backtestlab.errors import SettingsError
from backtestlab.indicators import Floats, atr, previousHighest, previousLowest
from backtestlab.vectorstrategy import VectorStrategy, column, finish, wilderWarmup


# the Turtle position: how many units are held and the prices that matter for them
@dataclass
class TurtleState:
    units: int = 0
    unitRange: float = np.nan
    lastAdd: float = np.nan
    stop: float = np.nan


# the share of the money one unit is worth when it risks the set share on one average true range
def unitSize(risk: float, close: float, unitRange: float) -> float:
    return risk * close / unitRange


# the Turtle trading system for a single long only asset
@dataclass(frozen=True)
class Turtle(VectorStrategy):
    description: ClassVar[str] = (
        "The Turtle system: buys a breakout of the highest high, adds a unit every half average "
        "true range up to a maximum, sells on a breakdown or on a stop two average true ranges "
        "under the last unit. A unit risks a set share of the money on one average true range. "
        "With no leverage the total is capped at all of the money."
    )
    entryWindow: int = 20
    exitWindow: int = 10
    atrWindow: int = 20
    riskPerUnit: float = 0.01
    maxUnits: int = 4
    stopMultiple: float = 2.0

    # the average true range is a Wilder average
    @property
    def warmupBars(self) -> int:
        return max(wilderWarmup(self.atrWindow), self.entryWindow + 1, self.exitWindow + 1)

    # every number must make sense
    def check(self) -> None:
        if (
            min(self.entryWindow, self.exitWindow, self.atrWindow, self.maxUnits) < 1
            or not 0 < self.riskPerUnit < 1
            or not self.stopMultiple > 0
        ):
            raise SettingsError(
                f"turtle needs windows and maxUnits of 1 or more, 0 < riskPerUnit < 1 and "
                f"stopMultiple > 0, but they are {self.entryWindow}, {self.exitWindow}, "
                f"{self.atrWindow}, {self.maxUnits}, {self.riskPerUnit} and {self.stopMultiple}."
            )

    # one bar: enter on a breakout, add on strength, leave on a breakdown or the stop
    def step(
        self, state: TurtleState, close: float, top: float, bottom: float, unitRange: float
    ) -> None:
        if state.units == 0:
            if close > top and unitRange > 0:
                state.units, state.unitRange, state.lastAdd = 1, unitRange, close
                state.stop = close - self.stopMultiple * unitRange
            return
        if close < bottom or close < state.stop:
            state.units = 0
        elif state.units < self.maxUnits and close >= state.lastAdd + 0.5 * state.unitRange:
            state.units += 1
            state.lastAdd = close
            state.stop = close - self.stopMultiple * state.unitRange

    # the share of the money held after each bar
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = column(frame, "close")
        high, low = column(frame, "high"), column(frame, "low")
        tops = previousHighest(high, self.entryWindow)
        bottoms = previousLowest(low, self.exitWindow)
        ranges = atr(high, low, close, self.atrWindow)
        state = TurtleState()
        path = np.zeros(len(close))
        for t in range(start, len(close)):
            if not np.isnan(tops[t]) and not np.isnan(ranges[t]):
                self.step(state, close[t], tops[t], bottoms[t], ranges[t])
            if state.units:
                share = state.units * unitSize(self.riskPerUnit, close[t], state.unitRange)
                path[t] = min(share, 1.0)
        return finish(path, start)

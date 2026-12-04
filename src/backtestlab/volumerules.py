from dataclasses import dataclass
from typing import ClassVar

import numpy as np
import pandas as pd

from backtestlab.errors import SettingsError
from backtestlab.indicators import (
    Floats,
    chaikinMoneyFlow,
    earlier,
    highest,
    moneyFlowIndex,
    onBalanceVolume,
    sma,
)
from backtestlab.reversion import checkLevels
from backtestlab.signals import latch
from backtestlab.vectorstrategy import VectorStrategy, column, finish, volumeOf


# invested while on-balance volume is above its own average
@dataclass(frozen=True)
class OBVTrend(VectorStrategy):
    description: ClassVar[str] = (
        "Invested while on-balance volume (a running total of volume on up days minus volume "
        "on down days) is above its own moving average. Needs volume."
    )
    needsVolume: ClassVar[bool] = True
    window: int = 20

    # the average needs one window
    @property
    def warmupBars(self) -> int:
        return self.window + 1

    # the window must be at least 2
    def check(self) -> None:
        if self.window < 2:
            raise SettingsError(f"obv-trend needs window >= 2, but window is {self.window}.")

    # fully invested while volume is flowing in
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        total = onBalanceVolume(column(frame, "close"), volumeOf(frame, "obv-trend"))
        return finish(np.where(total > sma(total, self.window), 1.0, 0.0))


# invested while Chaikin Money Flow is above zero
@dataclass(frozen=True)
class CMFTrend(VectorStrategy):
    description: ClassVar[str] = (
        "Invested while Chaikin Money Flow (the share of volume that closed near the high of "
        "the day) is above zero. Needs volume."
    )
    needsVolume: ClassVar[bool] = True
    window: int = 20

    # the flow needs one window
    @property
    def warmupBars(self) -> int:
        return self.window

    # the window must be at least 2
    def check(self) -> None:
        if self.window < 2:
            raise SettingsError(f"cmf-trend needs window >= 2, but window is {self.window}.")

    # fully invested while buyers have the volume
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        flow = chaikinMoneyFlow(
            column(frame, "high"),
            column(frame, "low"),
            column(frame, "close"),
            volumeOf(frame, "cmf-trend"),
            self.window,
        )
        return finish(np.where(flow > 0, 1.0, 0.0))


# buy when the Money Flow Index is low, sell when it is high
@dataclass(frozen=True)
class MFIReversion(VectorStrategy):
    description: ClassVar[str] = (
        "Buys when the Money Flow Index (a relative strength index weighted by volume) falls "
        "below a low level and sells when it rises above a high level. Needs volume."
    )
    needsVolume: ClassVar[bool] = True
    window: int = 14
    buyBelow: float = 20.0
    sellAbove: float = 80.0

    # the index needs one window and the first bar's change
    @property
    def warmupBars(self) -> int:
        return self.window + 1

    # the window must be at least 2 and the levels in order
    def check(self) -> None:
        if self.window < 2:
            raise SettingsError(f"mfi-reversion needs window >= 2, but window is {self.window}.")
        checkLevels("mfi-reversion", self.buyBelow, self.sellAbove)

    # hold from a low reading until a high reading
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        reading = moneyFlowIndex(
            column(frame, "high"),
            column(frame, "low"),
            column(frame, "close"),
            volumeOf(frame, "mfi-reversion"),
            self.window,
        )
        return latch(reading < self.buyBelow, reading > self.sellAbove, start)


# buy a new high of the last bars on heavy volume, sell under the average
@dataclass(frozen=True)
class VolumeBreakout(VectorStrategy):
    description: ClassVar[str] = (
        "Buys when the close is above the highest close of the previous window on volume well "
        "above its average, and sells when the close falls under its moving average. Needs volume."
    )
    needsVolume: ClassVar[bool] = True
    window: int = 50
    volumeMultiple: float = 1.5

    # the previous window plus today
    @property
    def warmupBars(self) -> int:
        return self.window + 1

    # the window must be at least 2 and the multiple above 0
    def check(self) -> None:
        if self.window < 2 or not self.volumeMultiple > 0:
            raise SettingsError(
                f"volume-breakout needs window >= 2 and volumeMultiple > 0, but window is "
                f"{self.window} and volumeMultiple is {self.volumeMultiple}."
            )

    # hold from a heavy volume breakout to a close under the average
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = column(frame, "close")
        volume = volumeOf(frame, "volume-breakout")
        busy = volume >= self.volumeMultiple * earlier(sma(volume, self.window), 1)
        entries = (close > earlier(highest(close, self.window), 1)) & busy
        return latch(entries, close < sma(close, self.window), start)

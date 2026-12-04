from abc import abstractmethod
from typing import ClassVar

import numpy as np
import pandas as pd

from backtestlab.errors import DataError, SettingsError
from backtestlab.indicators import Floats
from backtestlab.strategy import Strategy

EMAREACH = 5
WILDERREACH = 10


# bars an exponential average needs so that its starting guess has almost no weight left
def emaWarmup(window: int) -> int:
    return window * (1 + EMAREACH)


# bars a Wilder average needs so that its starting guess has almost no weight left
def wilderWarmup(window: int) -> int:
    return window * (1 + WILDERREACH)


# a strategy that works out its target for every bar at once, using only that bar and earlier ones
class VectorStrategy(Strategy):
    needsVolume: ClassVar[bool] = False

    # the target after each bar of the frame, flat before bar number start, always from 0 to 1
    @abstractmethod
    def targets(self, frame: pd.DataFrame, start: int) -> Floats: ...

    # the engine asks bar by bar, so this gives the last target of the history it is shown
    def decide(self, history: pd.DataFrame) -> float:
        return float(self.targets(history, max(self.warmupBars - 1, 0))[-1])


# one price column as plain floats
def column(frame: pd.DataFrame, name: str) -> Floats:
    return np.asarray(frame[name].values, dtype=np.float64)


# the volume column, or a clear error when the data has none
def volumeOf(frame: pd.DataFrame, strategyName: str) -> Floats:
    if "volume" not in frame.columns:
        raise DataError(f"{strategyName} needs volume, but the prices have no volume column.")
    volume = column(frame, "volume")
    if not np.nansum(volume) > 0:
        raise DataError(f"{strategyName} needs volume, but every volume in the prices is 0.")
    return volume


# make a raw path usable: no missing numbers, nothing before start
def finish(raw: Floats, start: int = 0) -> Floats:
    path = np.where(np.isnan(raw), 0.0, raw)
    path[:start] = 0.0
    return np.asarray(path, dtype=np.float64)


# whole numbers written with commas, such as 50,100,200
def parseWhole(text: str, name: str) -> list[int]:
    try:
        numbers = [int(part) for part in text.split(",")]
    except ValueError:
        raise SettingsError(
            f"{name} should be whole numbers with commas, but it is '{text}'."
        ) from None
    if any(number < 1 for number in numbers):
        raise SettingsError(f"{name} needs whole numbers of 1 or more, but it is '{text}'.")
    return numbers

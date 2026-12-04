import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import ClassVar

import numpy as np
import pandas as pd

from backtestlab.errors import SettingsError
from backtestlab.indicators import Floats, sma
from backtestlab.vectorstrategy import VectorStrategy, column, finish

SIGNALS: dict[str, tuple[Floats, Floats]] = {}


# always fully invested, the same as the buy and hold of the package, but with a vector path
@dataclass(frozen=True)
class HoldEverything(VectorStrategy):
    description: ClassVar[str] = "Buys on the first day and holds until the end."

    # fully invested on every bar
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        return finish(np.ones(len(frame)))


# the package's crossover rule, written the vector way so it can sit inside the overlays
@dataclass(frozen=True)
class SimpleCrossover(VectorStrategy):
    description: ClassVar[str] = (
        "Invested while the short moving average of the close is above the long one."
    )
    shortWindow: int = 50
    longWindow: int = 200

    # the long average needs this many bars
    @property
    def warmupBars(self) -> int:
        return self.longWindow

    # the short window must be at least 1 and shorter than the long one
    def check(self) -> None:
        if not 1 <= self.shortWindow < self.longWindow:
            raise SettingsError(
                f"ma-crossover needs 1 <= shortWindow < longWindow, but shortWindow is "
                f"{self.shortWindow} and longWindow is {self.longWindow}."
            )

    # fully invested while the short average is above the long one
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = column(frame, "close")
        return finish(
            np.where(sma(close, self.shortWindow) > sma(close, self.longWindow), 1.0, 0.0)
        )


# random in or out, block by block, to show what luck alone would have done
@dataclass(frozen=True)
class RandomEntry(VectorStrategy):
    description: ClassVar[str] = (
        "Invested or not at random, one block of calendar days at a time, with a set share of "
        "blocks invested. It never reads prices. It shows what chance alone gives."
    )
    share: float = 0.5
    block: int = 28
    seed: int = 42

    # no history needed
    @property
    def warmupBars(self) -> int:
        return 1

    # the share must be from 0 to 1 and the block at least 1 day
    def check(self) -> None:
        if not 0 <= self.share <= 1 or self.block < 1:
            raise SettingsError(
                f"random-entry needs a share from 0 to 1 and block >= 1, but share is "
                f"{self.share} and block is {self.block}."
            )

    # each block of calendar days gets its own draw, so the data's start does not matter
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        blocks = np.array([stamp.toordinal() // self.block for stamp in frame.index])
        draws = {
            int(number): np.random.Generator(np.random.PCG64([self.seed, int(number)])).random()
            for number in np.unique(blocks)
        }
        return finish(
            np.array([1.0 if draws[int(number)] < self.share else 0.0 for number in blocks])
        )


# read the dates and targets of a signals file once and remember them
def readSignals(path: str) -> tuple[Floats, Floats]:
    if path in SIGNALS:
        return SIGNALS[path]
    location = Path(path)
    if not location.exists():
        raise SettingsError(f"signals-file: the file {path} was not found.")
    days: list[float] = []
    values: list[float] = []
    with location.open(encoding="utf-8-sig", newline="") as file:
        for number, row in enumerate(csv.DictReader(file), start=2):
            try:
                days.append(float(date.fromisoformat(row["date"].strip()).toordinal()))
                values.append(float(row["target"]))
            except (KeyError, ValueError, AttributeError):
                raise SettingsError(
                    f"signals-file: line {number} of {path} needs a date like 2024-01-31 and "
                    f"a number in the columns date and target."
                ) from None
    if not days or min(values) < 0 or max(values) > 1:
        raise SettingsError(f"signals-file: {path} needs rows with targets from 0 to 1.")
    order = np.argsort(days)
    SIGNALS[path] = (np.array(days)[order], np.array(values)[order])
    return SIGNALS[path]


# follow targets written by another program
@dataclass(frozen=True)
class SignalsFile(VectorStrategy):
    description: ClassVar[str] = (
        "Follows the targets in a CSV file with the columns date and target (0 to 1), made by "
        "any other program. A target dated on a day is decided at that day's close and traded "
        "at the next open. Days after the last row keep the last target."
    )
    path: str = "signals.csv"

    # the file brings its own history
    @property
    def warmupBars(self) -> int:
        return 1

    # the file must exist and be readable
    def check(self) -> None:
        readSignals(self.path)

    # the latest target on or before each bar's date, 0 before the first row
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        days, values = readSignals(self.path)
        ordinals = np.array([stamp.toordinal() for stamp in frame.index], dtype=np.float64)
        places = np.searchsorted(days, ordinals, side="right") - 1
        return finish(np.where(places >= 0, values[np.maximum(places, 0)], 0.0))

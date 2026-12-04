from abc import abstractmethod
from dataclasses import dataclass
from typing import ClassVar

import numpy as np
import pandas as pd

from backtestlab.errors import SettingsError
from backtestlab.indicators import Floats
from backtestlab.vectorstrategy import VectorStrategy, finish


# several strategies joined into one, in Python only because they hold other strategies
@dataclass(frozen=True)
class Combination(VectorStrategy):
    strategies: tuple[VectorStrategy, ...]

    # how the targets of the members become one target
    @abstractmethod
    def join(self, paths: list[Floats]) -> Floats: ...

    # the member that needs the longest history decides
    @property
    def warmupBars(self) -> int:
        return max(member.warmupBars for member in self.strategies)

    # there must be at least two members and each one must be fine on its own
    def check(self) -> None:
        if len(self.strategies) < 2:
            raise SettingsError("A combination needs at least two strategies.")
        for member in self.strategies:
            member.check()

    # join the paths of all members
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        return finish(
            self.join([member.targets(frame, start) for member in self.strategies]), start
        )


# invested only when every member is, at the smallest target
@dataclass(frozen=True)
class AllOf(Combination):
    description: ClassVar[str] = "Invests the smallest target of its members, so all must agree."

    # the smallest target on each bar
    def join(self, paths: list[Floats]) -> Floats:
        return np.min(paths, axis=0)


# invested when any member is, at the largest target
@dataclass(frozen=True)
class AnyOf(Combination):
    description: ClassVar[str] = "Invests the largest target of its members, so one is enough."

    # the largest target on each bar
    def join(self, paths: list[Floats]) -> Floats:
        return np.max(paths, axis=0)


# the mean of the members' targets
@dataclass(frozen=True)
class Average(Combination):
    description: ClassVar[str] = "Invests the average target of its members."

    # the mean target on each bar
    def join(self, paths: list[Floats]) -> Floats:
        return np.mean(paths, axis=0)


# the product of the members' targets, for sizing one rule with another
@dataclass(frozen=True)
class Scaled(Combination):
    description: ClassVar[str] = (
        "Multiplies the targets of its members, for example a trend rule times a sizing rule."
    )

    # the product on each bar
    def join(self, paths: list[Floats]) -> Floats:
        return np.prod(paths, axis=0)

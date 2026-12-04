from dataclasses import dataclass
from typing import ClassVar

import numpy as np
import pandas as pd

from backtestlab.errors import SettingsError
from backtestlab.indicators import Floats
from backtestlab.vectorstrategy import VectorStrategy, finish, parseWhole


# invested only in the listed calendar months
@dataclass(frozen=True)
class SeasonalMonths(VectorStrategy):
    description: ClassVar[str] = (
        "Invested only in the listed calendar months (the default is November to April, the "
        "'sell in May' pattern). The month is read on the close, so the switch happens one "
        "trading day late."
    )
    months: str = "11,12,1,2,3,4"

    # a calendar rule needs no history
    @property
    def warmupBars(self) -> int:
        return 1

    # every month must be a number from 1 to 12
    def check(self) -> None:
        if max(parseWhole(self.months, "months")) > 12:
            raise SettingsError(
                f"seasonal-months needs months from 1 to 12, but it is {self.months}."
            )

    # fully invested when the bar's month is on the list
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        chosen = parseWhole(self.months, "months")
        months = np.asarray(pd.DatetimeIndex(frame.index).month)
        return finish(np.where(np.isin(months, chosen), 1.0, 0.0))


# invested only on the listed weekdays, to test day of the week effects
@dataclass(frozen=True)
class WeekdayEffect(VectorStrategy):
    description: ClassVar[str] = (
        "Invested only after the close of the listed weekdays (1 is Monday, 5 is Friday). "
        "Buying after Friday's close and selling after Monday's is the old weekend effect."
    )
    weekdays: str = "5"

    # a calendar rule needs no history
    @property
    def warmupBars(self) -> int:
        return 1

    # every weekday must be a number from 1 to 5
    def check(self) -> None:
        if max(parseWhole(self.weekdays, "weekdays")) > 5:
            raise SettingsError(
                f"weekday-effect needs weekdays from 1 to 5, but it is {self.weekdays}."
            )

    # fully invested after the close of a listed weekday
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        chosen = parseWhole(self.weekdays, "weekdays")
        days = np.array([stamp.weekday() + 1 for stamp in frame.index])
        return finish(np.where(np.isin(days, chosen), 1.0, 0.0))

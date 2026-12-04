from dataclasses import dataclass, replace
from typing import ClassVar

import numpy as np
import pandas as pd

from backtestlab.errors import DataError, SettingsError
from backtestlab.indicators import Floats, sma
from backtestlab.prices import PriceData
from backtestlab.stops import Overlay
from backtestlab.vectorstrategy import VectorStrategy, column, finish

INDEXCOLUMN = "indexclose"


# the prices with the close of a market index added as one more column, lined up by date
def withIndex(prices: PriceData, index: PriceData) -> PriceData:
    closes = index.frame["close"].reindex(prices.frame.index).ffill()
    notes = prices.notes
    if closes.isna().any():
        firstDay = index.frame.index[0].date().isoformat()
        notes = (
            *notes,
            f"The index starts on {firstDay}, so rules that use it are in cash until it has "
            "history. Results before that are not comparable with holding.",
        )
    return replace(prices, frame=prices.frame.assign(**{INDEXCOLUMN: closes}), notes=notes)


# the index close column, or a clear error telling how to add it
def indexOf(frame: pd.DataFrame, strategyName: str) -> Floats:
    if INDEXCOLUMN not in frame.columns:
        raise DataError(
            f"{strategyName} needs the index close, but the prices have no {INDEXCOLUMN} "
            "column. Build the prices with withIndex(prices, indexPrices)."
        )
    return column(frame, INDEXCOLUMN)


# follow another strategy only while the market index is above its own long average
@dataclass(frozen=True)
class IndexRegime(Overlay):
    description: ClassVar[str] = (
        "Follows the inner strategy only while a market index (such as the NIFTY 50) is above "
        "its long moving average, and stays in cash while the market is in a down trend. Needs "
        "the index added with withIndex."
    )
    innerName: str = "buy-and-hold"
    indexWindow: int = 200

    # the index average and the inner strategy both need history
    @property
    def warmupBars(self) -> int:
        return max(self.inner().warmupBars, self.indexWindow)

    # the window must be at least 2
    def check(self) -> None:
        super().check()
        if self.indexWindow < 2:
            raise SettingsError(
                f"index-regime needs indexWindow >= 2, but indexWindow is {self.indexWindow}."
            )

    # the inner path where the index is above its average
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        index = indexOf(frame, "index-regime")
        wanted = self.inner().targets(frame, start)
        return finish(np.where(index > sma(index, self.indexWindow), wanted, 0.0), start)


# invested while the asset is doing better than the index
@dataclass(frozen=True)
class RelativeStrengthTrend(VectorStrategy):
    description: ClassVar[str] = (
        "Invested while the asset's price divided by the market index is above its own moving "
        "average, which means the asset is beating the market. Needs the index added with "
        "withIndex."
    )
    window: int = 100

    # the average of the ratio needs one window
    @property
    def warmupBars(self) -> int:
        return self.window

    # the window must be at least 2
    def check(self) -> None:
        if self.window < 2:
            raise SettingsError(
                f"relative-strength needs window >= 2, but window is {self.window}."
            )

    # fully invested while the ratio is above its average
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        ratio = column(frame, "close") / indexOf(frame, "relative-strength")
        return finish(np.where(ratio > sma(ratio, self.window), 1.0, 0.0))

from dataclasses import dataclass
from typing import ClassVar

import numpy as np
import pandas as pd

from backtestlab.api import Floats, VectorStrategy


# invested while the close is above its own moving average, written so it can also be walked forward
@dataclass(frozen=True)
class AverageRider(VectorStrategy):
    description: ClassVar[str] = "Invested while the close is above its moving average."
    window: int = 100

    # the average needs this many closes before the first decision
    @property
    def warmupBars(self) -> int:
        return self.window

    # the target after each bar: 1 when the close is above the average of the last window closes
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        closes = frame["close"]
        above = closes > closes.rolling(self.window).mean()
        return np.asarray(above.values, dtype=np.float64)

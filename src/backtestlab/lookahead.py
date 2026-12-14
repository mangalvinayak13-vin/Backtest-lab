import numpy as np
import pandas as pd

from backtestlab.errors import StrategyError
from backtestlab.vectorstrategy import VectorStrategy

CUTS = (0.5, 0.75, 0.9)


# the targets for the whole frame, which must be one number from 0 to 1 per bar
def wholeTargets(strategy: VectorStrategy, frame: pd.DataFrame, start: int) -> np.ndarray:
    path = np.asarray(strategy.targets(frame, start), dtype=np.float64)
    if path.shape != (len(frame),):
        raise StrategyError(f"targets gave {path.shape} numbers, but there are {len(frame)} bars.")
    if not np.all(np.isfinite(path)) or path.min() < 0 or path.max() > 1:
        raise StrategyError("targets must be real numbers from 0 to 1, with no missing values.")
    return path


# the strategy must give the same targets for early bars when the later bars are cut away
def checkNoLookahead(strategy: VectorStrategy, frame: pd.DataFrame) -> None:
    start = max(strategy.warmupBars - 1, 0)
    full = wholeTargets(strategy, frame, start)
    for fraction in CUTS:
        cut = int(len(frame) * fraction)
        if cut <= start + 1:
            continue
        part = np.asarray(strategy.targets(frame.iloc[:cut], start), dtype=np.float64)
        same = np.isclose(np.where(np.isnan(part), -1.0, part)[:cut], full[:cut])
        if not np.all(same):
            day = frame.index[int(np.argmin(same))].date().isoformat()
            raise StrategyError(
                f"the target for {day} changes when later prices are removed, so the rule "
                "looks at the future."
            )

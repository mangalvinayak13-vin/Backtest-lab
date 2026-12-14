from dataclasses import dataclass
from typing import ClassVar

import numpy as np
import pandas as pd
import pytest
from vectorhelpers import randomBars

from backtestlab.errors import StrategyError
from backtestlab.indicators import Floats
from backtestlab.lookahead import checkNoLookahead
from backtestlab.vectorstrategy import VectorStrategy


# invested while the close is above the close of the day before, which only needs the past
@dataclass(frozen=True)
class Honest(VectorStrategy):
    description: ClassVar[str] = "uses the past"
    kind: str = "honest"

    # the targets for every bar, depending on the kind
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = np.asarray(frame["close"].values, dtype=np.float64)
        if self.kind == "future":
            ahead = np.append(close[1:], close[-1])
            return np.where(ahead > close, 1.0, 0.0)
        if self.kind == "short":
            return np.zeros(len(close) - 1)
        if self.kind == "range":
            return np.full(len(close), 2.0)
        if self.kind == "missing":
            return np.full(len(close), np.nan)
        if self.kind == "late":
            lastBar = np.arange(len(close)) == len(close) - 1
            return np.where(lastBar & (len(close) < 300), np.nan, 1.0)
        return np.where(close > np.append(close[0], close[:-1]), 1.0, 0.0)


# a rule that looks only at the past passes
def testHonestRulePasses() -> None:
    checkNoLookahead(Honest(), randomBars(1, 300).frame)


# a rule that peeks at tomorrow is caught and the first changed day is named
def testFutureRuleIsCaught() -> None:
    with pytest.raises(StrategyError, match=r"target for \d{4}-\d\d-\d\d changes"):
        checkNoLookahead(Honest("future"), randomBars(1, 300).frame)


# a wrong shape, a number outside 0 to 1 and a missing number are all caught
@pytest.mark.parametrize(
    ("kind", "words"),
    [("short", "numbers, but there are"), ("range", "from 0 to 1"), ("missing", "from 0 to 1")],
)
def testBadTargets(kind: str, words: str) -> None:
    with pytest.raises(StrategyError, match=words):
        checkNoLookahead(Honest(kind), randomBars(1, 300).frame)


# a target that turns missing only on cut frames counts as a change
def testMissingOnCutFrames() -> None:
    with pytest.raises(StrategyError, match="changes"):
        checkNoLookahead(Honest("late"), randomBars(1, 300).frame)


# a frame too short to cut at any point is only checked as a whole
def testShortFrameHasNothingToCut() -> None:
    checkNoLookahead(Honest(), randomBars(1, 3).frame)

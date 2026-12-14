from collections.abc import Callable

import pytest
from fakegemini import GOODCODE, GOODREPLY
from vectorhelpers import randomBars

from backtestlab.aistrategy import ATTEMPTS, Turns, makeStrategy, splitReply
from backtestlab.errors import StrategyError

PRICES = randomBars(3, 400)
FENCE = "```"
PEEKING = GOODCODE.replace(
    "return finish(np.where(close > sma(close, self.window), 1.0, 0.0), start)",
    "return finish(np.where(np.append(close[1:], close[-1]) > close, 1.0, 0.0), start)",
)
PLAINCODE = """from dataclasses import dataclass
import pandas as pd
from backtestlab.api import Strategy


@dataclass(frozen=True)
class Plain(Strategy):
    window: int = 5

    def decide(self, history: pd.DataFrame) -> float:
        return 1.0
"""


# a model that gives the prepared replies in order and remembers what it was shown
def fakeModel(replies: list[str]) -> tuple[list[Turns], Callable[[Turns], str]]:
    shown: list[Turns] = []

    def send(turns: Turns) -> str:
        shown.append(list(turns))
        return replies.pop(0)

    return shown, send


# wrap code in the reply form: a sentence and one code block
def reply(code: str) -> str:
    return f"A rule.\n\n{FENCE}python\n{code}{FENCE}"


# a good first reply is accepted at once, with its explanation and class
def testGoodReplyIsAccepted() -> None:
    notes: list[str] = []
    send = fakeModel([GOODREPLY])[1]
    made, turns = makeStrategy(send, [("user", "idea")], PRICES, notes.append)
    assert made.name == "TrendRider"
    assert "50 day average" in made.explanation
    assert made.strategyClass().window == 50
    assert notes == []
    assert [role for role, text in turns] == ["user", "model"]


# the reply is split into the sentence and the code, and a reply with no code is an error
def testSplitReply() -> None:
    explanation, code = splitReply(GOODREPLY)
    assert explanation.startswith("It holds the asset")
    assert code.startswith("from dataclasses")
    with pytest.raises(StrategyError, match="no python code block"):
        splitReply("I would buy low and sell high.")


# every kind of bad reply is sent back with the reason, and the next reply is used
@pytest.mark.parametrize(
    ("bad", "reason"),
    [
        ("no code here", "no python code block"),
        (reply("import os\n"), "importing os is not allowed"),
        (reply(PEEKING), "looks at the future"),
        (reply("x = 1\n"), "has no strategy class"),
        (reply(PLAINCODE), "must extend VectorStrategy"),
        (reply("raise ValueError('boom')\n"), "failed while loading"),
    ],
)
def testBadReplyIsRepaired(bad: str, reason: str) -> None:
    notes: list[str] = []
    shown, send = fakeModel([bad, GOODREPLY])
    made, turns = makeStrategy(send, [("user", "idea")], PRICES, notes.append)
    assert made.name == "TrendRider"
    assert len(notes) == 1
    assert reason in notes[0]
    assert reason in turns[2][1]
    assert turns[2][0] == "user"
    assert len(shown) == 2


# after three bad replies it gives up and says what the last problem was
def testGivesUpAfterThreeTries() -> None:
    notes: list[str] = []
    send = fakeModel([reply("import os\n")] * ATTEMPTS)[1]
    with pytest.raises(StrategyError, match=r"could not write working code.*os is not allowed"):
        makeStrategy(send, [("user", "idea")], PRICES, notes.append)
    assert len(notes) == ATTEMPTS

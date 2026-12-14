import re
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from backtestlab.aiprompt import repairMessage
from backtestlab.codecheck import checkCode
from backtestlab.errors import StrategyError
from backtestlab.lookahead import checkNoLookahead
from backtestlab.prices import PriceData
from backtestlab.userstrategy import loadStrategyClass
from backtestlab.vectorstrategy import VectorStrategy

ATTEMPTS = 3
CODEBLOCK = re.compile(r"```(?:python)?\s*\n(.*?)```", re.DOTALL)
Turns = list[tuple[str, str]]


# a strategy the model wrote that passed every check
@dataclass(frozen=True)
class MadeStrategy:
    name: str
    strategyClass: Any
    code: str
    explanation: str


# the plain explanation before the code block, and the code in it
def splitReply(reply: str) -> tuple[str, str]:
    blocks = CODEBLOCK.findall(reply)
    if not blocks:
        raise StrategyError("the reply had no python code block.")
    return reply.split("```")[0].strip(), blocks[0]


# check the code, load it, and test it on the prices, giving the class when all of that works
def buildFromCode(code: str, prices: PriceData) -> tuple[str, Any]:
    problems = checkCode(code)
    if problems:
        raise StrategyError("; ".join(problems[:5]))
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "made.py"
        with path.open("w", encoding="utf-8") as file:
            file.write(code)
        try:
            name, strategyClass = loadStrategyClass(path)
        except StrategyError as error:
            raise StrategyError(str(error).replace(str(path), "the code")) from None
    if not issubclass(strategyClass, VectorStrategy):
        raise StrategyError(f"{name} must extend VectorStrategy.")
    strategy = strategyClass()
    strategy.check()
    checkNoLookahead(strategy, prices.frame)
    return name, strategyClass


# ask the model until the code passes every check, telling it what was wrong each time
def makeStrategy(
    send: Callable[[Turns], str],
    turns: Turns,
    prices: PriceData,
    notify: Callable[[str], None],
) -> tuple[MadeStrategy, Turns]:
    problem = ""
    for attempt in range(ATTEMPTS):
        reply = send(turns)
        turns = [*turns, ("model", reply)]
        try:
            explanation, code = splitReply(reply)
            name, strategyClass = buildFromCode(code, prices)
            return MadeStrategy(name, strategyClass, code, explanation), turns
        except Exception as error:
            problem = str(error)
            notify(f"Try {attempt + 1} of {ATTEMPTS} was not usable: {problem}")
            turns = [*turns, ("user", repairMessage(problem))]
    raise StrategyError(f"the model could not write working code. The last problem: {problem}")

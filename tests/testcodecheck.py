import pytest

from backtestlab.codecheck import checkCode

LOW = "\N{LOW LINE}"
GOOD = """
from dataclasses import dataclass
import numpy as np
import pandas as pd
from backtestlab.api import Floats, VectorStrategy
from backtestlab.indicators import sma


@dataclass(frozen=True)
class Rider(VectorStrategy):
    window: int = 5

    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = frame["close"].values
        return np.where(close > sma(close, self.window), 1.0, 0.0)
"""


# a plain strategy file passes
def testGoodCodePasses() -> None:
    assert checkCode(GOOD) == []


# every kind of unsafe or unplain code gives a reason
@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("import os\n", "importing os is not allowed"),
        ("from subprocess import run\n", "importing subprocess is not allowed"),
        ("from numpy import *\n", "star imports are not allowed"),
        ("from . import x\n", "relative and star imports"),
        ("x = open('a')\n", "open is not allowed"),
        ("x = eval('1')\n", "eval is not allowed"),
        ("x = getattr(a, 'b')\n", "getattr is not allowed"),
        ("import numpy as np\nnp.load('a')\n", "load is not allowed"),
        (f"x = (1).real.{LOW}{LOW}class{LOW}{LOW}\n", "must use letters and digits only"),
        (f"my{LOW}value = 1\n", f"my{LOW}value must use letters and digits only"),
        (f"f(min{LOW}periods=3)\n", f"min{LOW}periods must use letters and digits only"),
        (f"def f(a{LOW}b):\n    return a{LOW}b\n", f"a{LOW}b must use letters and digits only"),
        ("with a:\n    pass\n", "this kind of statement is not allowed"),
        ("def f():\n    global x\n", "this kind of statement is not allowed"),
        ("def broken(:\n", "syntax error on line 1"),
    ],
)
def testRefusedCode(text: str, reason: str) -> None:
    assert any(reason in problem for problem in checkCode(text))


# the same problem is only listed once
def testProblemsAreNotRepeated() -> None:
    problems = checkCode("open('a')\nopen('b')\n")
    assert problems.count("open is not allowed") == 1

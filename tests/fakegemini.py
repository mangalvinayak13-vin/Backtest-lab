import json
import urllib.request
from typing import Any

import pytest

from backtestlab import gemini

KEY = "AIzaTESTKEY0123456789012345678901234"
# the requests a fake service received, as a list that fills up while a test runs
Requests = list[urllib.request.Request]


# put a fake service in place of the real one: it answers with the prepared answers in order
def install(monkeypatch: pytest.MonkeyPatch, answers: list[Any]) -> Requests:
    requests: Requests = []

    def service(request: urllib.request.Request, seconds: int) -> bytes:
        requests.append(request)
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return json.dumps(answer).encode("utf-8")

    monkeypatch.setattr(gemini, "openUrl", service)
    return requests


# a model reply in the shape the service uses
def answerWith(text: str) -> dict[str, Any]:
    return {"candidates": [{"content": {"parts": [{"text": text}]}}]}


# the answer to the models list, with one flash model
MODELS = {
    "models": [{"name": "models/gemini-9-flash", "supportedGenerationMethods": ["generateContent"]}]
}

GOODCODE = """from dataclasses import dataclass
from typing import ClassVar

import numpy as np
import pandas as pd

from backtestlab.api import Floats, VectorStrategy
from backtestlab.indicators import sma
from backtestlab.vectorstrategy import column, finish


# invested while the close is above its average
@dataclass(frozen=True)
class TrendRider(VectorStrategy):
    description: ClassVar[str] = "Invested while the close is above its average."
    window: int = 50

    # the average needs this many bars
    @property
    def warmupBars(self) -> int:
        return self.window

    # one when the close is above the average
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        close = column(frame, "close")
        return finish(np.where(close > sma(close, self.window), 1.0, 0.0), start)
"""
GOODREPLY = (
    "It holds the asset while the price is above its 50 day average.\n\n```python\n"
    + GOODCODE
    + "```"
)


# the JSON a request carried
def sentBody(request: urllib.request.Request) -> dict[str, Any]:
    data = request.data
    assert isinstance(data, bytes)
    body: dict[str, Any] = json.loads(data)
    return body

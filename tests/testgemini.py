import io
import time
import urllib.error
import urllib.request
from email.message import Message
from typing import Any

import pytest
from fakegemini import KEY, MODELS, install, sentBody

from backtestlab import gemini
from backtestlab.errors import AIError


# the models list keeps text models only, and the key goes in a header and not in the address
def testListModelsKeepsTextModelsAndSendsTheKeyInAHeader(monkeypatch: pytest.MonkeyPatch) -> None:
    models = [
        {"name": "models/gemini-9-pro", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-9-flash", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/embedding-1", "supportedGenerationMethods": ["embedContent"]},
        {"name": "models/gemini-9-embed", "supportedGenerationMethods": ["embedContent"]},
        {"name": "models/gemini-9-image", "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/gemini-9-silent"},
    ]
    requests = install(monkeypatch, [{"models": models}])
    names = gemini.listModels(KEY)
    assert names == ["gemini-9-pro", "gemini-9-flash", "gemini-9-silent"]
    assert gemini.chooseModel(names) == "gemini-9-flash"
    request = requests[0]
    assert request.headers["X-goog-api-key"] == KEY
    assert KEY not in request.selector


# a key that can use no text model is an error, and the first model is the fallback
def testNoModels(monkeypatch: pytest.MonkeyPatch) -> None:
    install(monkeypatch, [{"models": []}])
    with pytest.raises(AIError, match="can't use any Gemini text model"):
        gemini.listModels(KEY)
    assert gemini.chooseModel(["gemini-9-pro", "gemini-9-flash-lite"]) == "gemini-9-pro"


# generate sends the system text and the turns, and gives back the answer text
def testGenerateSendsTheConversation(monkeypatch: pytest.MonkeyPatch) -> None:
    reply = {"candidates": [{"content": {"parts": [{"text": "hello "}, {"text": "there"}]}}]}
    requests = install(monkeypatch, [reply])
    text = gemini.generate(KEY, "gemini-9-flash", "be brief", [("user", "hi"), ("model", "yo")])
    assert text == "hello there"
    body = sentBody(requests[0])
    assert body["systemInstruction"]["parts"][0]["text"] == "be brief"
    assert [turn["role"] for turn in body["contents"]] == ["user", "model"]
    assert requests[0].selector.endswith("/models/gemini-9-flash:generateContent")


# an answer with no text says why, and the key never shows in an error
@pytest.mark.parametrize(
    "answer", [{"candidates": [{"finishReason": "SAFETY"}]}, {"promptFeedback": {}}]
)
def testEmptyAnswer(monkeypatch: pytest.MonkeyPatch, answer: dict[str, Any]) -> None:
    install(monkeypatch, [answer])
    with pytest.raises(AIError, match="gave no text"):
        gemini.generate(KEY, "m", "s", [("user", "x")])


# every kind of failure becomes one plain sentence without the key
@pytest.mark.parametrize(
    ("failure", "words"),
    [
        (400, "did not accept"),
        (404, "does not know that model"),
        (429, "free limit"),
        (418, "had a problem"),
    ],
)
def testStatusErrors(monkeypatch: pytest.MonkeyPatch, failure: int, words: str) -> None:
    error = urllib.error.HTTPError("https://x", failure, "bad " + KEY, Message(), io.BytesIO(b""))
    install(monkeypatch, [error])
    with pytest.raises(AIError, match=words) as caught:
        gemini.listModels(KEY)
    assert KEY not in str(caught.value)


# a network failure, a timeout and a broken answer are plain errors too
def testOtherFailures(monkeypatch: pytest.MonkeyPatch) -> None:
    install(monkeypatch, [urllib.error.URLError("down"), TimeoutError()])
    with pytest.raises(AIError, match=r"could not reach Gemini \(down\)"):
        gemini.listModels(KEY)
    with pytest.raises(AIError, match="could not reach Gemini"):
        gemini.listModels(KEY)
    monkeypatch.setattr(gemini, "openUrl", lambda request, seconds: b"not json")
    with pytest.raises(AIError, match="could not be read"):
        gemini.listModels(KEY)


# the real sender reads the bytes of the answer, with the wait time passed on
def testOpenUrlReadsTheAnswer(monkeypatch: pytest.MonkeyPatch) -> None:
    waited: list[int] = []

    class Answer:
        def read(self) -> bytes:
            return b"{}"

        def close(self) -> None:
            return None

    def fakeOpen(request: urllib.request.Request, timeout: int) -> Answer:
        waited.append(timeout)
        return Answer()

    monkeypatch.setattr(urllib.request, "urlopen", fakeOpen)
    assert gemini.openUrl(urllib.request.Request("https://x"), 7) == b"{}"
    assert waited == [7]


# a certificate problem says what it is and how to fix it on a Mac
def testCertificateHint(monkeypatch: pytest.MonkeyPatch) -> None:
    problem = urllib.error.URLError(
        "certificate verify failed: unable to get local issuer certificate"
    )
    install(monkeypatch, [problem])
    with pytest.raises(AIError, match=r"Install Certificates\.command"):
        gemini.listModels(KEY)


# a busy service is waited out: it is asked again after each wait, and then the answer is used
def testBusyServiceIsRetried(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    waited: list[float] = []
    monkeypatch.setattr(time, "sleep", waited.append)
    busy = urllib.error.HTTPError("https://x", 503, "busy", Message(), io.BytesIO(b""))
    requests = install(monkeypatch, [busy, busy, {"models": MODELS["models"]}])
    assert gemini.listModels(KEY) == ["gemini-9-flash"]
    assert waited == [3, 8]
    assert len(requests) == 3
    assert "Gemini is busy (code 503), trying again in 3 seconds" in capsys.readouterr().out


# a service that stays busy gives up after the waits with a plain sentence
def testBusyForeverGivesUp(monkeypatch: pytest.MonkeyPatch) -> None:
    waited: list[float] = []
    monkeypatch.setattr(time, "sleep", waited.append)
    busy = urllib.error.HTTPError("https://x", 503, "busy", Message(), io.BytesIO(b""))
    install(monkeypatch, [busy, busy, busy, busy])
    with pytest.raises(AIError, match=r"Gemini is busy \(code 503\), even after waiting"):
        gemini.listModels(KEY)
    assert waited == [3, 8, 15]

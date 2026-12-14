import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from backtestlab.errors import AIError

BASE = "https://generativelanguage.googleapis.com/v1beta"
SECONDS = 120
ODDKINDS = ("embed", "image", "tts", "audio", "live", "robotics", "vision")
BUSYCODES = (500, 502, 503, 504)
WAITS = (3, 8, 15)
KEYPAGE = "https://aistudio.google.com/api-keys"


# one request to the service, kept apart so tests can swap it for a fake
def openUrl(request: urllib.request.Request, seconds: int) -> bytes:
    response = urllib.request.urlopen(request, timeout=seconds)
    try:
        data: bytes = response.read()
    finally:
        response.close()
    return data


# the plain sentence for an answer code from the service
def explainStatus(code: int) -> str:
    if code in (400, 401, 403):
        return (
            f"Gemini did not accept the request or the key (code {code}). Get a key at {KEYPAGE}."
        )
    if code == 404:
        return "Gemini does not know that model. Run again without --model to pick one."
    if code == 429:
        return "Gemini says you used up the free limit for now. Wait a minute and try again."
    if code == 503:
        return "Gemini is busy (code 503), even after waiting. Try again in a few minutes."
    return f"Gemini had a problem (code {code}). Try again in a moment."


# the plain sentence for a failure to connect, with the real reason and a hint for the usual ones
def explainNetwork(error: Exception) -> str:
    reason = str(getattr(error, "reason", error)) or "no details"
    if "CERTIFICATE" in reason.upper():
        hint = (
            "Python does not trust the website's certificate. On a Mac with Python from "
            "python.org, open the Python folder in Applications and run "
            "Install Certificates.command."
        )
    else:
        hint = "Check your internet connection, VPN and firewall."
    return f"could not reach Gemini ({reason}). {hint}"


# send one request once, with the key in a header, and read the answer as JSON
def sendOnce(key: str, url: str, body: dict[str, Any] | None) -> dict[str, Any]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    headers = {"x-goog-api-key": key, "Content-Type": "application/json"}
    request = urllib.request.Request(url, data=data, headers=headers)
    try:
        answer: dict[str, Any] = json.loads(openUrl(request, SECONDS))
    except urllib.error.HTTPError as error:
        raise ServiceBusy(error.code) from None
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise AIError(explainNetwork(error)) from None
    except ValueError:
        raise AIError("Gemini sent an answer that could not be read.") from None
    return answer


# a busy or failing service answer, kept apart so a few of them can be waited out
@dataclass
class ServiceBusy(Exception):
    code: int


# send a request, waiting a few seconds and trying again when the service is busy
def fetchJson(key: str, url: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    for wait in (*WAITS, None):
        try:
            return sendOnce(key, url, body)
        except ServiceBusy as busy:
            if busy.code not in BUSYCODES or wait is None:
                raise AIError(explainStatus(busy.code)) from None
            print(f"Gemini is busy (code {busy.code}), trying again in {wait} seconds...")
            time.sleep(wait)
    raise AIError("Gemini could not be reached.")


# whether the service says this model can write text, or says nothing about it
def writesText(model: dict[str, Any]) -> bool:
    methods = model.get("supportedGenerationMethods")
    return methods is None or "generateContent" in methods


# the models this key can use to write text, in the order the service lists them
def listModels(key: str) -> list[str]:
    answer = fetchJson(key, f"{BASE}/models?pageSize=100")
    names = []
    for model in answer.get("models", []):
        name = str(model.get("name", "")).removeprefix("models/")
        if name.startswith("gemini") and writesText(model) and not any(w in name for w in ODDKINDS):
            names.append(name)
    if not names:
        raise AIError("this key can't use any Gemini text model.")
    return names


# a fast model for code: the first flash model that isn't a preview or a tiny one, else the first
def chooseModel(names: list[str]) -> str:
    for name in names:
        if "flash" in name and not any(word in name for word in ("lite", "preview", "exp")):
            return name
    return names[0]


# the text the model answered with
def readAnswer(answer: dict[str, Any]) -> str:
    candidates = answer.get("candidates") or []
    parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
    text = "".join(str(part.get("text", "")) for part in parts)
    if not text.strip():
        reason = candidates[0].get("finishReason") if candidates else "blocked"
        raise AIError(f"Gemini gave no text ({reason}). Try rewording the idea.")
    return text


# ask the model, with the conversation so far as (role, text) turns: role is user or model
def generate(key: str, model: str, system: str, turns: list[tuple[str, str]]) -> str:
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": role, "parts": [{"text": text}]} for role, text in turns],
        "generationConfig": {"temperature": 0.2},
    }
    return readAnswer(fetchJson(key, f"{BASE}/models/{model}:generateContent", body))

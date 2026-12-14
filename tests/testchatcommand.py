import builtins
import getpass
from pathlib import Path

import pytest
from fakegemini import GOODREPLY, KEY, MODELS, answerWith, install, sentBody

from backtestlab import chatcommand
from backtestlab.aistrategy import MadeStrategy
from backtestlab.chatcommand import readIdea, readLine, saveStrategy
from backtestlab.cli import main

SAMPLE = "data/sampleprices.csv"


# type the key and the answers to the questions, in order, instead of using the keyboard
def typing(monkeypatch: pytest.MonkeyPatch, key: str, lines: list[str]) -> None:
    monkeypatch.setattr(chatcommand, "readSecret", lambda prompt: key)
    monkeypatch.setattr(chatcommand, "readLine", lambda prompt: lines.pop(0) if lines else "")


# the arguments that every chat test shares, writing into the work folder
def basic(workdir: Path, *extra: str) -> list[str]:
    folder, report = workdir / "saved", workdir / "report.html"
    return ["--csv", SAMPLE, "--folder", str(folder), "--output", str(report), *extra]


# the whole talk: key, model, idea, code, run, save, and the key is never shown
def testTalkWritesRunsAndSaves(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    pytestconfig: pytest.Config,
    workdir: Path,
) -> None:
    monkeypatch.chdir(pytestconfig.rootpath)
    requests = install(monkeypatch, [MODELS, answerWith(GOODREPLY)])
    typing(monkeypatch, KEY, [])
    arguments = ["chat", *basic(workdir, "--idea", "buy above the 50 day average", "--yes")]
    assert main(arguments) == 0
    out = capsys.readouterr()
    assert KEY not in out.out + out.err
    assert "Using the model gemini-9-flash" in out.out
    assert "class TrendRider" in out.out
    assert (workdir / "saved" / "TrendRider.py").exists()
    assert (workdir / "report.html").exists()
    assert (workdir / "report.json").exists()
    assert all(request.headers["X-goog-api-key"] == KEY for request in requests)
    body = sentBody(requests[1])
    assert "buy above the 50 day average" in body["contents"][0]["parts"][0]["text"]
    assert "daily bars from" in body["contents"][0]["parts"][0]["text"]


# a change request goes back with how the last version did, and a second file is saved
def testChangeRequestKeepsTheTalkGoing(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    pytestconfig: pytest.Config,
    workdir: Path,
) -> None:
    monkeypatch.chdir(pytestconfig.rootpath)
    second = GOODREPLY.replace("window: int = 50", "window: int = 80")
    requests = install(monkeypatch, [answerWith(GOODREPLY), answerWith(second)])
    typing(monkeypatch, KEY, ["make the window longer", ""])
    arguments = ["chat", *basic(workdir, "--idea", "trend", "--yes", "--model", "gemini-9-flash")]
    assert main(arguments) == 0
    assert (workdir / "saved" / "TrendRider.py").exists()
    assert (workdir / "saved" / "TrendRider2.py").exists()
    turns = sentBody(requests[-1])["contents"]
    assert [turn["role"] for turn in turns] == ["user", "model", "user"]
    assert "make the window longer" in turns[2]["parts"][0]["text"]
    assert "against" in turns[2]["parts"][0]["text"]


# without --yes the code is run only after a yes, and a no leaves nothing behind
def testCodeIsNotRunWithoutAYes(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    pytestconfig: pytest.Config,
    workdir: Path,
) -> None:
    monkeypatch.chdir(pytestconfig.rootpath)
    install(monkeypatch, [MODELS, answerWith(GOODREPLY)])
    typing(monkeypatch, KEY, ["n"])
    assert main(["chat", *basic(workdir, "--idea", "trend")]) == 0
    assert "Not run and not saved" in capsys.readouterr().out
    assert not (workdir / "saved").exists()
    assert not (workdir / "report.html").exists()


# the idea is typed in lines ending with an empty line when it is not given as an option
def testIdeaIsTypedInLines(
    monkeypatch: pytest.MonkeyPatch,
    pytestconfig: pytest.Config,
    workdir: Path,
) -> None:
    monkeypatch.chdir(pytestconfig.rootpath)
    requests = install(monkeypatch, [MODELS, answerWith(GOODREPLY)])
    typing(monkeypatch, KEY, ["buy when RSI is low", "and sell when it is high", "", "y", ""])
    assert main(["chat", *basic(workdir)]) == 0
    text = sentBody(requests[1])["contents"][0]["parts"][0]["text"]
    assert "buy when RSI is low\nand sell when it is high" in text


# notes from --context are listed, sent only after a yes, and a no stops before any request
def testContextNotesNeedAYes(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    pytestconfig: pytest.Config,
    workdir: Path,
) -> None:
    monkeypatch.chdir(pytestconfig.rootpath)
    notes = workdir / "notes"
    notes.mkdir()
    with (notes / "README.md").open("w", encoding="utf-8") as file:
        file.write("trade the pattern memory signal")
    with (notes / "secrets.txt").open("w", encoding="utf-8") as file:
        file.write("hunter2")
    arguments = ["chat", *basic(workdir, "--idea", "use my notes", "--context", str(notes))]
    requests = install(monkeypatch, [MODELS])
    typing(monkeypatch, KEY, ["n"])
    assert main(arguments) == 1
    assert "nothing was sent" in capsys.readouterr().err
    assert len(requests) == 1
    requests = install(monkeypatch, [MODELS, answerWith(GOODREPLY)])
    typing(monkeypatch, KEY, ["y", "y", ""])
    assert main(arguments) == 0
    text = sentBody(requests[1])["contents"][0]["parts"][0]["text"]
    assert "trade the pattern memory signal" in text
    assert "hunter2" not in text
    assert "1 files would be sent" in capsys.readouterr().out


# a folder with nothing readable is an error before anything is sent
def testContextWithNothingToRead(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    pytestconfig: pytest.Config,
    workdir: Path,
) -> None:
    monkeypatch.chdir(pytestconfig.rootpath)
    install(monkeypatch, [MODELS])
    typing(monkeypatch, KEY, [])
    arguments = ["chat", *basic(workdir, "--idea", "x", "--context", str(workdir))]
    assert main(arguments) == 1
    assert "no text files to read" in capsys.readouterr().err


# every mistake is one plain line and exit code 1
@pytest.mark.parametrize(
    ("extra", "key", "message"),
    [
        (["--idea", "x"], "", "no key was given"),
        ([], KEY, "there was no idea"),
        (["--idea", "x", "--preset", "moon"], KEY, "unknown preset"),
        (["--idea", "x", "--output", "report.json"], KEY, "can't end in .json"),
    ],
)
def testMistakes(
    extra: list[str],
    key: str,
    message: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    pytestconfig: pytest.Config,
    workdir: Path,
) -> None:
    monkeypatch.chdir(pytestconfig.rootpath)
    install(monkeypatch, [MODELS])
    typing(monkeypatch, key, [])
    arguments = ["chat", "--csv", SAMPLE, "--folder", str(workdir / "saved"), *extra]
    assert main(arguments) == 1
    assert message in capsys.readouterr().err


# a missing csv, a wrong option and the help text
def testCsvOptionsAndHelp(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["chat", "--idea", "x"]) == 1
    assert "--csv is needed" in capsys.readouterr().err
    assert main(["chat", "--ticker", "X"]) == 1
    assert "unknown option '--ticker'" in capsys.readouterr().err
    assert main(["chat", "--help"]) == 0
    out = capsys.readouterr().out
    assert "typed hidden" in out
    assert "safety net, not a sandbox" in out


# a second file gets a new name, and a folder that can't be made is an error
def testSaveStrategy(workdir: Path) -> None:
    made = MadeStrategy("Rider", object, "x = 1\n", "")
    assert saveStrategy(made, workdir / "out").name == "Rider.py"
    assert saveStrategy(made, workdir / "out").name == "Rider2.py"
    with pytest.raises(Exception, match="could not save the strategy"):
        saveStrategy(made, workdir / "out" / "Rider.py")


# the real keyboard readers: input ends quietly at the end of input and the key is read hidden
def testKeyboardReaders(monkeypatch: pytest.MonkeyPatch) -> None:
    def ended(prompt: str) -> str:
        raise EOFError

    monkeypatch.setattr(builtins, "input", ended)
    assert readLine("? ") == ""
    assert readIdea() == ""
    monkeypatch.setattr(builtins, "input", lambda prompt: "typed")
    assert readLine("? ") == "typed"
    monkeypatch.setattr(getpass, "getpass", lambda prompt: "secret")
    assert chatcommand.readSecret("key: ") == "secret"


# a service error shows as one plain line and never contains the key
def testServiceErrorIsPlain(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    pytestconfig: pytest.Config,
    workdir: Path,
) -> None:
    monkeypatch.chdir(pytestconfig.rootpath)
    install(monkeypatch, [TimeoutError()])
    typing(monkeypatch, KEY, [])
    assert main(["chat", *basic(workdir, "--idea", "x")]) == 1
    err = capsys.readouterr().err
    assert "could not reach Gemini" in err
    assert KEY not in err

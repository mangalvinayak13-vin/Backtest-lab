import getpass
from pathlib import Path

from backtestlab.aiprompt import SYSTEM, changeMessage, firstMessage
from backtestlab.aistrategy import MadeStrategy, Turns, makeStrategy
from backtestlab.arguments import CHATOPTIONS, Options, parseOptions
from backtestlab.backtest import BacktestResult, runBacktest
from backtestlab.contextfiles import Gathered, gatherContext
from backtestlab.csvsource import loadCsv, saveCsv
from backtestlab.downloadwindow import downloadDates
from backtestlab.errors import AIError, SettingsError
from backtestlab.gemini import KEYPAGE, chooseModel, generate, listModels
from backtestlab.outputfiles import outputPaths, saveOutputs
from backtestlab.prices import PriceData
from backtestlab.terminal import runLines
from backtestlab.walkforwardcommand import pickPreset
from backtestlab.yahoosource import downloadPrices

HISTORYBARS = 300

CHATHELP = (
    "backtestlab chat: describe a strategy in plain words and let Gemini write it",
    "",
    "You give your own Gemini API key when asked. It is typed hidden, kept only while the",
    "command runs, and never saved or printed. Your idea (and any notes you choose with",
    "--context) are sent to Google with that key. Free keys have daily limits.",
    "",
    "Usage:",
    "  backtestlab chat (--csv PATH | --ticker SYMBOL [--start DATE] [--end DATE]",
    "                   [--save-data PATH])",
    "                   [--idea TEXT] [--context FILE|FOLDER ...] [--model NAME]",
    "                   [--preset default|india] [--output report.html] [--folder DIR] [--yes]",
    "",
    "The model writes a strategy file. You read it, say yes, and it is checked for look ahead,",
    "run, and saved in the folder (mystrategies by default) so you can use it again with",
    "--strategy-file. Then you can ask for changes. --yes skips the questions about running.",
    "The code check is a safety net, not a sandbox: read the code before you say yes.",
    "Get a free key at " + KEYPAGE,
)


# one line typed by the user, empty when there is no more input
def readLine(prompt: str) -> str:
    try:
        return input(prompt)
    except EOFError:
        return ""


# the key, typed without showing it on the screen
def readSecret(prompt: str) -> str:
    return getpass.getpass(prompt)


# the idea typed in the terminal: lines until an empty one, so long text can be pasted
def readIdea() -> str:
    print("Describe the strategy in plain words.")
    print("When you are done, press Enter once more on an empty line to send it.")
    lines: list[str] = []
    while True:
        line = readLine("> ")
        if not line.strip():
            break
        lines.append(line)
    return "\n".join(lines)


# ask a yes or no question, always yes with --yes, and ask again when the answer is unclear
def confirm(question: str, options: Options) -> bool:
    if "--yes" in options.flags:
        return True
    for attempt in range(3):
        answer = readLine(f"{question} [y/n] ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        if attempt < 2:
            print("Please type y or n and press Enter.")
    return False


# the notes from --context, shown by name and sent only after a yes
def readNotes(options: Options) -> str:
    paths = options.repeated["--context"]
    if not paths:
        return ""
    gathered = gatherContext(paths)
    if not gathered.files:
        raise SettingsError("--context has no text files to read (secrets and data are skipped).")
    showNotes(gathered)
    if not confirm("Send these to Gemini with your key?", options):
        raise SettingsError("nothing was sent. Run again without --context to use the idea only.")
    return gathered.text


# list what will be sent and what was left out
def showNotes(gathered: Gathered) -> None:
    print(f"These {len(gathered.files)} files would be sent:")
    for name, size in gathered.files:
        print(f"  {name} ({size:,} characters)")
    if gathered.skipped:
        print(f"Left out: {len(gathered.skipped)} files (other types, secrets, or too much text).")


# ask for the key and pick the model, which also shows early if the key is wrong
def connect(options: Options) -> tuple[str, str]:
    key = readSecret(
        "Paste your Gemini API key (nothing shows while you paste, it is not saved): "
    ).strip()
    if not key:
        raise AIError(f"no key was given. Get a free one at {KEYPAGE}.")
    chosen = options.get("--model") or chooseModel(listModels(key))
    print(f"Using the model {chosen}")
    return key, chosen


# save the strategy file in the folder without replacing an older one
def saveStrategy(made: MadeStrategy, folder: Path) -> Path:
    try:
        if not folder.exists():
            folder.mkdir(parents=True)
        path = folder / f"{made.name}.py"
        count = 1
        while path.exists():
            count += 1
            path = folder / f"{made.name}{count}.py"
        with path.open("w", encoding="utf-8") as file:
            file.write(made.code)
    except OSError as error:
        raise SettingsError(
            f"could not save the strategy in {folder} ({error.strerror})."
        ) from error
    return path


# the prices from the file or from Yahoo, and the start and end dates to test between
def loadChatPrices(options: Options) -> tuple[PriceData, str | None, str | None]:
    csvPath, ticker = options.get("--csv"), options.get("--ticker")
    if (csvPath is None) == (ticker is None):
        raise SettingsError("give exactly one of --csv and --ticker.")
    if csvPath is not None:
        if options.get("--save-data") is not None:
            raise SettingsError("--save-data only works with --ticker.")
        return loadCsv(csvPath, options.get("--date-format")), None, None
    start, end = downloadDates(options.get("--start"), options.get("--end"))
    print(f"Downloading {ticker} from Yahoo Finance")
    prices = downloadPrices(ticker or "", start, end, historyBars=HISTORYBARS)
    savePath = options.get("--save-data")
    if savePath is not None:
        try:
            saveCsv(prices, savePath)
        except OSError as error:
            raise SettingsError(
                f"could not save the prices in {savePath}: {error.strerror}."
            ) from error
        print(f"Saved the prices to {savePath}")
    return prices, start, end


# run the strategy, write the report and results files, and give the result
def runMade(
    made: MadeStrategy, prices: PriceData, options: Options, window: tuple[str | None, str | None]
) -> BacktestResult:
    strategy = made.strategyClass()
    result = runBacktest(prices, strategy, pickPreset(options), window[0], window[1])
    report, results = outputPaths(options)
    saveOutputs(result, report, results, f"backtestlab chat --csv {options.get('--csv')}")
    print("\n".join(runLines(result, str(report), str(results))))
    return result


# a few plain lines about how a version did, to tell the model
def resultText(result: BacktestResult) -> str:
    mine, hold = result.strategyRun.metrics, result.holdRun.metrics
    sharpe = "not defined" if mine.sharpeRatio is None else f"{mine.sharpeRatio:.2f}"
    return (
        f"total return {mine.totalReturn:.1%} against {hold.totalReturn:.1%} for holding, "
        f"worst fall {mine.maxDrawdown:.1%} against {hold.maxDrawdown:.1%}, "
        f"Sharpe ratio {sharpe}, {mine.completedTrades} completed trades."
    )


# the talk: write, show, run and save, then ask for changes until the user is done
def converse(
    options: Options,
    prices: PriceData,
    window: tuple[str | None, str | None],
    connection: tuple[str, str],
    turns: Turns,
) -> int:
    key, model = connection
    folder = Path(options.get("--folder") or "mystrategies")

    def send(conversation: Turns) -> str:
        print("Asking Gemini, this can take up to a minute...")
        return generate(key, model, SYSTEM, conversation)

    while True:
        made, turns = makeStrategy(send, turns, prices, print)
        print(f"\n{made.explanation}\n\n{made.code}")
        if not confirm("Run this code on your computer?", options):
            print("Not run and not saved.")
            return 0
        result = runMade(made, prices, options, window)
        print(f"Saved the strategy as {saveStrategy(made, folder)}")
        change = readLine("\nChange anything? Type it, or press Enter to finish: ").strip()
        if not change:
            return 0
        turns = [*turns, ("user", changeMessage(change, resultText(result)))]


# the chat command: connect, read the idea, and talk
def chatCommand(arguments: list[str]) -> int:
    if "--help" in arguments or "-h" in arguments:
        print("\n".join(CHATHELP))
        return 0
    options = parseOptions(arguments, CHATOPTIONS)
    outputPaths(options)
    pickPreset(options)
    prices, start, end = loadChatPrices(options)
    key, model = connect(options)
    idea = options.get("--idea") or readIdea()
    if not idea.strip():
        raise SettingsError("there was no idea to work from.")
    days = prices.frame.index
    first = firstMessage(
        idea, readNotes(options), len(days), days[0].date().isoformat(), days[-1].date().isoformat()
    )
    return converse(options, prices, (start, end), (key, model), [("user", first)])

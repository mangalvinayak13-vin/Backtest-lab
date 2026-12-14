from backtestlab.arguments import Options
from backtestlab.errors import SettingsError


# the limits a result has to meet: a lowest Sharpe ratio and whether it must beat holding
def readGate(options: Options) -> tuple[float | None, bool]:
    text = options.get("--min-sharpe")
    if text is None:
        return None, "--beat-holding" in options.flags
    try:
        return float(text), "--beat-holding" in options.flags
    except ValueError:
        raise SettingsError(f"--min-sharpe should be a number, but got '{text}'.") from None


# the plain sentences for every limit the result missed, empty when it passed
def gateFailures(
    sharpe: float | None,
    totalReturn: float,
    holdReturn: float,
    gate: tuple[float | None, bool],
) -> list[str]:
    minimum, mustBeatHolding = gate
    failures = []
    if minimum is not None and (sharpe is None or sharpe < minimum):
        shown = "not defined" if sharpe is None else f"{sharpe:.2f}"
        failures.append(f"the Sharpe ratio is {shown}, below the minimum of {minimum:.2f}.")
    if mustBeatHolding and totalReturn <= holdReturn:
        failures.append(
            f"the total return of {totalReturn:.1%} did not beat holding at {holdReturn:.1%}."
        )
    return failures


# print the missed limits and give the exit code for them: 0 when there are none, else 2
def reportGate(failures: list[str]) -> int:
    for failure in failures:
        print(f"Check failed: {failure}")
    return 2 if failures else 0

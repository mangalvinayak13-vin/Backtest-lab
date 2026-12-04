from backtestlab.errors import SettingsError
from backtestlab.metrics import Metrics

OBJECTIVES = ("sharpe", "calmar", "annualised", "total")


# the score of a run for one objective, or None when it can not be worked out
def score(metrics: Metrics, objective: str) -> float | None:
    if objective == "sharpe":
        return metrics.sharpeRatio
    if objective == "annualised":
        return metrics.annualisedReturn
    if objective == "total":
        return metrics.totalReturn
    if objective == "calmar":
        if metrics.annualisedReturn is None or metrics.maxDrawdown >= 0:
            return None
        return metrics.annualisedReturn / abs(metrics.maxDrawdown)
    raise SettingsError(f"objective must be one of {', '.join(OBJECTIVES)}, but it is {objective}.")

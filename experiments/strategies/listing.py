import sys
from dataclasses import fields
from pathlib import Path

from backtestlab.secondseries import IndexRegime, RelativeStrengthTrend
from backtestlab.strategylist import NEWSTRATEGIES

# where each rule comes from, mostly from memory; FINDINGS.md says which were checked
SOURCES = {
    "ema-crossover": "common swing setting 20 and 50, our choice",
    "price-above-ma": "the 200 day rule; Faber 2007 uses a monthly version",
    "trend-ensemble": "our choice, so no single lucky window decides",
    "macd": "Appel, 12, 26, 9",
    "momentum": "time series momentum, Moskowitz, Ooi and Pedersen 2012",
    "adx-trend": "Wilder 1978, threshold 25 is the common one",
    "ichimoku": "Hosoda, 9, 26, 52",
    "supertrend": "common defaults, average true range 10 and multiplier 3",
    "parabolic-sar": "Wilder 1978, 0.02, 0.02, 0.20",
    "obv-trend": "Granville, average length 20 is our choice",
    "cmf-trend": "Chaikin, 20 is the common default",
    "volatility-target": "Moreira and Muir 2017, 15 percent target is our choice",
    "volatility-filter": "our choice",
    "atr-sizing": "one Turtle unit risks 1 percent of the money per average true range",
    "seasonal-months": "Bouman and Jacobsen 2002, the Halloween effect",
    "weekday-effect": "the old weekend effect, a test of day of the week patterns",
    "random-entry": "a control: what chance alone does",
    "signals-file": "any other program can feed it",
    "donchian-breakout": "Turtle System 1, 20 and 10 (System 2 is 55 and 20)",
    "keltner-breakout": "the modern average true range version, 20, 10, 2",
    "bollinger-squeeze": "Bollinger, six month low of band width is 125 bars",
    "volume-breakout": "O'Neil style volume rule, a simplification of it",
    "rsi-reversion": "Wilder 1978, 14, 30, 70",
    "rsi2": "Connors and Alvarez 2008, they buy at the close, here it is the next open",
    "double-sevens": "Connors and Alvarez 2008",
    "bollinger-reversion": "Bollinger, 20 and 2, standard deviation of the whole group",
    "stochastic-reversion": "Lane, 14, 3, 3; smoothing 1 gives Williams percent R",
    "cci-reversion": "Lambert 1980, 20 and 0.015",
    "ibs-reversion": "common thresholds 0.2 and 0.8",
    "losing-streak": "our choice, 3 lower closes",
    "mfi-reversion": "Quong and Soudack, 14, 20, 80",
    "turtle": "the Turtle rules, without the System 1 skip rule, capped at no leverage",
    "cumulative-rsi": "Connors and Alvarez; the 35 and 65 levels are from a secondary source",
    "faber-timing": "Faber 2007, 10 month average, signal read at the last month end",
    "kaufman-trend": "Kaufman, 10, 2, 30",
    "aroon-trend": "Chande 1995, 25",
    "vortex-trend": "Botes and Siepman 2010, 14",
    "trix-trend": "Hutson 1983, 15",
    "breakout-ensemble": "several Donchian speeds averaged, our choice of speeds",
    "ewmac": (
        "Carver 2015; the scalars 5.3 and 2.65 are in his example config, "
        "the others match his book table as a second source reports it"
    ),
    "elder-ray": "Elder, 13 day exponential average",
    "stop-loss": "O'Neil's 7 to 8 percent rule; close based, so a gap can pass the stop",
    "atr-stop": "the Turtle 2N stop",
    "trailing-stop": "10 percent from the highest close, our choice",
    "chandelier-exit": "LeBeau, 22 bars and 3 average true ranges",
    "profit-target": "20 percent, our choice",
    "time-exit": "20 bars, our choice",
    "equity-curve-filter": "trade only while the strategy's own paper equity is above its average",
    "drawdown-brake": "cut exposure after a fall in the strategy's own paper equity",
    "delay": "the delay test: the same decisions one or two bars later",
}


# the parameters of a strategy as name and default
def parameters(name: str) -> str:
    items = [f"{field.name}={field.default}" for field in fields(NEWSTRATEGIES[name])]
    return ", ".join(items) if items else "none"


# a markdown table of every strategy in the lab
def main() -> int:
    lines = [
        "# Every strategy in the lab",
        "",
        "This table is made from the registry by `listing.py`, so it matches the code.",
        "",
        "| Command name | What it does | Settings and defaults | Source |",
        "|---|---|---|---|",
    ]
    for name, strategyClass in NEWSTRATEGIES.items():
        lines.append(
            f"| `{name}` | {strategyClass.description} | {parameters(name)} | {SOURCES[name]} |"
        )
    lines += [
        "",
        "## Needs a second price series",
        "",
        "These read the close of a market index from a column added with `withIndex`, so they "
        "work from Python and from `study`, not from the command line.",
        "",
        "| Name | What it does | Settings and defaults |",
        "|---|---|---|",
    ]
    for label, extra in (
        ("index-regime", IndexRegime),
        ("relative-strength", RelativeStrengthTrend),
    ):
        items = ", ".join(f"{field.name}={field.default}" for field in fields(extra))
        lines.append(f"| `{label}` | {extra.description} | {items} |")
    with Path(sys.argv[1]).open("w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return 0


sys.exit(main())

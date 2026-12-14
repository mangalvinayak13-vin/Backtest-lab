import statistics
from dataclasses import dataclass
from typing import Any, ClassVar

import numpy as np
import pandas as pd

from backtestlab.baselines import HoldEverything
from backtestlab.errors import SettingsError
from backtestlab.grid import Axis, combinations, neighbours, settingsOf
from backtestlab.indicators import Floats
from backtestlab.metrics import Metrics, curveMetrics, runMetrics
from backtestlab.objectives import score
from backtestlab.prices import PriceData
from backtestlab.pricewarnings import indexDays
from backtestlab.settings import Settings
from backtestlab.strategylist import ALLSTRATEGIES
from backtestlab.trades import buildRoundTrips
from backtestlab.vectordriver import runVector
from backtestlab.vectorstrategy import VectorStrategy
from backtestlab.window import Window


# one training stretch followed by the test stretch that comes right after it, as bar positions
@dataclass(frozen=True)
class Fold:
    number: int
    trainFirst: int
    trainLast: int
    testFirst: int
    testLast: int


# what happened in one fold
@dataclass(frozen=True)
class FoldResult:
    fold: Fold
    chosen: dict[str, Any] | None
    trainScore: float | None
    trainAnnualised: float | None
    test: Metrics | None
    hold: Metrics
    testStart: str
    testEnd: str


# the whole walk forward: the folds, the stitched unseen result and the checks on it
@dataclass(frozen=True)
class WalkForwardResult:
    folds: tuple[FoldResult, ...]
    stitched: Metrics
    hold: Metrics
    efficiency: float | None
    tried: int
    warnings: tuple[str, ...]


# a path worked out elsewhere, played back bar by bar
@dataclass(frozen=True, repr=False)
class FixedPath(VectorStrategy):
    description: ClassVar[str] = "Plays back a ready made path of targets."
    values: tuple[float, ...] = ()

    # the path is already made
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        return np.array(self.values[: len(frame)], dtype=np.float64)


# the folds: train bars, then test bars, rolling forward by one test period, with the end held out
def makeFolds(
    total: int, first: int, train: int, test: int, anchored: bool, holdout: int
) -> list[Fold]:
    folds: list[Fold] = []
    testFirst = first + train
    while testFirst + test <= total - holdout:
        trainFirst = first if anchored else testFirst - train
        folds.append(
            Fold(len(folds) + 1, trainFirst, testFirst - 1, testFirst, testFirst + test - 1)
        )
        testFirst += test
    return folds


# the numbers of one strategy over bars first to last, starting flat on bar first
def runMetricsOver(
    prices: PriceData, strategy: VectorStrategy, settings: Settings, first: int, last: int
) -> Metrics:
    result = runVector(prices, strategy, settings, Window(first, last, ()))
    days = indexDays(result.bars)
    trips = buildRoundTrips(result.fills, days[-1], float(prices.frame["close"].iloc[last]))
    return runMetrics(result, trips, settings)


# the score of every combination on the training bars, None for a combination that traded too little
def trainScores(
    prices: PriceData,
    strategyClass: Any,
    axes: list[Axis],
    settings: Settings,
    fold: Fold,
    objective: str,
    minTrades: int,
) -> dict[tuple[int, ...], tuple[float, Metrics] | None]:
    scores: dict[tuple[int, ...], tuple[float, Metrics] | None] = {}
    for key in combinations(axes):
        strategy = strategyClass(**settingsOf(axes, key))
        metrics = runMetricsOver(prices, strategy, settings, fold.trainFirst, fold.trainLast)
        value = score(metrics, objective)
        enough = (metrics.completedTrades or 0) >= minTrades
        scores[key] = (value, metrics) if value is not None and enough else None
    return scores


# the combination to use: the best score, or the best average over a combination and its neighbours
def pickKey(
    scores: dict[tuple[int, ...], float | None], axes: list[Axis], how: str
) -> tuple[int, ...] | None:
    valid = {key: value for key, value in scores.items() if value is not None}
    if not valid:
        return None
    if how == "best":
        return max(valid, key=lambda key: valid[key])
    if how != "plateau":
        raise SettingsError(f"pick must be best or plateau, but it is {how}.")

    def average(key: tuple[int, ...]) -> float:
        around = [valid[other] for other in [key, *neighbours(axes, key)] if other in valid]
        return sum(around) / len(around)

    return max(valid, key=average)


# walk forward over one prices table and one grid, for a strategy known by name
def walkForward(
    prices: PriceData,
    strategyName: str,
    axes: list[Axis],
    settings: Settings,
    train: int,
    test: int,
    objective: str = "sharpe",
    how: str = "plateau",
    anchored: bool = False,
    holdout: int = 0,
    minTrades: int = 1,
) -> WalkForwardResult:
    return walkForwardClass(
        prices,
        ALLSTRATEGIES[strategyName],
        axes,
        settings,
        train,
        test,
        objective,
        how,
        anchored,
        holdout,
        minTrades,
    )


# walk forward over one prices table and one grid, for a strategy class
def walkForwardClass(
    prices: PriceData,
    strategyClass: Any,
    axes: list[Axis],
    settings: Settings,
    train: int,
    test: int,
    objective: str = "sharpe",
    how: str = "plateau",
    anchored: bool = False,
    holdout: int = 0,
    minTrades: int = 1,
) -> WalkForwardResult:
    first = max(strategyClass(**settingsOf(axes, key)).warmupBars for key in combinations(axes)) - 1
    folds = makeFolds(len(prices.frame), first, train, test, anchored, holdout)
    if not folds:
        raise SettingsError(
            f"There is no room for a fold: {len(prices.frame)} bars, {first + 1} for the warm up, "
            f"{train} to train, {test} to test and {holdout} held out."
        )
    path = np.zeros(len(prices.frame))
    results = []
    for fold in folds:
        scores = trainScores(prices, strategyClass, axes, settings, fold, objective, minTrades)
        key = pickKey({k: (p[0] if p else None) for k, p in scores.items()}, axes, how)
        results.append(foldResult(prices, strategyClass, axes, settings, fold, key, scores, path))
    return summarise(prices, settings, results, path, len(combinations(axes)) * len(folds))


# test one fold with the chosen setting and write its test targets into the stitched path
def foldResult(
    prices: PriceData,
    strategyClass: Any,
    axes: list[Axis],
    settings: Settings,
    fold: Fold,
    key: tuple[int, ...] | None,
    scores: dict[tuple[int, ...], tuple[float, Metrics] | None],
    path: Floats,
) -> FoldResult:
    days = indexDays(prices.frame)
    hold = runMetricsOver(prices, HoldEverything(), settings, fold.testFirst, fold.testLast)
    start, end = days[fold.testFirst].date().isoformat(), days[fold.testLast].date().isoformat()
    pair = scores[key] if key is not None else None
    if key is None or pair is None:
        return FoldResult(fold, None, None, None, None, hold, start, end)
    strategy = strategyClass(**settingsOf(axes, key))
    frame = prices.frame.iloc[: fold.testLast + 1]
    path[fold.testFirst : fold.testLast + 1] = strategy.targets(frame, fold.testFirst)[
        fold.testFirst :
    ]
    test = runMetricsOver(prices, strategy, settings, fold.testFirst, fold.testLast)
    return FoldResult(
        fold, settingsOf(axes, key), pair[0], pair[1].annualisedReturn, test, hold, start, end
    )


# the stitched unseen result next to holding, with the checks that matter
def summarise(
    prices: PriceData, settings: Settings, results: list[FoldResult], path: Floats, tried: int
) -> WalkForwardResult:
    first, last = results[0].fold.testFirst, results[-1].fold.testLast
    stitchedRun = runVector(
        prices, FixedPath(tuple(float(v) for v in path)), settings, Window(first, last, ())
    )
    days = indexDays(stitchedRun.bars)
    equity = [float(v) for v in stitchedRun.bars["equity"].values]
    stitched = curveMetrics(days, equity, settings)
    hold = runMetricsOver(prices, HoldEverything(), settings, first, last)
    trained = [r.trainAnnualised for r in results if r.trainAnnualised is not None]
    efficiency = None
    if trained and stitched.annualisedReturn is not None and statistics.mean(trained) > 0:
        efficiency = stitched.annualisedReturn / statistics.mean(trained)
    return WalkForwardResult(
        tuple(results),
        stitched,
        hold,
        efficiency,
        tried,
        tuple(checks(results, stitched, hold, efficiency)),
    )


# plain warnings about a walk forward that should not be trusted at face value
def checks(
    results: list[FoldResult], stitched: Metrics, hold: Metrics, efficiency: float | None
) -> list[str]:
    notes = []
    if len(results) < 4:
        notes.append(
            f"Only {len(results)} folds, so the result rests on very few unseen stretches."
        )
    if any(r.chosen is None for r in results):
        notes.append(
            "In at least one fold no setting traded enough in training, so it stayed in cash."
        )
    if stitched.totalReturn < hold.totalReturn:
        notes.append("The unseen result earned less than simply holding over the same dates.")
    if efficiency is not None and efficiency < 0.5:
        notes.append("Walk forward efficiency is below 0.5, a common sign of overfitting.")
    gains = [r.test.totalReturn for r in results if r.test is not None]
    if gains and sum(1 for gain in gains if gain > 0) < len(gains) / 2:
        notes.append("Fewer than half of the test stretches made a profit.")
    return notes


# a number as a percentage, or a dash
def pct(value: float | None) -> str:
    return "-" if value is None else f"{100 * value:.1f}%"


# the markdown report of a walk forward
def reportLines(result: WalkForwardResult, name: str, objective: str, how: str) -> list[str]:
    lines = [
        f"# Walk forward: {name}",
        "",
        f"Objective {objective}, picked by {how}. Settings tried in total: {result.tried}.",
        "",
        "| Fold | Test from | Test to | Chosen settings | Train score | Test | Hold |",
        "|---|---|---|---|---|---|---|",
    ]
    for item in result.folds:
        chosen = ", ".join(f"{k}={v}" for k, v in (item.chosen or {}).items()) or "none (cash)"
        trainText = "-" if item.trainScore is None else f"{item.trainScore:.2f}"
        testText = pct(item.test.totalReturn if item.test else None)
        lines.append(
            f"| {item.fold.number} | {item.testStart} | {item.testEnd} | {chosen} | {trainText} "
            f"| {testText} | {pct(item.hold.totalReturn)} |"
        )
    efficiency = "-" if result.efficiency is None else f"{result.efficiency:.2f}"
    lines += [
        "",
        "| | Unseen stretches stitched | Holding |",
        "|---|---|---|",
        f"| Total return | {pct(result.stitched.totalReturn)} | {pct(result.hold.totalReturn)} |",
        f"| Yearly return | {pct(result.stitched.annualisedReturn)} "
        f"| {pct(result.hold.annualisedReturn)} |",
        f"| Worst fall | {pct(result.stitched.maxDrawdown)} | {pct(result.hold.maxDrawdown)} |",
        f"| Sharpe ratio | {result.stitched.sharpeRatio or 0:.2f} "
        f"| {result.hold.sharpeRatio or 0:.2f} |",
        "",
        "Walk forward efficiency (unseen yearly return divided by the average yearly "
        f"return in training): {efficiency}",
        "",
    ]
    lines += [f"Warning: {note}" for note in result.warnings]
    return lines

from dataclasses import replace
from datetime import datetime, timedelta

import numpy as np
import pytest
from vectorhelpers import randomBars

from backtestlab.errors import SettingsError
from backtestlab.grid import Axis, neighbours, parseAxis, settingsOf
from backtestlab.luckcheck import randomRank
from backtestlab.metrics import curveMetrics
from backtestlab.objectives import score
from backtestlab.presets import INDIA
from backtestlab.strategylist import ALLSTRATEGIES
from backtestlab.trendrules import PriceAboveMovingAverage
from backtestlab.walkforward import makeFolds, pickKey, runMetricsOver, walkForward


def testFoldsRollForwardByOneTestPeriodAndLeaveTheHoldoutAlone() -> None:
    folds = makeFolds(1000, 100, 300, 100, False, 100)
    assert [fold.testFirst for fold in folds] == [400, 500, 600, 700, 800]
    assert folds[0].trainFirst == 100
    assert folds[1].trainFirst == 200
    assert folds[-1].testLast == 899
    assert all(fold.trainLast + 1 == fold.testFirst for fold in folds)


def testAnchoredFoldsKeepTheirStart() -> None:
    folds = makeFolds(1000, 100, 300, 100, True, 0)
    assert {fold.trainFirst for fold in folds} == {100}
    assert folds[-1].testLast == 999


def testNoRoomForAFoldIsAClearError() -> None:
    prices = randomBars(1, 300)
    axes = [Axis("window", (50, 100))]
    with pytest.raises(SettingsError, match="no room"):
        walkForward(prices, "price-above-ma", axes, INDIA, 400, 100)


def testBestAndPlateauPickDifferentlyOnALoneSpike() -> None:
    axes = [Axis("window", (1, 2, 3, 4, 5))]
    scores: dict[tuple[int, ...], float | None] = {
        (0,): 1.0,
        (1,): 5.0,
        (2,): 1.0,
        (3,): 3.0,
        (4,): 3.2,
    }
    assert pickKey(scores, axes, "best") == (1,)
    assert pickKey(scores, axes, "plateau") == (4,)
    assert pickKey({(0,): None}, axes, "best") is None
    with pytest.raises(SettingsError):
        pickKey(scores, axes, "worst")


def testGridPartsAndNeighbours() -> None:
    axis = parseAxis(PriceAboveMovingAverage, "window=50/100/200")
    assert axis == Axis("window", (50, 100, 200))
    both = [axis, Axis("other", (1, 2))]
    assert neighbours(both, (1, 0)) == [(0, 0), (2, 0), (1, 1)]
    assert settingsOf(both, (2, 1)) == {"window": 200, "other": 2}
    for bad in ("nope=1/2", "window", "window="):
        with pytest.raises(SettingsError):
            parseAxis(PriceAboveMovingAverage, bad)
    with pytest.raises(SettingsError):
        parseAxis(PriceAboveMovingAverage, "window=ten")


def testObjectives() -> None:
    days = [datetime(2024, 1, 1) + timedelta(days=number) for number in range(400)]
    equity = [
        100.0 * (1.001**number) * (0.9 if 100 < number < 150 else 1.0) for number in range(400)
    ]
    metrics = curveMetrics(days, equity, INDIA)
    assert score(metrics, "total") == metrics.totalReturn
    assert score(metrics, "annualised") == metrics.annualisedReturn
    assert score(metrics, "sharpe") == metrics.sharpeRatio
    calmar = score(metrics, "calmar")
    assert calmar is not None
    assert calmar == pytest.approx((metrics.annualisedReturn or 0) / abs(metrics.maxDrawdown))
    with pytest.raises(SettingsError):
        score(metrics, "luck")


def testOneSettingOneFoldEqualsAPlainRunOverTheTestBars() -> None:
    prices = randomBars(5, 700)
    axes = [Axis("window", (100,))]
    result = walkForward(prices, "price-above-ma", axes, INDIA, 300, 250, minTrades=0)
    fold = result.folds[0].fold
    plain = runMetricsOver(
        prices, PriceAboveMovingAverage(window=100), INDIA, fold.testFirst, fold.testLast
    )
    assert len(result.folds) >= 1
    first = result.folds[0].test
    assert first is not None
    assert first.totalReturn == pytest.approx(plain.totalReturn)


def testTheChoiceInAFoldIgnoresPricesAfterItsTrainingEnd() -> None:
    prices = randomBars(7, 900)
    axes = [Axis("window", (20, 50, 100, 150))]
    base = walkForward(prices, "price-above-ma", axes, INDIA, 400, 150, minTrades=0)
    fold = base.folds[0].fold
    frame = prices.frame.copy()
    generator = np.random.Generator(np.random.PCG64(99))
    for number in range(fold.testFirst, len(frame)):
        frame.iloc[number] = frame.iloc[number] * float(generator.uniform(0.5, 1.5))
    changed = walkForward(
        replace(prices, frame=frame), "price-above-ma", axes, INDIA, 400, 150, minTrades=0
    )
    assert changed.folds[0].chosen == base.folds[0].chosen
    assert changed.folds[0].trainScore == base.folds[0].trainScore


def testRandomRankIsAShareBetweenZeroAndOneAndMatchesAPlainRun() -> None:
    prices = randomBars(12, 500)
    strategy = PriceAboveMovingAverage(window=100)
    result = randomRank(prices, strategy, INDIA, seeds=20)
    plain = runMetricsOver(prices, strategy, INDIA, 99, 499)
    assert result.totalReturn == pytest.approx(plain.totalReturn)
    assert 0.0 <= result.rank <= 1.0
    assert result.runs == 20


def testStitchedResultStartsWithTheStartingCashAndCoversEveryTestBar() -> None:
    prices = randomBars(9, 900)
    axes = [Axis("shortWindow", (20, 50)), Axis("longWindow", (100, 150))]
    result = walkForward(prices, "ma-crossover", axes, INDIA, 300, 150, minTrades=0)
    assert result.stitched.startingValue == pytest.approx(INDIA.startingCash)
    assert result.tried == 4 * len(result.folds)
    assert "ma-crossover" in ALLSTRATEGIES

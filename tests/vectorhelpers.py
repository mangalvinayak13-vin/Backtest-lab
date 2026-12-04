from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from backtestlab.indicators import Floats
from backtestlab.prices import PriceData, Row, buildPrices
from backtestlab.vectorstrategy import VectorStrategy

FIRST = datetime(2020, 1, 1)


# random but valid bars with open, high, low, close and volume, made from a seed
def randomBars(seed: int, bars: int, volume: bool = True) -> PriceData:
    generator = np.random.Generator(np.random.PCG64(seed))
    moves = generator.normal(0.0003, 0.015, bars)
    gaps = generator.normal(0.0, 0.004, bars)
    closes = 100 * np.exp(np.cumsum(moves))
    opens = np.concatenate([[100.0], closes[:-1]]) * np.exp(gaps)
    highs = np.maximum(opens, closes) * (1 + np.abs(generator.normal(0, 0.006, bars)))
    lows = np.minimum(opens, closes) * (1 - np.abs(generator.normal(0, 0.006, bars)))
    volumes = generator.integers(1000, 5000, bars).astype(float)
    rows = []
    day = FIRST
    for number in range(bars):
        while day.weekday() > 4:
            day += timedelta(days=1)
        rows.append(
            Row(
                day,
                float(opens[number]),
                float(highs[number]),
                float(lows[number]),
                float(closes[number]),
                float(volumes[number]) if volume else float("nan"),
            )
        )
        day += timedelta(days=1)
    return buildPrices(rows, volume, "random", [])


# whether the targets of shorter frames equal the start of the targets of the full frame
def isCausal(strategy: VectorStrategy, frame: pd.DataFrame, start: int) -> bool:
    full = strategy.targets(frame, start)
    for cut in (len(frame) * 2 // 3, len(frame) * 5 // 6):
        part = strategy.targets(frame.iloc[:cut], start)
        if not np.allclose(part, full[:cut], rtol=0, atol=1e-12):
            return False
    return True


# the targets of a strategy as a plain list
def pathOf(strategy: VectorStrategy, frame: pd.DataFrame, start: int) -> Floats:
    return strategy.targets(frame, start)


# a run of weekdays, one date per bar, starting on the first of the test dates
def businessIndex(count: int) -> pd.DatetimeIndex:
    days: list[datetime] = []
    day = FIRST
    while len(days) < count:
        if day.weekday() < 5:
            days.append(day)
        day += timedelta(days=1)
    return pd.DatetimeIndex(days)


# whether two paths are exactly equal
def same(first: Floats, second: Floats) -> bool:
    return len(first) == len(second) and bool(np.all(first == second))

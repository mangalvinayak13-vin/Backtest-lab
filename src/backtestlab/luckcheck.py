import statistics
from dataclasses import dataclass

from backtestlab.baselines import RandomEntry
from backtestlab.prices import PriceData
from backtestlab.settings import Settings
from backtestlab.vectorstrategy import VectorStrategy
from backtestlab.walkforward import runMetricsOver
from backtestlab.window import chooseWindow


# how a strategy compares with random entry that is invested as much of the time
@dataclass(frozen=True)
class LuckResult:
    totalReturn: float
    timeInvested: float
    randomMedian: float
    rank: float
    runs: int


# run the strategy and then random entry with the same share of time invested, once per seed
def randomRank(
    prices: PriceData,
    strategy: VectorStrategy,
    settings: Settings,
    seeds: int = 200,
    start: str | None = None,
    end: str | None = None,
) -> LuckResult:
    window = chooseWindow(prices, strategy.warmupBars, start, end)
    mine = runMetricsOver(prices, strategy, settings, window.first, window.last)
    share = mine.timeInMarket or 0.0
    returns = [
        runMetricsOver(
            prices, RandomEntry(share=share, seed=seed), settings, window.first, window.last
        ).totalReturn
        for seed in range(1, seeds + 1)
    ]
    beaten = sum(1 for value in returns if value < mine.totalReturn) / seeds
    return LuckResult(mine.totalReturn, share, statistics.median(returns), beaten, seeds)

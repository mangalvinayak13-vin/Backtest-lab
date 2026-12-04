from collections.abc import Callable
from dataclasses import dataclass
from typing import ClassVar

import numpy as np
import pandas as pd

from backtestlab.errors import SettingsError
from backtestlab.indicators import Floats, atr, earlier, highest, sma
from backtestlab.innerlookup import makeVector
from backtestlab.vectorstrategy import VectorStrategy, column, finish, wilderWarmup


# the four price columns of a frame as plain arrays
@dataclass(frozen=True)
class Bars:
    opens: Floats
    highs: Floats
    lows: Floats
    closes: Floats


# what the guard remembers about the trade it is watching
@dataclass
class GuardState:
    held: bool = False
    pending: bool = False
    armed: bool = True
    entryBar: int = -1
    entryPrice: float = np.nan
    peak: float = np.nan


# one bar of the guard: follow the inner target unless the stop has fired, then wait for a new entry
def stepGuard(
    state: GuardState,
    t: int,
    want: float,
    bars: Bars,
    stopped: Callable[[int, GuardState], bool],
) -> float:
    if state.pending:
        state.held, state.pending = True, False
        state.entryBar, state.entryPrice, state.peak = (
            t,
            float(bars.opens[t]),
            float(bars.closes[t]),
        )
    elif state.held:
        state.peak = max(state.peak, float(bars.closes[t]))
    if want <= 0:
        state.armed = True
    if state.held and stopped(t, state):
        state.held, state.armed = False, False
        return 0.0
    decision = want if state.armed else 0.0
    if decision <= 0:
        state.held = False
    elif not state.held:
        state.pending = True
    return decision


# a strategy wrapped by a rule that watches the open trade, named by its registry name
@dataclass(frozen=True)
class Overlay(VectorStrategy):
    innerName: str = "price-above-ma"
    innerParams: str = ""

    # the extra lines the stop rule needs, worked out once for the whole frame
    def extras(self, bars: Bars) -> tuple[Floats, ...]:
        return ()

    # whether the trade has hit its stop at the close of bar t, never for overlays without a stop
    def stopped(self, t: int, state: GuardState, bars: Bars, extras: tuple[Floats, ...]) -> bool:
        return False

    # the inner strategy, built from its name
    def inner(self) -> VectorStrategy:
        return makeVector(self.innerName, self.innerParams)

    # the inner strategy needs its own history
    @property
    def warmupBars(self) -> int:
        return self.inner().warmupBars

    # the inner strategy must exist and be fine
    def check(self) -> None:
        self.inner()

    # the inner path with the stop rule laid over it
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        wanted = self.inner().targets(frame, start)
        bars = Bars(*(column(frame, name) for name in ("open", "high", "low", "close")))
        extras = self.extras(bars)
        state = GuardState()
        path = np.zeros(len(wanted))
        for t in range(start, len(wanted)):
            path[t] = stepGuard(
                state,
                t,
                float(wanted[t]),
                bars,
                lambda bar, held: self.stopped(bar, held, bars, extras),
            )
        return finish(path, start)


# sell when the close is a set share under the price paid
@dataclass(frozen=True)
class StopLoss(Overlay):
    description: ClassVar[str] = (
        "Follows the inner strategy but sells when the close is a set share below the open the "
        "trade was entered at, then waits for the inner strategy to give a fresh entry."
    )
    percent: float = 0.08

    # the share must be from 0 to 1
    def check(self) -> None:
        super().check()
        if not 0 < self.percent < 1:
            raise SettingsError(f"stop-loss needs 0 < percent < 1, but percent is {self.percent}.")

    # the close is under the entry price less the share
    def stopped(self, t: int, state: GuardState, bars: Bars, extras: tuple[Floats, ...]) -> bool:
        return bool(bars.closes[t] < state.entryPrice * (1 - self.percent))


# sell when the close is a number of average true ranges under the price paid
@dataclass(frozen=True)
class ATRStop(Overlay):
    description: ClassVar[str] = (
        "Follows the inner strategy but sells when the close is a number of average true ranges "
        "below the entry price (the Turtle 2N stop), then waits for a fresh entry."
    )
    window: int = 20
    multiplier: float = 2.0

    # the average true range needs a Wilder warm up too
    @property
    def warmupBars(self) -> int:
        return max(self.inner().warmupBars, wilderWarmup(self.window))

    # the window must be at least 1 and the multiplier above 0
    def check(self) -> None:
        super().check()
        if self.window < 1 or not self.multiplier > 0:
            raise SettingsError(
                f"atr-stop needs window >= 1 and multiplier > 0, but they are {self.window} "
                f"and {self.multiplier}."
            )

    # the average true range of every bar
    def extras(self, bars: Bars) -> tuple[Floats, ...]:
        return (atr(bars.highs, bars.lows, bars.closes, self.window),)

    # the close is under the entry price less the range seen when the order was placed
    def stopped(self, t: int, state: GuardState, bars: Bars, extras: tuple[Floats, ...]) -> bool:
        reach = self.multiplier * extras[0][max(state.entryBar - 1, 0)]
        return bool(bars.closes[t] < state.entryPrice - reach)


# sell when the close falls a set share from the highest close since the entry
@dataclass(frozen=True)
class TrailingStop(Overlay):
    description: ClassVar[str] = (
        "Follows the inner strategy but sells when the close falls a set share from the highest "
        "close since the entry, then waits for a fresh entry."
    )
    percent: float = 0.1

    # the share must be from 0 to 1
    def check(self) -> None:
        super().check()
        if not 0 < self.percent < 1:
            raise SettingsError(
                f"trailing-stop needs 0 < percent < 1, but percent is {self.percent}."
            )

    # the close is under the peak less the share
    def stopped(self, t: int, state: GuardState, bars: Bars, extras: tuple[Floats, ...]) -> bool:
        return bool(bars.closes[t] < state.peak * (1 - self.percent))


# sell under the highest high of the last bars less a number of average true ranges
@dataclass(frozen=True)
class ChandelierExit(Overlay):
    description: ClassVar[str] = (
        "Follows the inner strategy but sells when the close is under the highest high of the "
        "last window bars less a number of average true ranges (LeBeau's Chandelier Exit)."
    )
    window: int = 22
    multiplier: float = 3.0

    # the average true range needs a Wilder warm up too
    @property
    def warmupBars(self) -> int:
        return max(self.inner().warmupBars, wilderWarmup(self.window))

    # the window must be at least 2 and the multiplier above 0
    def check(self) -> None:
        super().check()
        if self.window < 2 or not self.multiplier > 0:
            raise SettingsError(
                f"chandelier-exit needs window >= 2 and multiplier > 0, but they are "
                f"{self.window} and {self.multiplier}."
            )

    # the exit level of every bar
    def extras(self, bars: Bars) -> tuple[Floats, ...]:
        reach = self.multiplier * atr(bars.highs, bars.lows, bars.closes, self.window)
        return (highest(bars.highs, self.window) - reach,)

    # the close is under the exit level
    def stopped(self, t: int, state: GuardState, bars: Bars, extras: tuple[Floats, ...]) -> bool:
        return bool(bars.closes[t] < extras[0][t])


# sell when the trade has made a set share
@dataclass(frozen=True)
class ProfitTarget(Overlay):
    description: ClassVar[str] = (
        "Follows the inner strategy but sells when the close is a set share above the entry "
        "price, then waits for a fresh entry."
    )
    percent: float = 0.2

    # the share must be above 0
    def check(self) -> None:
        super().check()
        if not self.percent > 0:
            raise SettingsError(f"profit-target needs percent > 0, but percent is {self.percent}.")

    # the close is over the entry price plus the share
    def stopped(self, t: int, state: GuardState, bars: Bars, extras: tuple[Floats, ...]) -> bool:
        return bool(bars.closes[t] > state.entryPrice * (1 + self.percent))


# sell after a set number of bars in the trade
@dataclass(frozen=True)
class TimeExit(Overlay):
    description: ClassVar[str] = (
        "Follows the inner strategy but sells after a set number of bars in the trade, then "
        "waits for a fresh entry."
    )
    holdBars: int = 20

    # at least one bar
    def check(self) -> None:
        super().check()
        if self.holdBars < 1:
            raise SettingsError(f"time-exit needs holdBars >= 1, but holdBars is {self.holdBars}.")

    # the trade has lasted long enough
    def stopped(self, t: int, state: GuardState, bars: Bars, extras: tuple[Floats, ...]) -> bool:
        return t - state.entryBar + 1 >= self.holdBars


# trade every decision of the inner strategy some bars later
@dataclass(frozen=True)
class Delay(Overlay):
    description: ClassVar[str] = (
        "Follows the inner strategy but acts on each decision a set number of bars later. "
        "If the result falls apart with a one or two bar delay, the edge was fragile."
    )
    bars: int = 1

    # the inner strategy plus the delay
    @property
    def warmupBars(self) -> int:
        return self.inner().warmupBars + self.bars

    # at least one bar
    def check(self) -> None:
        super().check()
        if self.bars < 1:
            raise SettingsError(f"delay needs bars >= 1, but bars is {self.bars}.")

    # the inner path moved later
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        return finish(earlier(self.inner().targets(frame, start), self.bars), start)


# the equity of following a path without costs, one bar after each decision
def paperEquity(closes: Floats, wanted: Floats) -> Floats:
    previous = earlier(closes, 1)
    change = np.where(np.isnan(previous), 0.0, closes / previous - 1)
    held = np.where(np.isnan(earlier(wanted, 1)), 0.0, earlier(wanted, 1))
    return np.cumprod(1 + held * change)


# trade the inner strategy only while its own paper equity is above its average
@dataclass(frozen=True)
class EquityCurveFilter(Overlay):
    description: ClassVar[str] = (
        "Follows the inner strategy only while the inner strategy's own paper equity is above "
        "its moving average, and stays in cash while the strategy is doing badly."
    )
    window: int = 50

    # the average of the paper equity needs a window after the inner warm up
    @property
    def warmupBars(self) -> int:
        return self.inner().warmupBars + self.window

    # the window must be at least 2
    def check(self) -> None:
        super().check()
        if self.window < 2:
            raise SettingsError(
                f"equity-curve-filter needs window >= 2, but window is {self.window}."
            )

    # the inner path where its paper equity is above its average
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        wanted = self.inner().targets(frame, start)
        equity = paperEquity(column(frame, "close"), wanted)
        return finish(np.where(equity > sma(equity, self.window), wanted, 0.0), start)


# go to cash after the inner strategy's paper equity falls too far from its peak
@dataclass(frozen=True)
class DrawdownBrake(Overlay):
    description: ClassVar[str] = (
        "Follows the inner strategy but goes to cash when its paper equity falls a set share "
        "from its peak, and comes back when half of the fall has been regained."
    )
    fall: float = 0.15

    # the fall must be from 0 to 1
    def check(self) -> None:
        super().check()
        if not 0 < self.fall < 1:
            raise SettingsError(f"drawdown-brake needs 0 < fall < 1, but fall is {self.fall}.")

    # the inner path, switched off while the brake is on
    def targets(self, frame: pd.DataFrame, start: int) -> Floats:
        wanted = self.inner().targets(frame, start)
        equity = paperEquity(column(frame, "close"), wanted)
        peak = np.maximum.accumulate(equity)
        depth = 1 - equity / peak
        braked = False
        path = np.zeros(len(wanted))
        for t in range(start, len(wanted)):
            braked = depth[t] > self.fall or (braked and depth[t] > self.fall / 2)
            path[t] = 0.0 if braked else wanted[t]
        return finish(path, start)

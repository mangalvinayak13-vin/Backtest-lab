import numpy as np

from backtestlab.indicators import Flags, Floats, earlier


# hold from an entry until an exit, flat before start, and the exit wins when both fall on one bar
def latch(entries: Flags, exits: Flags, start: int) -> Floats:
    places = np.arange(len(entries))
    allowed = places >= start
    lastEntry = np.maximum.accumulate(np.where(entries & allowed, places, -1))
    lastExit = np.maximum.accumulate(np.where(exits & allowed, places, -1))
    return (lastEntry > lastExit).astype(np.float64)


# true on the bar where the fast line moves from at or below the slow line to above it
def crossedAbove(fast: Floats, slow: Floats) -> Flags:
    return (fast > slow) & (earlier(fast, 1) <= earlier(slow, 1))


# true on the bar where the fast line moves from at or above the slow line to below it
def crossedBelow(fast: Floats, slow: Floats) -> Flags:
    return (fast < slow) & (earlier(fast, 1) >= earlier(slow, 1))


# how many bars in a row, ending on each bar, the flag has been true
def runLength(flags: Flags) -> Floats:
    places = np.arange(len(flags))
    lastBreak = np.maximum.accumulate(np.where(~flags, places, -1))
    return (places - lastBreak).astype(np.float64)


# true on the bars where the flag was true at some point in the last bars, today included
def withinBars(flags: Flags, bars: int) -> Flags:
    places = np.arange(len(flags))
    lastTrue = np.maximum.accumulate(np.where(flags, places, -bars - 1))
    return (places - lastTrue) < bars

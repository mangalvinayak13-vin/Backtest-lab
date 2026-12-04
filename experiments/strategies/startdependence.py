import sys
from pathlib import Path

import numpy as np
import pandas as pd

from backtestlab.csvsource import loadCsv
from backtestlab.strategylist import NEWSTRATEGIES

PATHDEPENDENT = ("supertrend", "parabolic-sar", "kaufman-trend", "ewmac", "ema-crossover")
SHIFTS = (20, 60, 120, 250)
FILES = ("tcs2008", "reliance2008", "hdfcbank2008", "nifty502008")


# how often the path agrees after a shifted start, once the shifted run is settle bars old
def agreement(name: str, frame: pd.DataFrame, shift: int, settle: int) -> float:
    strategy = NEWSTRATEGIES[name]()
    full = strategy.targets(frame, 0)
    late = strategy.targets(frame.iloc[shift:], 0)
    return float(np.mean(np.abs(full[shift + settle :] - late[settle:]) < 1e-9))


# write a table of how much each path depends on where the data starts
def main() -> int:
    folder, out = Path(sys.argv[1]), Path(sys.argv[2])
    lines = [
        "| Strategy | Start moved by | Agreement after 50 bars | After 150 bars | After 400 bars |",
        "|---|---|---|---|---|",
    ]
    for name in PATHDEPENDENT:
        for shift in SHIFTS:
            values = []
            for stem in FILES:
                frame = loadCsv(folder / f"{stem}.csv").frame
                values.append([agreement(name, frame, shift, settle) for settle in (50, 150, 400)])
            mean = np.mean(values, axis=0)
            lines.append(
                f"| {name} | {shift} bars | {mean[0]:.3f} | {mean[1]:.3f} | {mean[2]:.3f} |"
            )
    with out.open("w", encoding="utf-8") as file:
        file.write("\n".join(lines) + "\n")
    return 0


sys.exit(main())

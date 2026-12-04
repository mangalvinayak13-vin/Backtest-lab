# More strategies: start here

The project now has 50 strategies besides buy and hold and the moving average crossover, plus 2 that read a second price series such as the NIFTY 50. The full list with settings and sources is in `STRATEGIES.md`. Every one of them runs with the normal `backtestlab run` command.

## Where things are

- `src/backtestlab/indicators.py`, `signals.py` and `vectorstrategy.py`: the indicator functions, the entry and exit latch, and the base class every new strategy uses.
- One module per family in `src/backtestlab/`: `trendrules.py`, `reversion.py`, `breakouts.py`, `volumerules.py`, `exposure.py`, `seasonal.py`, `baselines.py`, `combine.py`, `stops.py`, `turtle.py` and `extras.py`.
- `strategylist.py` lists them by command name. `strategies.py` adds them to `REGISTRY`.
- `vectordriver.py`: a fast version of the engine loop that gives exactly the same trades as `engine.py`. `runBacktest` and the cost sensitivity use it for the new strategies.
- `walkforward.py`, `grid.py` and `objectives.py`: walk forward testing. `luckcheck.py` ranks a strategy against random entry. `secondseries.py` holds the strategies that read an index.
- `tests/`: `testnewstrategies.py`, `testindicators.py`, `testextras.py`, `testnewcommand.py`, `testwalkforward.py`, `testsecondseries.py` and `vectorhelpers.py`.
- This folder: the study scripts (`study.py`, `studyindex.py`, `winners.py`, `startdependence.py`, `walkforwardcli.py`, `luckcli.py`, `listing.py`), the results in `results/`, the prompt in `prompts/find-more-strategies.md`, `FINDINGS.md` and `STRATEGIES.md`.

## Try it

Run these from the `Backtestlab` folder, with the project's virtual environment.

```
.venv/bin/backtestlab strategies
.venv/bin/backtestlab run --csv data/sampleprices.csv --strategy rsi2 --output report.html
.venv/bin/backtestlab run --csv data/sampleprices.csv --strategy stop-loss --param innerName=ma-crossover --param innerParams=shortWindow=20,longWindow=100 --param percent=0.1
.venv/bin/python experiments/strategies/walkforwardcli.py csv=experiments/crossover/prices/tcs2008.csv strategy=ma-crossover grid=shortWindow=20/50/100 grid=longWindow=100/150/200 train=750 test=250 preset=india
.venv/bin/python experiments/strategies/study.py experiments/crossover/prices experiments/strategies/results
.venv/bin/python scripts/check.py
```

Every day count is a setting. For example `--param window=30` changes the window of `price-above-ma`.

## How the strategies fit the engine

- A strategy still decides at the close of day t and trades at the open of day t+1.
- Every new strategy works out its targets for all bars in one go, using only each bar and the bars before it. A test checks this by cutting the data short and comparing, and a deliberately cheating strategy is caught by the same test.
- Buy and sell rules (RSI below 30, Turtle breakouts and so on) need to know whether they are in a trade. Each one works that out from prices alone and starts flat on the first day of the test window.
- Stops, targets and time exits are overlays that wrap any strategy by its command name. They are close based: the check happens at the close and the sale happens at the next open, so a gap can go past the stop.

## Still to do

1. Sources and default settings are from memory and need checking against the originals. `FINDINGS.md` lists the ones I am least sure of.
2. The notes file about the project's scope still lists more strategies, walk forward testing and the vector path as "not in version 1". It needs updating by me.

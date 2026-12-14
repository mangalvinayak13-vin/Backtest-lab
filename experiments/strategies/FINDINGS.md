# Findings

## What was built

50 strategies in the registry and 2 more that need a second price series, all passing the same tests: the registry wide tests (no look ahead, targets from 0 to 1, no missing numbers, an exact match with the package engine, a description, clear errors for bad settings), plus hand worked tests for the indicators. Ruff and mypy in strict mode and the whole test suite (644 tests) pass.

| Group | Strategies |
|---|---|
| Trend | ema-crossover, price-above-ma, trend-ensemble, macd, momentum, adx-trend, ichimoku, supertrend, parabolic-sar, kaufman-trend, aroon-trend, vortex-trend, trix-trend, ewmac, faber-timing |
| Breakouts | donchian-breakout, keltner-breakout, bollinger-squeeze, volume-breakout, breakout-ensemble, turtle |
| Reversion | rsi-reversion, rsi2, cumulative-rsi, double-sevens, bollinger-reversion, stochastic-reversion, cci-reversion, ibs-reversion, losing-streak, mfi-reversion, elder-ray |
| Volume | obv-trend, cmf-trend (and mfi-reversion, volume-breakout above) |
| Sizing and filters | volatility-target, volatility-filter, atr-sizing |
| Calendar and controls | seasonal-months, weekday-effect, random-entry, signals-file |
| Stops and overlays | stop-loss, atr-stop, trailing-stop, chandelier-exit, profit-target, time-exit, equity-curve-filter, drawdown-brake, delay |

AllOf, AnyOf, Average and Scaled in `combine.py` join any strategies in Python.

## How I know the numbers are right

- The fast driver and the package engine give identical equity and identical fills for every strategy (a test runs both on random prices).
- Buy and hold of TCS from 2018 to 2024 through the driver gives 253.686% total, 19.78% a year, a Sharpe ratio of 0.88 and a worst fall of 27.07% on 1,727 bars. Your crossover experiment, run through the real `runBacktest`, gives exactly the same figures.
- The relative strength index matches the well known textbook example to within 0.1 and a slow loop exactly. The average directional index is checked against Wilder's own sum method, and the Parabolic Stop And Reverse against a hand worked example.
- The Supertrend, Parabolic Stop And Reverse and Kaufman paths give the same targets within 50 bars when the data starts 20 to 250 bars later (`results/startdependence.md`). Computing them from the whole history is safe.

## The study

Every strategy with its starting settings, on your saved NSE price files (TCS, Reliance, HDFC Bank, the NIFTY 50 index for 2008 to 2017 and 2018 to 2024, and YES Bank for 2018 to 2024), with the india preset. That is 9 tests per strategy and 441 runs (49 strategies, without signals-file). The full table is `results/study.csv` and the summary is `results/study-summary.md`.

What it shows:

- Holding won almost every test. Across 9 tests, nearly every strategy beat holding on total return once, and it was always YES Bank, a stock that fell 93.5%. Strategies that were out of the market for part of that fall did better than holding. 47 of 49 beat it there. On the other 8 tests only 2 runs out of 392 beat holding (random-entry and vortex-trend on Reliance, 2008 to 2017). The random baseline got one of them, which says that win is luck.
- For most strategies the median gap to holding was 5 to 15 percentage points a year (weekday-effect, which trades constantly, lost 33). The smallest gaps were faber-timing, volatility-target, aroon-trend, ichimoku and supertrend, mostly because they were invested most of the time.
- A shallower worst fall was common (often 8 of 9), but much of it is simply less time in the market. A fall that is shallower because the strategy was in cash is not skill.
- Sharpe ratio above holding was rare: no strategy beat holding on Sharpe in more than 2 of the 9 tests.
- Costs were real: the median strategy paid about ₹12,600 on ₹1,00,000 over the test.

This matches your crossover experiment: simple timing rules on a rising market give up return. None of these results justify a conclusion. Each is one run of the textbook settings per test, 49 strategies were tried, and a few will look good by luck.

Things I found while running it:

- NIFTYBEES has a one day price error on 2019-12-19 (the close goes from 129.25 to 13.02 and back two days later). Mean reversion rules bought that fake crash and showed gains of up to 1,000%. I left that file out, as your crossover experiment did, and used the index instead.
- volatility-target and atr-sizing never go fully to cash, so their "trades" count is 0. They change size instead.
- The NIFTY 50 index file for 2008 has only about 70 bars before 2008, so long warm-ups start later there. The table shows each run's first date.

## Walk forward testing

`walkforward.py` (with `grid.py`, `objectives.py` and the `backtestlab walkforward` command) does what Part 2 of the plan describes, on top of the fast driver and without any engine change.

```
.venv/bin/backtestlab walkforward --csv experiments/crossover/prices/tcs2008.csv --strategy ma-crossover --grid shortWindow=20/50/100 --grid longWindow=100/150/200 --train 750 --test 250 --preset india
```

- Each fold trains on a stretch of bars, scores every setting of the grid on it only, picks one (`--pick best` or `--pick plateau`, which scores a setting by the average of its neighbours), and trades the next stretch. Options: `--objective sharpe|calmar|annualised|total`, `--anchored`, `--holdout 250`, `--out file.md`.
- The test stretches are joined into one path of targets and run through the engine once, so costs and slippage are real and a position carries across a fold boundary. Buy and sell rules start flat at the start of each test stretch.
- The report shows each fold, the stitched unseen result next to holding, the walk forward efficiency, the number of settings tried and plain warnings.
- Tests check the folds, the picking rules, that a fold's choice does not change when prices after its training end are changed, and that one setting over one fold equals a plain run.
- Two examples are in `results/`. On TCS, 2006 to 2017, the 20/50/100 by 100/150/200 crossover grid gave 15.4% a year unseen against 18.8% for holding, with efficiency 0.47. On HDFC Bank, Donchian breakouts gave 10.4% a year against 24.4%. Both say what your crossover experiment said: choosing settings from the past did not beat holding.
- Not built yet: an embargo between training and test, the deflated Sharpe ratio, combinatorial cross validation and the delay test.

## Luck checks

- `delay` is the delay test from the plan: it wraps any strategy and acts on each decision one or more bars later (`--strategy delay --param innerName=rsi2 --param bars=2`). If a result collapses with a one or two bar delay, it was fragile.
- `luckcheck.py` and `luckcli.py` rank a strategy against random entry that is invested for the same share of time (200 seeds): `python experiments/strategies/luckcli.py csv=... strategy=supertrend preset=india start=2008-01-01 end=2017-12-31`.
- Example, TCS 2008 to 2017, textbook settings, one run each: price-above-ma beat 48% of the random runs, supertrend 18%, rsi2 68%, turtle 1% and faber-timing 90%. TCS was a steady riser in that period, so what these ranks mostly show is how much of the time each rule stayed invested. One stock and one period prove nothing about a rule. The Turtle loses here because long only 20 day breakouts on a drifting stock keep failing (51 trades, most of them small losses), not because of a fault in the code. I checked its trades one by one.

## Strategies that use a second price series

`secondseries.py` adds two: `index-regime` (follow another strategy only while the NIFTY 50 is above its 200 day average) and `relative-strength` (invested while the asset divided by the index is above its own average). `withIndex(prices, indexPrices)` adds the index close as a column, which the engine passes to every strategy anyway, so no engine change is needed. They work from Python and from `studyindex.py`, not from the command line.

On 2018 to 2024 (`results/studyindex.csv`), `index-regime` on holding earned less than holding on TCS, Reliance and HDFC Bank and less of a fall on Reliance and HDFC Bank, and did better than holding on YES Bank. `relative-strength` was worse than holding on all four. The 2008 to 2017 runs are not comparable: the NIFTY file starts in September 2007, so the filter sat in cash until its average existed, which avoided part of the early 2008 fall by accident. `withIndex` now adds a data note when that happens.

## What I am unsure about

- Sources and settings are from memory. I searched the web for three of them. Faber's rule (10 month average, month end) is confirmed. The cumulative RSI levels (2 days, 35 and 65) come from a secondary source. Carver's forecast scalars in `ewmac` are now checked: 5.3 for speed 8 and 2.65 for speed 32 are in his own example configuration, and the other four (10.6, 7.5, 3.75, 1.87) match his book table as another repository reports it. I did not find his book table itself. The other strategies were not checked against their originals, but I reread every default against what I know of the sources and found none that looked wrong.
- Stops are close based and use the open of the entry day as the entry price (no slippage), so they can be a little off from what the engine paid. If an order is skipped for cost or lack of cash, the real holding differs from the one the stop assumes.
- seasonal-months and faber-timing act one trading day late, because the data only shows a new month on its first day.
- The Turtle is simplified: no System 1 skip rule, entries at the close, and the total is capped at all of the money.
- stop-loss, trailing-stop and the others wait for a fresh entry from the inner strategy after a stop. A rule that stays "on" for months (such as buy and hold) is never re-entered.
- On the normal command, a buy and sell rule starts flat at the end of the warm-up, not on the first test day. Use the fast driver when exact starts matter.

## Left out, and why

- Needs a trading calendar or intraday data: turn of the month, pre holiday, expiry week, opening range, VWAP, narrow range breakouts that fill inside the day.
- Needs many assets: cross sectional momentum, dual momentum, sector rotation, risk parity, rebalancing, pairs.
- Needs cash flows: the systematic investment plan with extended internal rate of return.
- Repaints: ZigZag, Fibonacci levels, Elliott waves, harmonic patterns.
- Not built because the rule is too loose to test fairly: Williams VIX Fix, Hull moving average crossover, candlestick patterns without a trend filter. The Coppock curve is a monthly rule and needs monthly data.

## Choosing your own days

Every day count in every strategy is a setting, for example `--param window=30`. In `ewmac` the fast and slow days can both be chosen (`slow=0` means 4 times fast). Speeds outside Carver's table of scalars (2, 4, 8, 16, 32, 64) use a scalar estimated by a straight line on a log scale between his values, or you can give your own with `scalar=`. That estimate is my choice, not Carver's.

# Walk forward: donchian-breakout

Objective sharpe, picked by plateau. Settings tried in total: 72.

| Fold | Test from | Test to | Chosen settings | Train score | Test | Hold |
|---|---|---|---|---|---|---|
| 1 | 2009-11-12 | 2010-11-11 | entryWindow=20, exitWindow=10 | 0.62 | 3.4% | 38.6% |
| 2 | 2010-11-12 | 2011-11-17 | entryWindow=100, exitWindow=10 | 0.49 | -2.4% | -0.3% |
| 3 | 2011-11-18 | 2012-11-22 | entryWindow=20, exitWindow=50 | 0.79 | 48.9% | 47.6% |
| 4 | 2012-11-23 | 2013-11-27 | entryWindow=20, exitWindow=50 | 0.79 | -16.0% | -2.3% |
| 5 | 2013-11-28 | 2014-12-05 | entryWindow=100, exitWindow=10 | 0.43 | 13.8% | 44.8% |
| 6 | 2014-12-08 | 2015-12-11 | entryWindow=20, exitWindow=50 | 0.97 | -5.6% | 13.7% |
| 7 | 2015-12-14 | 2016-12-19 | entryWindow=100, exitWindow=10 | 0.38 | 7.0% | 12.4% |
| 8 | 2016-12-20 | 2017-12-19 | entryWindow=20, exitWindow=20 | 0.98 | 55.4% | 59.8% |

| | Unseen stretches stitched | Holding |
|---|---|---|
| Total return | 123.4% | 485.3% |
| Yearly return | 10.4% | 24.4% |
| Worst fall | -26.5% | -21.9% |
| Sharpe ratio | 0.74 | 1.14 |

Walk forward efficiency (unseen yearly return divided by the average yearly return in training): 0.87

Warning: The unseen result earned less than simply holding over the same dates.

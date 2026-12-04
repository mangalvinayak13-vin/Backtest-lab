# Walk forward: ma-crossover

Objective sharpe, picked by plateau. Settings tried in total: 63.

| Fold | Test from | Test to | Chosen settings | Train score | Test | Hold |
|---|---|---|---|---|---|---|
| 1 | 2010-04-12 | 2011-04-05 | shortWindow=20, longWindow=200 | 1.31 | 58.3% | 58.3% |
| 2 | 2011-04-06 | 2012-04-12 | shortWindow=100, longWindow=150 | 1.83 | -8.8% | -6.0% |
| 3 | 2012-04-13 | 2013-04-16 | shortWindow=20, longWindow=200 | 1.56 | 41.7% | 41.7% |
| 4 | 2013-04-17 | 2014-04-23 | shortWindow=100, longWindow=200 | 0.80 | 50.5% | 50.5% |
| 5 | 2014-04-24 | 2015-05-05 | shortWindow=100, longWindow=150 | 0.93 | 21.7% | 16.3% |
| 6 | 2015-05-06 | 2016-05-10 | shortWindow=100, longWindow=200 | 1.34 | -8.6% | 3.8% |
| 7 | 2016-05-11 | 2017-05-15 | shortWindow=100, longWindow=200 | 0.81 | -14.5% | -4.6% |

| | Unseen stretches stitched | Holding |
|---|---|---|
| Total return | 176.6% | 238.7% |
| Yearly return | 15.4% | 18.8% |
| Worst fall | -31.4% | -25.2% |
| Sharpe ratio | 0.75 | 0.82 |

Walk forward efficiency (unseen yearly return divided by the average yearly return in training): 0.47

Warning: The unseen result earned less than simply holding over the same dates.
Warning: Walk forward efficiency is below 0.5, a common sign of overfitting.

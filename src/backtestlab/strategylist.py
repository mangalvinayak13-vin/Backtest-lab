from typing import Any

from backtestlab.baselines import HoldEverything, RandomEntry, SignalsFile, SimpleCrossover
from backtestlab.breakouts import BollingerSqueeze, DonchianBreakout, KeltnerBreakout
from backtestlab.exposure import ATRSizing, VolatilityFilter, VolatilityTarget
from backtestlab.extras import (
    AroonTrend,
    BreakoutEnsemble,
    CumulativeRSI,
    ElderRay,
    EwmacTrend,
    FaberTiming,
    KaufmanTrend,
    TrixTrend,
    VortexTrend,
)
from backtestlab.innerlookup import VECTORREGISTRY
from backtestlab.reversion import (
    BollingerReversion,
    CCIReversion,
    ConnorsRSI2,
    DoubleSevens,
    IBSReversion,
    LosingStreak,
    RSIReversion,
    StochasticReversion,
)
from backtestlab.seasonal import SeasonalMonths, WeekdayEffect
from backtestlab.stops import (
    ATRStop,
    ChandelierExit,
    Delay,
    DrawdownBrake,
    EquityCurveFilter,
    ProfitTarget,
    StopLoss,
    TimeExit,
    TrailingStop,
)
from backtestlab.trendrules import (
    ADXTrend,
    EmaCrossover,
    IchimokuCloud,
    MACDTrend,
    ParabolicSAR,
    PriceAboveMovingAverage,
    Supertrend,
    TimeSeriesMomentum,
    TrendEnsemble,
)
from backtestlab.turtle import Turtle
from backtestlab.volumerules import CMFTrend, MFIReversion, OBVTrend, VolumeBreakout

NEWSTRATEGIES: dict[str, Any] = {
    "ema-crossover": EmaCrossover,
    "price-above-ma": PriceAboveMovingAverage,
    "trend-ensemble": TrendEnsemble,
    "macd": MACDTrend,
    "momentum": TimeSeriesMomentum,
    "adx-trend": ADXTrend,
    "ichimoku": IchimokuCloud,
    "supertrend": Supertrend,
    "parabolic-sar": ParabolicSAR,
    "obv-trend": OBVTrend,
    "cmf-trend": CMFTrend,
    "volatility-target": VolatilityTarget,
    "volatility-filter": VolatilityFilter,
    "atr-sizing": ATRSizing,
    "seasonal-months": SeasonalMonths,
    "weekday-effect": WeekdayEffect,
    "random-entry": RandomEntry,
    "signals-file": SignalsFile,
    "donchian-breakout": DonchianBreakout,
    "keltner-breakout": KeltnerBreakout,
    "bollinger-squeeze": BollingerSqueeze,
    "volume-breakout": VolumeBreakout,
    "rsi-reversion": RSIReversion,
    "rsi2": ConnorsRSI2,
    "double-sevens": DoubleSevens,
    "bollinger-reversion": BollingerReversion,
    "stochastic-reversion": StochasticReversion,
    "cci-reversion": CCIReversion,
    "ibs-reversion": IBSReversion,
    "losing-streak": LosingStreak,
    "mfi-reversion": MFIReversion,
    "turtle": Turtle,
    "cumulative-rsi": CumulativeRSI,
    "faber-timing": FaberTiming,
    "kaufman-trend": KaufmanTrend,
    "aroon-trend": AroonTrend,
    "vortex-trend": VortexTrend,
    "trix-trend": TrixTrend,
    "breakout-ensemble": BreakoutEnsemble,
    "ewmac": EwmacTrend,
    "elder-ray": ElderRay,
    "stop-loss": StopLoss,
    "atr-stop": ATRStop,
    "trailing-stop": TrailingStop,
    "chandelier-exit": ChandelierExit,
    "profit-target": ProfitTarget,
    "time-exit": TimeExit,
    "equity-curve-filter": EquityCurveFilter,
    "drawdown-brake": DrawdownBrake,
    "delay": Delay,
}

# the two package strategies, written the vector way so they can sit inside the overlays
INNERONLY: dict[str, Any] = {"buy-and-hold": HoldEverything, "ma-crossover": SimpleCrossover}

ALLSTRATEGIES: dict[str, Any] = {**INNERONLY, **NEWSTRATEGIES}


# make every strategy known by name to the overlays, which wrap another strategy by its name
def fillLookup() -> None:
    VECTORREGISTRY.update(INNERONLY)
    VECTORREGISTRY.update(NEWSTRATEGIES)


fillLookup()

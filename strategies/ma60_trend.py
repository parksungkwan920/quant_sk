"""60일선 추세추종 전략.

60일선(중기 추세선) 위에 있고 60일선이 상승 중인 종목만 동일가중 보유한다.
'차트분석 시 60일선 중시' 원칙을 그대로 매매규칙으로 옮긴 전략.
"""
from __future__ import annotations

import pandas as pd

from .base import Strategy
from engine.indicators import ma60_regime, MA60


class Ma60TrendStrategy(Strategy):
    """60일선 위 + 60일선 상승 종목 동일가중.

    Parameters
    ----------
    window : int
        기준 이동평균 기간 (기본 60)
    slope_lookback : int
        60일선 기울기 측정 기간 (기본 5일)
    require_rising : bool
        60일선 상승 조건 요구 여부 (기본 True)
    """

    def __init__(self, window: int = MA60, slope_lookback: int = 5, require_rising: bool = True):
        self.window = window
        self.slope_lookback = slope_lookback
        self.require_rising = require_rising
        self.name = f"MA{window}_Trend"

    def generate_weights(self, prices: pd.DataFrame) -> pd.DataFrame:
        regime = ma60_regime(prices, self.window, self.slope_lookback, self.require_rising)
        active = regime.sum(axis=1)
        weights = regime.div(active.where(active > 0, 1.0), axis=0).fillna(0.0)
        return weights

"""이동평균 교차 전략 (샘플).

단기 이동평균이 장기 이동평균 위에 있으면 매수 보유, 아니면 현금.
여러 종목이면 매수 신호가 켜진 종목에 동일가중 분산한다.
"""
from __future__ import annotations

import pandas as pd

from .base import Strategy


class SmaCrossStrategy(Strategy):
    """단순 이동평균 골든/데드 크로스.

    Parameters
    ----------
    fast : int
        단기 이동평균 기간 (기본 20일)
    slow : int
        장기 이동평균 기간 (기본 60일)
    """

    def __init__(self, fast: int = 20, slow: int = 60):
        if fast >= slow:
            raise ValueError("fast는 slow보다 작아야 합니다")
        self.fast = fast
        self.slow = slow
        self.name = f"SMA_{fast}_{slow}"

    def generate_weights(self, prices: pd.DataFrame) -> pd.DataFrame:
        fast_ma = prices.rolling(self.fast).mean()
        slow_ma = prices.rolling(self.slow).mean()

        # 매수 신호: 단기 > 장기 (1 또는 0)
        signal = (fast_ma > slow_ma).astype(float)

        # 신호가 켜진 종목끼리 동일가중 (당일 매수 종목 수로 정규화)
        active_count = signal.sum(axis=1)
        weights = signal.div(active_count, axis=0).fillna(0.0)
        return weights

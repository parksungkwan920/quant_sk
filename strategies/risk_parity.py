"""리스크 패리티 전략 (역변동성 가중).

각 종목의 변동성에 반비례해 비중을 배분한다. 변동성이 큰 종목은 적게,
작은 종목은 많이 담아 각 종목의 위험 기여도를 균등화하는 단순화 버전.
항상 풀투자(가중치 합=1)이며 주기적으로 리밸런싱한다.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .base import Strategy


class RiskParityStrategy(Strategy):
    """역변동성 가중 (Inverse-Volatility / 단순 리스크 패리티).

    Parameters
    ----------
    window : int
        변동성 측정 기간 (기본 60일)
    rebalance : int
        리밸런싱 주기 (거래일, 기본 20일)
    """

    def __init__(self, window: int = 60, rebalance: int = 20):
        self.window = window
        self.rebalance = rebalance
        self.name = f"RiskParity_{window}"

    def generate_weights(self, prices: pd.DataFrame) -> pd.DataFrame:
        returns = prices.pct_change()
        vol = returns.rolling(self.window).std(ddof=0)

        # 역변동성 가중: 1/vol 을 정규화
        inv_vol = 1.0 / vol.replace(0.0, np.nan)
        weights = inv_vol.div(inv_vol.sum(axis=1), axis=0).fillna(0.0)

        # 리밸런싱 주기 적용
        mask = pd.Series(False, index=weights.index)
        mask.iloc[:: self.rebalance] = True
        weights = weights.where(mask).ffill().fillna(0.0)
        return weights

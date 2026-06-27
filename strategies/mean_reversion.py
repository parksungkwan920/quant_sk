"""평균회귀 전략 (Mean Reversion).

이동평균 대비 과도하게 하락한(z-score가 낮은) 종목을 매수한다.
'가격은 평균으로 회귀한다'는 가정. 단기 역추세 베팅.
"""
from __future__ import annotations

import pandas as pd

from .base import Strategy


class MeanReversionStrategy(Strategy):
    """이동평균 z-score 기반 평균회귀.

    Parameters
    ----------
    window : int
        이동평균/표준편차 측정 기간 (기본 20일)
    entry_z : float
        매수 진입 임계 z-score (기본 -1.0, 이보다 낮으면 과매도로 판단)
    """

    def __init__(self, window: int = 20, entry_z: float = -1.0):
        self.window = window
        self.entry_z = entry_z
        self.name = f"MeanRev_{window}_z{entry_z}"

    def generate_weights(self, prices: pd.DataFrame) -> pd.DataFrame:
        ma = prices.rolling(self.window).mean()
        std = prices.rolling(self.window).std(ddof=0)
        zscore = (prices - ma) / std

        # z-score가 임계 이하인 과매도 종목 매수
        signal = (zscore <= self.entry_z).astype(float)
        weights = signal.div(signal.sum(axis=1), axis=0).fillna(0.0)
        return weights

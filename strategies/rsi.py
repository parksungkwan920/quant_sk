"""RSI 전략 (상대강도지수, Relative Strength Index).

RSI는 일정 기간 상승폭/하락폭의 비율로 과매수·과매도를 측정하는 0~100 지표.
- RSI <= oversold (예: 30): 과매도 → 매수 진입
- RSI >= overbought (예: 70): 과매수 → 청산(현금)

진입/청산 사이에는 포지션을 유지(hysteresis)해 잦은 매매를 줄인다.
"""
from __future__ import annotations

import pandas as pd

from .base import Strategy


def compute_rsi(prices: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    """Wilder 방식 RSI 계산. prices와 동일 형태의 RSI(0~100) 반환.

    Wilder smoothing = 지수이동평균(alpha=1/period). 표준 RSI 정의.
    """
    delta = prices.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)

    # Wilder 평활 (EMA, com=period-1 == alpha=1/period)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()

    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    # avg_loss=0(연속 상승)이면 rs=inf → rsi=100
    rsi = rsi.where(avg_loss != 0, 100.0)
    return rsi


class RsiStrategy(Strategy):
    """RSI 과매도 매수 / 과매수 청산 (히스테리시스 포지션 유지).

    Parameters
    ----------
    period : int
        RSI 기간 (기본 14)
    oversold : float
        매수 진입 기준 (기본 30)
    overbought : float
        청산 기준 (기본 70)
    """

    def __init__(self, period: int = 14, oversold: float = 30.0, overbought: float = 70.0):
        if not (0 < oversold < overbought < 100):
            raise ValueError("0 < oversold < overbought < 100 이어야 합니다")
        self.period = period
        self.oversold = oversold
        self.overbought = overbought
        self.name = f"RSI_{period}_{int(oversold)}_{int(overbought)}"

    def generate_weights(self, prices: pd.DataFrame) -> pd.DataFrame:
        rsi = compute_rsi(prices, self.period)

        # 포지션 상태 생성: oversold 이하면 진입(1), overbought 이상이면 청산(0),
        # 그 사이는 직전 상태 유지.
        # raw: 진입=1, 청산=0, 중간=NaN → ffill
        raw = pd.DataFrame(float("nan"), index=rsi.index, columns=rsi.columns)
        raw = raw.mask(rsi <= self.oversold, 1.0)
        raw = raw.mask(rsi >= self.overbought, 0.0)
        position = raw.ffill().fillna(0.0)

        # 보유 종목끼리 동일가중 분산
        active = position.sum(axis=1)
        weights = position.div(active, axis=0).fillna(0.0)
        return weights

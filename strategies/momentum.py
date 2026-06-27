"""횡단면 모멘텀 전략 (Cross-sectional Momentum).

과거 일정 기간 수익률이 높은 상위 N개 종목에 동일가중 투자한다.
'추세는 지속된다'는 모멘텀 효과에 베팅. 월말 등 주기적 리밸런싱 가정.
"""
from __future__ import annotations

import pandas as pd

from .base import Strategy


class MomentumStrategy(Strategy):
    """횡단면 모멘텀.

    Parameters
    ----------
    lookback : int
        모멘텀 측정 기간 (기본 120거래일 ≈ 6개월)
    top_n : int
        보유할 상위 종목 수 (기본 3)
    skip : int
        최근 구간 제외 일수 (기본 20일, 단기 반전효과 회피)
    rebalance : int
        리밸런싱 주기 (거래일, 기본 20일 ≈ 월 1회)
    """

    def __init__(
        self,
        lookback: int = 120,
        top_n: int = 3,
        skip: int = 20,
        rebalance: int = 20,
    ):
        self.lookback = lookback
        self.top_n = top_n
        self.skip = skip
        self.rebalance = rebalance
        self.name = f"Momentum_{lookback}_top{top_n}"

    def generate_weights(self, prices: pd.DataFrame) -> pd.DataFrame:
        # 최근 skip일을 제외한 모멘텀: (t-skip) 시점 대비 (t-skip-lookback) 수익률
        shifted = prices.shift(self.skip)
        momentum = shifted.pct_change(self.lookback)

        # 매 시점 상위 N개 종목 선택
        rank = momentum.rank(axis=1, ascending=False)
        signal = (rank <= self.top_n).astype(float)
        weights = signal.div(signal.sum(axis=1), axis=0).fillna(0.0)

        # 리밸런싱 주기 적용: rebalance일마다만 가중치 갱신, 사이엔 직전값 유지
        mask = pd.Series(False, index=weights.index)
        mask.iloc[:: self.rebalance] = True
        weights = weights.where(mask).ffill().fillna(0.0)
        return weights

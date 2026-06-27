"""벡터화 백테스트 엔진.

목표가중치(target weight) 기반으로 다종목 포트폴리오를 시뮬레이션한다.

핵심 원칙
- 룩어헤드 차단: 전략이 t일 종가로 산출한 목표가중치는 t+1일부터 적용된다
  (엔진 내부에서 weights를 1일 shift). 즉 t일 수익률에는 t-1일에 결정된
  포지션이 적용된다.
- 한국식 거래비용: 매수/매도 수수료와 증권거래세(매도 시에만)를 분리 계산한다.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class CostModel:
    """거래비용 모델 (비율 단위, 0.00015 = 0.015%).

    한국 기본값 (2024~2025 기준 일반적 수치)
    - 매수 수수료: 0.015%
    - 매도 수수료: 0.015%
    - 증권거래세: 0.18% (매도 시에만, 코스피/코스닥 통합 기준)
    - 슬리피지: 0.10% (체결 미끄러짐 가정, 거래액 양방향 적용)
    """

    buy_commission: float = 0.00015
    sell_commission: float = 0.00015
    sell_tax: float = 0.0018
    slippage: float = 0.0010


@dataclass
class BacktestResult:
    """백테스트 결과 묶음."""

    returns: pd.Series          # 비용 차감 후 일간 포트폴리오 수익률
    gross_returns: pd.Series    # 비용 차감 전 일간 수익률
    equity: pd.Series           # 누적 자산곡선 (시작=1.0)
    weights: pd.DataFrame       # 실제 적용된(shift된) 일별 종목 가중치
    turnover: pd.Series         # 일별 회전율 (가중치 변화 절대합)
    costs: pd.Series            # 일별 차감된 거래비용 (수익률 단위)

    @property
    def final_equity(self) -> float:
        return float(self.equity.iloc[-1])


def run_backtest(
    prices: pd.DataFrame,
    target_weights: pd.DataFrame,
    cost: CostModel | None = None,
) -> BacktestResult:
    """가격과 목표가중치로 백테스트를 실행한다.

    Parameters
    ----------
    prices : DataFrame
        index=Date, columns=ticker. 가격(통상 종가).
    target_weights : DataFrame
        prices와 같은 형태. 각 시점의 목표 보유 비중 (합이 1이면 풀투자,
        1 미만이면 현금 보유). 전략이 t일 정보로 산출한 값.
    cost : CostModel
        거래비용 모델. None이면 한국 기본값.

    Returns
    -------
    BacktestResult
    """
    if cost is None:
        cost = CostModel()

    # 가격/가중치 정렬 및 결측 처리
    prices = prices.sort_index()
    target_weights = target_weights.reindex(prices.index).reindex(
        columns=prices.columns
    )
    target_weights = target_weights.fillna(0.0)

    # 일간 수익률 (종목별)
    asset_returns = prices.pct_change().fillna(0.0)

    # 룩어헤드 차단: t일 결정 가중치는 t+1일 수익률에 적용
    applied_weights = target_weights.shift(1).fillna(0.0)

    # 비용 차감 전 포트폴리오 수익률
    gross = (applied_weights * asset_returns).sum(axis=1)

    # 회전율 및 비용 계산 (목표가중치가 바뀌는 시점에 거래 발생)
    weight_change = target_weights.diff().fillna(target_weights)
    buys = weight_change.clip(lower=0.0).sum(axis=1)
    sells = (-weight_change.clip(upper=0.0)).sum(axis=1)
    turnover = buys + sells

    buy_cost = buys * (cost.buy_commission + cost.slippage)
    sell_cost = sells * (cost.sell_commission + cost.sell_tax + cost.slippage)
    daily_cost = buy_cost + sell_cost

    # 비용은 거래가 결정된 다음 날(체결일)에 반영 → shift
    daily_cost = daily_cost.shift(1).fillna(0.0)

    net = gross - daily_cost
    equity = (1 + net).cumprod()

    return BacktestResult(
        returns=net,
        gross_returns=gross,
        equity=equity,
        weights=applied_weights,
        turnover=turnover,
        costs=daily_cost,
    )

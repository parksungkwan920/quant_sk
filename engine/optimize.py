"""파라미터 최적화 + 워크포워드 검증.

- grid_search: 인샘플 구간에서 파라미터 조합을 전수 탐색해 목적함수 최대화
- walk_forward: 기간을 굴려가며 (인샘플 최적화 → 아웃샘플 검증)을 반복.
  과최적화(curve-fitting)를 잡아내는 표준 기법.

전략 클래스와 파라미터 그리드를 받아 동작하도록 일반화했다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import product
from typing import Callable, Type

import pandas as pd

from .backtest import run_backtest, CostModel
from . import metrics
from strategies.base import Strategy


# 목적함수: 수익률 시계열 -> 점수 (클수록 좋음). 기본은 Sharpe.
ObjectiveFn = Callable[[pd.Series], float]


def _expand_grid(grid: dict[str, list]) -> list[dict]:
    """{'fast':[10,20], 'slow':[60,120]} -> 모든 조합 dict 리스트."""
    keys = list(grid.keys())
    combos = []
    for values in product(*(grid[k] for k in keys)):
        combo = dict(zip(keys, values))
        combos.append(combo)
    return combos


def _is_valid(strategy_cls: Type[Strategy], params: dict) -> bool:
    """파라미터 조합으로 전략 인스턴스 생성이 가능한지 확인 (예: fast<slow)."""
    try:
        strategy_cls(**params)
        return True
    except Exception:
        return False


def grid_search(
    strategy_cls: Type[Strategy],
    grid: dict[str, list],
    prices: pd.DataFrame,
    cost: CostModel | None = None,
    objective: ObjectiveFn | None = None,
) -> pd.DataFrame:
    """주어진 가격 구간에서 파라미터 전수 탐색.

    Returns
    -------
    DataFrame: 파라미터별 점수/주요지표, score 내림차순 정렬.
    """
    if objective is None:
        objective = metrics.sharpe_ratio
    if cost is None:
        cost = CostModel()

    rows = []
    for params in _expand_grid(grid):
        if not _is_valid(strategy_cls, params):
            continue
        strat = strategy_cls(**params)
        weights = strat.generate_weights(prices)
        result = run_backtest(prices, weights, cost=cost)
        score = objective(result.returns)
        rows.append({
            **params,
            "score": score,
            "CAGR": metrics.cagr(result.returns),
            "Sharpe": metrics.sharpe_ratio(result.returns),
            "MDD": metrics.max_drawdown(result.returns),
        })

    df = pd.DataFrame(rows).sort_values("score", ascending=False).reset_index(drop=True)
    return df


@dataclass
class WalkForwardResult:
    """워크포워드 검증 결과."""

    oos_returns: pd.Series              # 이어붙인 전체 아웃샘플 수익률
    folds: list[dict] = field(default_factory=list)  # 폴드별 상세

    def summary(self) -> dict:
        return metrics.summary(self.oos_returns)


def walk_forward(
    strategy_cls: Type[Strategy],
    grid: dict[str, list],
    prices: pd.DataFrame,
    train_days: int = 504,   # 인샘플 약 2년
    test_days: int = 126,    # 아웃샘플 약 6개월
    cost: CostModel | None = None,
    objective: ObjectiveFn | None = None,
) -> WalkForwardResult:
    """워크포워드 검증.

    [train_days 인샘플 최적화] -> [test_days 아웃샘플 적용] 을 굴려가며 반복.
    각 폴드의 아웃샘플 수익률을 이어붙여 '실전에 가까운' 성과를 추정한다.
    """
    if cost is None:
        cost = CostModel()
    if objective is None:
        objective = metrics.sharpe_ratio

    n = len(prices)
    folds = []
    oos_pieces = []

    start = 0
    while start + train_days + test_days <= n:
        train = prices.iloc[start : start + train_days]
        test_full = prices.iloc[start : start + train_days + test_days]
        test_slice = slice(start + train_days, start + train_days + test_days)

        # 인샘플 최적 파라미터 탐색
        ranking = grid_search(strategy_cls, grid, train, cost=cost, objective=objective)
        best = ranking.iloc[0]
        best_params = {k: best[k] for k in grid.keys() if k in best}
        # 타입 보정 (정수 파라미터가 float로 바뀌는 것 방지)
        best_params = {
            k: (int(v) if isinstance(v, float) and float(v).is_integer() else v)
            for k, v in best_params.items()
        }

        # 아웃샘플 적용: 워밍업을 위해 train 포함해 가중치 계산 후 test 구간만 추출
        strat = strategy_cls(**best_params)
        weights_full = strat.generate_weights(test_full)
        result = run_backtest(test_full, weights_full, cost=cost)
        oos_ret = result.returns.iloc[train_days:]  # test 구간만
        oos_pieces.append(oos_ret)

        folds.append({
            "train_start": str(train.index[0].date()),
            "train_end": str(train.index[-1].date()),
            "test_start": str(prices.index[test_slice].min().date()),
            "test_end": str(prices.index[test_slice].max().date()),
            "best_params": best_params,
            "is_sharpe": float(best["Sharpe"]),
            "oos_sharpe": metrics.sharpe_ratio(oos_ret),
            "oos_cagr": metrics.cagr(oos_ret),
        })

        start += test_days  # 다음 폴드로 이동 (non-overlapping 아웃샘플)

    oos_returns = pd.concat(oos_pieces) if oos_pieces else pd.Series(dtype=float)
    return WalkForwardResult(oos_returns=oos_returns, folds=folds)

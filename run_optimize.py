"""파라미터 최적화 + 워크포워드 검증 실행 예제.

SMA 교차 전략의 fast/slow 조합을 탐색하고, 워크포워드로 과최적화를 점검한다.

사용법:
    python run_optimize.py
"""
from __future__ import annotations

import argparse

import pandas as pd

from data import load_prices
from engine import grid_search, walk_forward, metrics, CostModel
from strategies import SmaCrossStrategy

UNIVERSE = ["005930", "000660", "035420", "035720", "005380"]


def main() -> None:
    parser = argparse.ArgumentParser(description="파라미터 최적화/워크포워드")
    parser.add_argument("--start", default="2016-01-01")
    parser.add_argument("--end", default="2024-12-31")
    args = parser.parse_args()

    prices = load_prices(UNIVERSE, args.start, args.end).dropna()
    print(f"[유니버스] {len(UNIVERSE)}종목, 거래일 {len(prices)}일\n")

    grid = {
        "fast": [5, 10, 20, 30],
        "slow": [40, 60, 90, 120],
    }

    # 1) 전체 구간 그리드서치 (in-sample 최적값 = 과최적화 위험 있음)
    print("[1] 전체구간 그리드서치 상위 5개 (참고용, 과최적화 주의)")
    ranking = grid_search(SmaCrossStrategy, grid, prices)
    pd.options.display.float_format = lambda x: f"{x:,.3f}"
    print(ranking.head(5).to_string(index=False))

    # 2) 워크포워드 검증 (in-sample 2년 최적화 -> out-of-sample 6개월 적용 반복)
    print("\n[2] 워크포워드 검증 (IS 2년 -> OOS 6개월)")
    wf = walk_forward(
        SmaCrossStrategy, grid, prices,
        train_days=504, test_days=126, cost=CostModel(),
    )

    fold_df = pd.DataFrame(wf.folds)
    print(fold_df[["test_start", "test_end", "best_params", "is_sharpe", "oos_sharpe"]].to_string(index=False))

    print("\n[워크포워드 종합 아웃샘플 성과]")
    print(metrics.format_summary(wf.oos_returns))

    # IS vs OOS 샤프 평균 비교 (격차가 크면 과최적화 신호)
    is_mean = fold_df["is_sharpe"].mean()
    oos_mean = fold_df["oos_sharpe"].mean()
    print(f"\n  평균 IS Sharpe : {is_mean:.3f}")
    print(f"  평균 OOS Sharpe: {oos_mean:.3f}")
    print(f"  성과 감쇠(degradation): {is_mean - oos_mean:.3f}  (클수록 과최적화 의심)")


if __name__ == "__main__":
    main()

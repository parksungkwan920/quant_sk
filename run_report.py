"""백테스트 + HTML 리포트 생성 예제.

선택한 전략을 백테스트하고 자산곡선/낙폭 차트가 포함된 HTML 리포트를 만든다.

사용법:
    python run_report.py --strategy momentum
    python run_report.py --strategy sma --fast 10 --slow 60
"""
from __future__ import annotations

import argparse

from data import load_prices
from engine import run_backtest, CostModel
from engine.report import make_html_report
from strategies import (
    SmaCrossStrategy,
    MomentumStrategy,
    MeanReversionStrategy,
    RiskParityStrategy,
)

UNIVERSE = ["005930", "000660", "035420", "035720", "005380",
            "051910", "006400", "207940", "068270", "105560"]


def build_strategy(args) -> object:
    if args.strategy == "sma":
        return SmaCrossStrategy(fast=args.fast, slow=args.slow)
    if args.strategy == "momentum":
        return MomentumStrategy()
    if args.strategy == "meanrev":
        return MeanReversionStrategy()
    if args.strategy == "riskparity":
        return RiskParityStrategy()
    raise ValueError(f"알 수 없는 전략: {args.strategy}")


def main() -> None:
    parser = argparse.ArgumentParser(description="백테스트 HTML 리포트 생성")
    parser.add_argument("--strategy", default="momentum",
                        choices=["sma", "momentum", "meanrev", "riskparity"])
    parser.add_argument("--start", default="2018-01-01")
    parser.add_argument("--end", default="2024-12-31")
    parser.add_argument("--fast", type=int, default=20)
    parser.add_argument("--slow", type=int, default=60)
    parser.add_argument("--out", default="report.html")
    args = parser.parse_args()

    prices = load_prices(UNIVERSE, args.start, args.end).dropna()
    strat = build_strategy(args)
    weights = strat.generate_weights(prices)
    result = run_backtest(prices, weights, cost=CostModel())

    # 벤치마크 KOSPI
    bench = load_prices(["KS11"], args.start, args.end).reindex(prices.index)
    bret = bench["KS11"].pct_change().fillna(0.0)

    path = make_html_report(result, strat.name, benchmark_returns=bret, out_path=args.out)
    print(f"리포트 생성 완료: {path}")
    print(f"  최종자산: {result.final_equity:.2f}배")


if __name__ == "__main__":
    main()

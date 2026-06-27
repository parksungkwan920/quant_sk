"""백테스트 실행 예제.

사용법:
    python run_backtest.py

기본 설정: 삼성전자/SK하이닉스/NAVER 3종목, 20/60 이동평균 교차 전략.
벤치마크(KOSPI, 코드 'KS11')와 비교한다.
"""
from __future__ import annotations

import argparse

import pandas as pd

from data import load_prices
from engine import run_backtest, CostModel, metrics
from strategies import SmaCrossStrategy


# 대표 종목 (코드: 종목명)
DEFAULT_TICKERS = {
    "005930": "삼성전자",
    "000660": "SK하이닉스",
    "035420": "NAVER",
}


def main() -> None:
    parser = argparse.ArgumentParser(description="한국 주식 백테스트")
    parser.add_argument("--start", default="2018-01-01", help="시작일 YYYY-MM-DD")
    parser.add_argument("--end", default="2024-12-31", help="종료일 YYYY-MM-DD")
    parser.add_argument("--fast", type=int, default=20, help="단기 이평 기간")
    parser.add_argument("--slow", type=int, default=60, help="장기 이평 기간")
    args = parser.parse_args()

    tickers = list(DEFAULT_TICKERS.keys())
    print(f"[데이터] {', '.join(DEFAULT_TICKERS.values())} ({args.start}~{args.end})")
    prices = load_prices(tickers, args.start, args.end)
    prices = prices.dropna()  # 전 종목 데이터가 있는 구간만 사용
    print(f"  거래일 수: {len(prices)}일")

    # 전략 → 목표가중치
    strat = SmaCrossStrategy(fast=args.fast, slow=args.slow)
    weights = strat.generate_weights(prices)

    # 백테스트 (한국식 거래비용 기본 적용)
    result = run_backtest(prices, weights, cost=CostModel())

    # 벤치마크: KOSPI 지수 매수후보유
    bench_prices = load_prices(["KS11"], args.start, args.end).reindex(prices.index)
    bench_returns = bench_prices["KS11"].pct_change().fillna(0.0)

    # 결과 출력
    print(f"\n[전략] {strat.name}")
    print(metrics.format_summary(result.returns))
    print(f"  최종자산 : {result.final_equity:>8.2f}배")
    print(f"  평균회전율: {result.turnover.mean():>7.2%}/일")

    print(f"\n[벤치마크] KOSPI 매수후보유")
    print(metrics.format_summary(bench_returns))
    print(f"  최종자산 : {float((1 + bench_returns).prod()):>8.2f}배")

    # 결과 CSV 저장
    out = pd.DataFrame({
        "strategy_equity": result.equity,
        "benchmark_equity": (1 + bench_returns).cumprod(),
        "daily_return": result.returns,
        "turnover": result.turnover,
    })
    out.to_csv("backtest_result.csv", encoding="utf-8-sig")
    print("\n결과 저장: backtest_result.csv")


if __name__ == "__main__":
    main()

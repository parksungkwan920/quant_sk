"""여러 전략을 동일 유니버스/기간으로 백테스트해 성과를 비교한다.

사용법:
    python compare_strategies.py --start 2018-01-01 --end 2024-12-31
"""
from __future__ import annotations

import argparse

import pandas as pd

from data import load_prices
from engine import run_backtest, CostModel, metrics
from strategies import (
    SmaCrossStrategy,
    MomentumStrategy,
    MeanReversionStrategy,
    RiskParityStrategy,
)

# 대형주 유니버스 (코드: 종목명) - 횡단면 전략이 의미 있도록 10종목
UNIVERSE = {
    "005930": "삼성전자",
    "000660": "SK하이닉스",
    "035420": "NAVER",
    "035720": "카카오",
    "005380": "현대차",
    "051910": "LG화학",
    "006400": "삼성SDI",
    "207940": "삼성바이오로직스",
    "068270": "셀트리온",
    "105560": "KB금융",
}


def build_strategies() -> list:
    return [
        SmaCrossStrategy(fast=20, slow=60),
        MomentumStrategy(lookback=120, top_n=3),
        MeanReversionStrategy(window=20, entry_z=-1.0),
        RiskParityStrategy(window=60),
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="전략 비교 백테스트")
    parser.add_argument("--start", default="2018-01-01")
    parser.add_argument("--end", default="2024-12-31")
    args = parser.parse_args()

    tickers = list(UNIVERSE.keys())
    print(f"[유니버스] {len(tickers)}종목 ({args.start}~{args.end})")
    prices = load_prices(tickers, args.start, args.end).dropna()
    print(f"  거래일 수: {len(prices)}일\n")

    cost = CostModel()
    rows = []

    for strat in build_strategies():
        weights = strat.generate_weights(prices)
        result = run_backtest(prices, weights, cost=cost)
        s = metrics.summary(result.returns)
        rows.append({
            "전략": strat.name,
            "CAGR": s["CAGR"],
            "Sharpe": s["Sharpe"],
            "Sortino": s["Sortino"],
            "MDD": s["MDD"],
            "Calmar": s["Calmar"],
            "최종배수": result.final_equity,
            "회전율": result.turnover.mean(),
        })

    # 벤치마크
    bench = load_prices(["KS11"], args.start, args.end).reindex(prices.index)
    bret = bench["KS11"].pct_change().fillna(0.0)
    bs = metrics.summary(bret)
    rows.append({
        "전략": "KOSPI(B&H)",
        "CAGR": bs["CAGR"],
        "Sharpe": bs["Sharpe"],
        "Sortino": bs["Sortino"],
        "MDD": bs["MDD"],
        "Calmar": bs["Calmar"],
        "최종배수": float((1 + bret).prod()),
        "회전율": 0.0,
    })

    df = pd.DataFrame(rows).set_index("전략")
    pd.options.display.float_format = lambda x: f"{x:,.3f}"
    print(df.to_string())
    df.to_csv("strategy_comparison.csv", encoding="utf-8-sig")
    print("\n결과 저장: strategy_comparison.csv")


if __name__ == "__main__":
    main()

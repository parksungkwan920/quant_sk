"""60일선 중심 차트분석 실행.

1) 종목별 60일선 추세 진단표 출력
2) 종목별 60일선 강조 차트 PNG 저장
3) 60일선 추세필터 적용 전/후 백테스트 성과 비교 (필터 효과 확인)

사용법:
    python run_chart.py
"""
from __future__ import annotations

import argparse

import pandas as pd

from data import load_prices
from engine import run_backtest, CostModel, metrics
from engine.chart import analyze_ma60, apply_ma60_filter, plot_price_ma60
from strategies import MomentumStrategy, Ma60TrendStrategy

UNIVERSE = {
    "005930": "삼성전자",
    "000660": "SK하이닉스",
    "035420": "NAVER",
    "035720": "카카오",
    "005380": "현대차",
}


def main() -> None:
    parser = argparse.ArgumentParser(description="60일선 중심 차트분석")
    parser.add_argument("--start", default="2018-01-01")
    parser.add_argument("--end", default="2024-12-31")
    parser.add_argument("--charts", action="store_true", help="종목별 60일선 차트 PNG 저장")
    args = parser.parse_args()

    tickers = list(UNIVERSE.keys())
    prices = load_prices(tickers, args.start, args.end).dropna()

    # 1) 60일선 추세 진단표 (최신 시점)
    print(f"[60일선 추세 진단] 기준일 {prices.index[-1].date()}")
    diag = analyze_ma60(prices)
    diag.index = [f"{c} {UNIVERSE[c]}" for c in diag.index]
    pd.options.display.float_format = lambda x: f"{x:,.2f}"
    print(diag.to_string())

    # 2) 차트 저장 (옵션)
    if args.charts:
        print("\n[차트 저장]")
        for code, name in UNIVERSE.items():
            path = plot_price_ma60(prices, code, name=name, out_path=f"chart_{code}.png")
            print(f"  {name}: {path}")

    # 3) 60일선 필터 효과: 모멘텀 전략 단독 vs 60일선 필터 적용
    print("\n[60일선 추세필터 효과 — 모멘텀 전략]")
    base = MomentumStrategy(lookback=120, top_n=3)
    raw_w = base.generate_weights(prices)
    filtered_w = apply_ma60_filter(raw_w, prices, require_rising=True)

    cost = CostModel()
    r_raw = run_backtest(prices, raw_w, cost=cost)
    r_flt = run_backtest(prices, filtered_w, cost=cost)
    r_ma60 = run_backtest(prices, Ma60TrendStrategy().generate_weights(prices), cost=cost)

    rows = []
    for label, res in [("모멘텀(단독)", r_raw), ("모멘텀+60일선필터", r_flt),
                       ("60일선 추세추종", r_ma60)]:
        s = metrics.summary(res.returns)
        rows.append({"전략": label, "CAGR": s["CAGR"], "Sharpe": s["Sharpe"],
                     "MDD": s["MDD"], "최종배수": res.final_equity})
    print(pd.DataFrame(rows).set_index("전략").to_string())


if __name__ == "__main__":
    main()

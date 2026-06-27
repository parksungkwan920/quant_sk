"""대시보드용 실제 데이터 산출 → JSON 출력.

전략별 성과지표, 자산곡선(다운샘플), 60일선 진단표를 계산해 stdout에 JSON으로 찍는다.
"""
from __future__ import annotations

import json
import sys

import pandas as pd

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent))

from data import load_prices
from engine import run_backtest, CostModel, metrics
from engine.indicators import analyze_ma60, apply_ma60_filter
from strategies import (
    SmaCrossStrategy, MomentumStrategy, MeanReversionStrategy,
    RiskParityStrategy, RsiStrategy, Ma60TrendStrategy,
)

UNIVERSE = {
    "005930": "삼성전자", "000660": "SK하이닉스", "035420": "NAVER",
    "035720": "카카오", "005380": "현대차", "051910": "LG화학",
    "006400": "삼성SDI", "207940": "삼성바이오로직스", "068270": "셀트리온",
    "105560": "KB금융",
}
START, END = "2018-01-01", "2024-12-31"


def compute() -> dict:
    tickers = list(UNIVERSE.keys())
    prices = load_prices(tickers, START, END).dropna()
    cost = CostModel()

    strategies = [
        ("60일선 추세추종", Ma60TrendStrategy()),
        ("모멘텀", MomentumStrategy(lookback=120, top_n=3)),
        ("리스크패리티", RiskParityStrategy(window=60)),
        ("SMA 20/60", SmaCrossStrategy(20, 60)),
        ("RSI 14", RsiStrategy()),
        ("평균회귀", MeanReversionStrategy()),
    ]

    perf = []
    equity_curves = {}
    for label, strat in strategies:
        w = strat.generate_weights(prices)
        res = run_backtest(prices, w, cost=cost)
        s = metrics.summary(res.returns)
        perf.append({
            "name": label,
            "cagr": round(s["CAGR"] * 100, 2),
            "sharpe": round(s["Sharpe"], 2),
            "mdd": round(s["MDD"] * 100, 2),
            "vol": round(s["연변동성"] * 100, 2),
            "mult": round(res.final_equity, 2),
        })
        # 자산곡선 (주 단위 다운샘플로 경량화)
        eq = res.equity.resample("ME").last().dropna()
        equity_curves[label] = [round(float(v), 4) for v in eq.values]

    # 벤치마크 KOSPI
    bench = load_prices(["KS11"], START, END).reindex(prices.index)
    bret = bench["KS11"].pct_change().fillna(0.0)
    bs = metrics.summary(bret)
    perf.append({
        "name": "KOSPI(벤치마크)",
        "cagr": round(bs["CAGR"] * 100, 2),
        "sharpe": round(bs["Sharpe"], 2),
        "mdd": round(bs["MDD"] * 100, 2),
        "vol": round(bs["연변동성"] * 100, 2),
        "mult": round(float((1 + bret).prod()), 2),
    })
    beq = (1 + bret).cumprod().resample("ME").last().dropna()
    equity_curves["KOSPI(벤치마크)"] = [round(float(v), 4) for v in beq.values]

    # 자산곡선 x축 날짜 (주 단위)
    dates = [d.strftime("%Y-%m") for d in
             res.equity.resample("ME").last().dropna().index]

    # 60일선 진단표 (최신 시점)
    diag = analyze_ma60(prices)
    diag_rows = []
    for code in diag.index:
        r = diag.loc[code]
        diag_rows.append({
            "name": UNIVERSE[code], "code": code,
            "price": int(r["price"]), "ma60": int(r["ma60"]),
            "gap": r["이격도%"], "signal": r["signal"],
            "above": bool(r["above_60일선"]), "rising": bool(r["slope_상승"]),
        })

    # 60일선 필터 효과 (모멘텀 기준)
    mom = MomentumStrategy(lookback=120, top_n=3)
    raw = run_backtest(prices, mom.generate_weights(prices), cost=cost)
    flt = run_backtest(prices, apply_ma60_filter(mom.generate_weights(prices), prices), cost=cost)
    filter_effect = {
        "raw": {"cagr": round(metrics.cagr(raw.returns)*100,2), "mdd": round(metrics.max_drawdown(raw.returns)*100,2)},
        "filtered": {"cagr": round(metrics.cagr(flt.returns)*100,2), "mdd": round(metrics.max_drawdown(flt.returns)*100,2)},
    }

    out = {
        "period": f"{START} ~ {END}",
        "universe_size": len(tickers),
        "trading_days": len(prices),
        "performance": perf,
        "equity_curves": equity_curves,
        "dates": dates,
        "ma60_diagnosis": diag_rows,
        "filter_effect": filter_effect,
        "as_of": str(prices.index[-1].date()),
    }
    return out


if __name__ == "__main__":
    import pathlib
    data = compute()
    path = pathlib.Path(__file__).resolve().parent / "dashboard_data.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"저장: {path}")

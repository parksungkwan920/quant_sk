"""기술적 지표 (matplotlib 비의존).

60일선 추세 로직 등 '계산'만 담는다. 차트 그리기(plot_*)는 engine/chart.py에 둔다.
이렇게 분리해 백테스트/전략만 쓰는 경우 matplotlib 없이도 동작하게 한다.
"""
from __future__ import annotations

import pandas as pd

# 핵심 기준선: 60일
MA60 = 60


def moving_average(prices: pd.DataFrame | pd.Series, window: int = MA60):
    return prices.rolling(window).mean()


def ma60_regime(
    prices: pd.DataFrame,
    window: int = MA60,
    slope_lookback: int = 5,
    require_rising: bool = True,
) -> pd.DataFrame:
    """60일선 추세 양호 마스크 (1.0=양호, 0.0=비양호).

    조건: 종가가 60일선 위 AND (require_rising이면) 60일선이 상승 중.
    """
    ma = moving_average(prices, window)
    above = prices > ma
    if require_rising:
        rising = ma.diff(slope_lookback) > 0
        ok = above & rising
    else:
        ok = above
    return ok.astype(float)


def apply_ma60_filter(
    weights: pd.DataFrame,
    prices: pd.DataFrame,
    window: int = MA60,
    slope_lookback: int = 5,
    require_rising: bool = True,
    renormalize: bool = True,
) -> pd.DataFrame:
    """전략 목표가중치에 60일선 추세 필터를 적용한다.

    60일선 추세가 양호한 종목의 비중만 남긴다(나머지는 0=현금). renormalize=True면
    살아남은 종목끼리 비중을 다시 1로 정규화(추세 양호 종목에 풀투자).
    '차트분석 시 60일선 중시' 요구를 어떤 전략에도 일괄 반영하는 진입점.
    """
    regime = ma60_regime(prices, window, slope_lookback, require_rising)
    regime = regime.reindex_like(weights).fillna(0.0)
    filtered = weights * regime
    if renormalize:
        total = filtered.sum(axis=1)
        filtered = filtered.div(total.where(total > 0, 1.0), axis=0)
    return filtered


def analyze_ma60(
    prices: pd.DataFrame,
    window: int = MA60,
    slope_lookback: int = 5,
) -> pd.DataFrame:
    """최신 시점 기준 종목별 60일선 추세 진단표.

    컬럼: price, ma60, above(위/아래), slope(상승/하락), pct_from_ma60(이격도%), signal
    """
    ma = moving_average(prices, window)
    price = prices.iloc[-1]
    ma_now = ma.iloc[-1]
    if len(ma) > slope_lookback:
        slope_val = ma.iloc[-1] - ma.iloc[-1 - slope_lookback]
    else:
        slope_val = pd.Series(0.0, index=prices.columns)

    above = price > ma_now
    rising = slope_val > 0
    pct = (price / ma_now - 1) * 100

    def label(a: bool, r: bool) -> str:
        if a and r:
            return "강세(60일선 위·상승)"
        if a and not r:
            return "중립(60일선 위·하락전환)"
        if not a and r:
            return "반등주의(60일선 아래·상승)"
        return "약세(60일선 아래·하락)"

    rows = {}
    for t in prices.columns:
        rows[t] = {
            "price": round(float(price[t]), 1),
            "ma60": round(float(ma_now[t]), 1),
            "above_60일선": bool(above[t]),
            "slope_상승": bool(rising[t]),
            "이격도%": round(float(pct[t]), 2),
            "signal": label(bool(above[t]), bool(rising[t])),
        }
    return pd.DataFrame(rows).T

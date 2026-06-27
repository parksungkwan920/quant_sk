"""성과지표 계산.

일간 수익률 시계열(Series)을 입력으로 받아 퀀트 표준 지표를 산출한다.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

# 연간 거래일 수 (한국 주식 기준 통상 252일)
TRADING_DAYS = 252


def cagr(returns: pd.Series) -> float:
    """연평균 복리 수익률 (Compound Annual Growth Rate)."""
    if len(returns) == 0:
        return 0.0
    total = (1 + returns).prod()
    years = len(returns) / TRADING_DAYS
    if years <= 0 or total <= 0:
        return 0.0
    return total ** (1 / years) - 1


def annual_volatility(returns: pd.Series) -> float:
    """연율화 변동성."""
    return returns.std(ddof=0) * np.sqrt(TRADING_DAYS)


def sharpe_ratio(returns: pd.Series, risk_free: float = 0.03) -> float:
    """샤프 지수 (수익-위험 비율).

    주의: 분자에 기하 CAGR을 사용한다(교과서적 산술평균 초과수익 아님).
    복리 효과·변동성 드래그를 반영하므로 표준 정의보다 보수적으로(낮게) 나온다.
    risk_free는 연율 무위험수익률 (기본 3%).
    """
    vol = annual_volatility(returns)
    if vol == 0:
        return 0.0
    excess = cagr(returns) - risk_free
    return excess / vol


def sortino_ratio(returns: pd.Series, risk_free: float = 0.03) -> float:
    """소르티노 지수. 하방 변동성만 위험으로 본다.

    sharpe_ratio와 동일하게 분자는 기하 CAGR 기준이다(아래 주의 참고).
    """
    downside = returns[returns < 0]
    dd = downside.std(ddof=0) * np.sqrt(TRADING_DAYS)
    if dd == 0:
        return 0.0
    return (cagr(returns) - risk_free) / dd


def max_drawdown(returns: pd.Series) -> float:
    """최대 낙폭 (MDD). 음수로 반환 (예: -0.32 = -32%)."""
    equity = (1 + returns).cumprod()
    peak = equity.cummax()
    dd = equity / peak - 1
    return dd.min()


def calmar_ratio(returns: pd.Series) -> float:
    """칼마 지수 = CAGR / |MDD|."""
    mdd = max_drawdown(returns)
    if mdd == 0:
        return 0.0
    return cagr(returns) / abs(mdd)


def win_rate(returns: pd.Series) -> float:
    """수익 발생일 비율."""
    nonzero = returns[returns != 0]
    if len(nonzero) == 0:
        return 0.0
    return (nonzero > 0).mean()


def summary(returns: pd.Series, risk_free: float = 0.03) -> dict:
    """주요 지표를 dict로 한 번에 반환."""
    return {
        "CAGR": cagr(returns),
        "연변동성": annual_volatility(returns),
        "Sharpe": sharpe_ratio(returns, risk_free),
        "Sortino": sortino_ratio(returns, risk_free),
        "MDD": max_drawdown(returns),
        "Calmar": calmar_ratio(returns),
        "승률": win_rate(returns),
    }


def format_summary(returns: pd.Series, risk_free: float = 0.03) -> str:
    """summary를 사람이 읽기 좋은 문자열로 포맷."""
    s = summary(returns, risk_free)
    lines = [
        f"  CAGR     : {s['CAGR']:>8.2%}",
        f"  연변동성 : {s['연변동성']:>8.2%}",
        f"  Sharpe   : {s['Sharpe']:>8.2f}",
        f"  Sortino  : {s['Sortino']:>8.2f}",
        f"  MDD      : {s['MDD']:>8.2%}",
        f"  Calmar   : {s['Calmar']:>8.2f}",
        f"  승률     : {s['승률']:>8.2%}",
    ]
    return "\n".join(lines)

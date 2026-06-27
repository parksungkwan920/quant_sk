"""종목 스크리너 — 팩터 기반 유니버스 자동 구성.

KRX 전체 상장목록에서 거래 가능한 보통주를 추려내고, 멀티팩터 점수로
상위 종목을 선별한다.

가져올 수 있는 데이터 한계상 기본 팩터는 다음으로 구성한다:
- size       : 시가총액 (FDR StockListing 제공)
- liquidity  : 거래대금 (FDR StockListing 제공)
- momentum   : 과거 수익률 (가격 히스토리에서 계산)
- low_vol    : 변동성 역수 (가격 히스토리에서 계산)

PER/PBR/ROE 등 재무비율은 KRX 로그인 계정이 있어야 하므로 기본에서 제외했다.
fundamentals 인자로 외부 DataFrame을 넘기면 밸류 팩터를 추가할 수 있다.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .loader import get_krx_listing, load_prices


# 제외할 종목명 패턴 (우선주/스팩/리츠/ETF성 등)
_EXCLUDE_PATTERNS = ["스팩", "리츠", "우$", "[0-9]우[A-Z]?$"]


def get_tradable_universe(
    market: str = "KOSPI",
    min_marcap: float = 5e11,      # 최소 시가총액 5천억원
    min_amount: float = 1e9,       # 최소 일거래대금 10억원
) -> pd.DataFrame:
    """거래 가능한 보통주 유니버스를 반환한다.

    Returns: Code를 인덱스로 하는 DataFrame (Name, Marcap, Amount 등).
    """
    listing = get_krx_listing()
    df = listing[listing["Market"] == market].copy()

    # 우선주/스팩 등 제외
    pattern = "|".join(_EXCLUDE_PATTERNS)
    df = df[~df["Name"].str.contains(pattern, regex=True, na=False)]

    # 시가총액/거래대금 필터
    df = df[df["Marcap"] >= min_marcap]
    df = df[df["Amount"] >= min_amount]

    df = df.set_index("Code")
    return df[["Name", "Market", "Close", "Marcap", "Amount", "Volume"]]


def _zscore(s: pd.Series) -> pd.Series:
    """결측 무시 z-score. 표준편차 0이면 0 반환."""
    mu = s.mean()
    sd = s.std(ddof=0)
    if sd == 0 or np.isnan(sd):
        return pd.Series(0.0, index=s.index)
    return (s - mu) / sd


def screen(
    market: str = "KOSPI",
    top_n: int = 10,
    candidate_pool: int = 100,
    momentum_days: int = 120,
    vol_days: int = 60,
    weights: dict[str, float] | None = None,
    fundamentals: pd.DataFrame | None = None,
    price_start: str | None = None,
    price_end: str | None = None,
) -> pd.DataFrame:
    """멀티팩터 점수로 상위 top_n 종목을 선별한다.

    절차
    1. 거래 가능한 유니버스 구성 후 거래대금 상위 candidate_pool개로 압축
       (전 종목 가격조회는 느리므로 유동성 상위만 가격 히스토리 조회)
    2. 각 팩터를 z-score 표준화 후 가중합산
    3. 종합점수 상위 top_n 반환

    Parameters
    ----------
    weights : dict
        팩터 가중치. 기본 {'momentum':1, 'low_vol':1, 'size':0.5, 'liquidity':0.5}.
        양수=높을수록 선호. (low_vol은 내부적으로 변동성 역수라 양수면 저변동 선호)
    fundamentals : DataFrame
        선택. Code 인덱스 + 팩터 컬럼(예: PBR). 음의 가중치로 저PBR 선호 가능.
    """
    if weights is None:
        weights = {"momentum": 1.0, "low_vol": 1.0, "size": 0.5, "liquidity": 0.5}

    # 1) 유니버스 → 유동성 상위 후보군
    uni = get_tradable_universe(market=market)
    uni = uni.sort_values("Amount", ascending=False).head(candidate_pool)
    codes = list(uni.index)

    # 가격 히스토리 (모멘텀/변동성 계산용)
    if price_end is None:
        price_end = pd.Timestamp.today().strftime("%Y-%m-%d")
    if price_start is None:
        # 모멘텀 측정에 충분한 버퍼 (영업일 환산 여유 있게 캘린더일로)
        price_start = (pd.Timestamp(price_end) - pd.Timedelta(days=int(momentum_days * 2))).strftime("%Y-%m-%d")

    prices = load_prices(codes, price_start, price_end)
    prices = prices.dropna(axis=1, how="all")  # 데이터 없는 종목 제외
    codes = list(prices.columns)
    uni = uni.loc[codes]

    # 2) 팩터 계산
    factors = pd.DataFrame(index=codes)
    factors["momentum"] = prices.pct_change(momentum_days).iloc[-1]
    vol = prices.pct_change().rolling(vol_days).std(ddof=0).iloc[-1]
    factors["low_vol"] = -vol  # 변동성이 낮을수록 높은 점수
    factors["size"] = np.log(uni["Marcap"].astype(float))
    factors["liquidity"] = np.log(uni["Amount"].astype(float))

    # 외부 재무 팩터 병합 (선택)
    if fundamentals is not None:
        for col in fundamentals.columns:
            factors[col] = fundamentals.reindex(factors.index)[col]

    # 3) z-score 표준화 후 가중합
    score = pd.Series(0.0, index=factors.index)
    for fac, w in weights.items():
        if fac not in factors:
            continue
        score = score + w * _zscore(factors[fac].astype(float))
    factors["score"] = score

    result = factors.join(uni[["Name", "Marcap", "Amount"]])
    result = result.sort_values("score", ascending=False).head(top_n)

    # 보기 좋게 컬럼 정렬
    cols = ["Name", "score", "momentum", "low_vol", "size", "liquidity",
            "Marcap", "Amount"]
    cols = [c for c in cols if c in result.columns] + \
           [c for c in result.columns if c not in cols and c != "score"]
    return result[["Name", "score"] + [c for c in cols if c not in ("Name", "score")]]

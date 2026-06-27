"""한국 주식 데이터 로더.

FinanceDataReader 기반으로 OHLCV를 받아오고, Parquet으로 로컬 캐싱한다.
같은 종목/기간을 반복 백테스트할 때 네트워크 호출을 줄인다.
"""
from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import FinanceDataReader as fdr

# 캐시 디렉터리 (quant/.cache)
CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache"
CACHE_DIR.mkdir(exist_ok=True)


def _cache_path(ticker: str, start: str, end: str) -> Path:
    safe = f"{ticker}_{start}_{end}".replace("-", "")
    return CACHE_DIR / f"{safe}.parquet"


def load_ohlcv(
    ticker: str,
    start: str,
    end: str,
    use_cache: bool = True,
) -> pd.DataFrame:
    """단일 종목 OHLCV를 반환한다.

    컬럼: Open, High, Low, Close, Volume (인덱스: DatetimeIndex)
    한국 종목코드는 6자리 문자열 (예: '005930' 삼성전자).
    """
    path = _cache_path(ticker, start, end)
    if use_cache and path.exists():
        return pd.read_parquet(path)

    df = fdr.DataReader(ticker, start, end)
    if df.empty:
        raise ValueError(f"데이터가 비어 있습니다: {ticker} ({start}~{end})")
    df.index.name = "Date"
    if use_cache:
        df.to_parquet(path)
    return df


def load_prices(
    tickers: list[str],
    start: str,
    end: str,
    field: str = "Close",
    use_cache: bool = True,
) -> pd.DataFrame:
    """여러 종목의 특정 가격 필드를 하나의 DataFrame으로 합친다.

    반환: index=Date, columns=ticker, values=가격
    상장 시점이 다른 종목이 섞여 있어도 날짜 기준으로 정렬·병합한다.
    """
    series = {}
    for t in tickers:
        df = load_ohlcv(t, start, end, use_cache=use_cache)
        series[t] = df[field]
    prices = pd.DataFrame(series).sort_index()
    return prices


def get_krx_listing() -> pd.DataFrame:
    """KRX 전체 상장 종목 목록 (코드, 종목명, 시장, 섹터 등)."""
    return fdr.StockListing("KRX")

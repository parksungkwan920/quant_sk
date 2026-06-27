"""차트분석 — 60일 이동평균선을 핵심 지표로 사용 (차트 렌더링 전용).

60일선 '계산' 로직(ma60_regime / apply_ma60_filter / analyze_ma60)은 matplotlib에
의존하지 않도록 engine/indicators.py로 분리했고, 여기서는 재노출(re-export)만 한다.
이 모듈은 차트 PNG 생성(plot_price_ma60)만 matplotlib를 사용한다.
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

# 계산 로직은 indicators에서 가져와 재노출 (기존 import 경로 호환 유지)
from .indicators import (  # noqa: F401
    MA60,
    moving_average,
    ma60_regime,
    apply_ma60_filter,
    analyze_ma60,
)


def plot_price_ma60(
    prices: pd.DataFrame,
    ticker: str,
    name: str | None = None,
    out_path: str = "chart_ma60.png",
    short_window: int = 20,
) -> str:
    """단일 종목의 가격 + 60일선(강조) + 20일선(보조) 차트를 PNG로 저장."""
    try:
        matplotlib.rcParams["font.family"] = "Malgun Gothic"
        matplotlib.rcParams["axes.unicode_minus"] = False
    except Exception:
        pass

    s = prices[ticker].dropna()
    ma60 = s.rolling(MA60).mean()
    ma_short = s.rolling(short_window).mean()

    fig, ax = plt.subplots(figsize=(11, 5))
    ax.plot(s.index, s.values, color="#888", linewidth=1.0, label="종가")
    ax.plot(ma_short.index, ma_short.values, color="#1f77b4", linewidth=1.0,
            alpha=0.8, label=f"{short_window}일선")
    # 60일선 강조 (굵고 진하게)
    ax.plot(ma60.index, ma60.values, color="#d62728", linewidth=2.4,
            label="60일선 (핵심)")

    # 60일선 위/아래 영역 음영
    ax.fill_between(s.index, s.values, ma60.values, where=(s >= ma60),
                    color="green", alpha=0.08)
    ax.fill_between(s.index, s.values, ma60.values, where=(s < ma60),
                    color="red", alpha=0.08)

    title = f"{name or ticker} ({ticker}) — 60일선 추세분석"
    ax.set_title(title, fontsize=13)
    ax.legend(loc="upper left")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_path, dpi=120)
    plt.close(fig)
    return out_path

"""백테스트 서비스 레이어 (Streamlit 비의존, 순수 로직).

UI(app.py)와 분리해 단위테스트가 가능하도록 한다. 전략 메타데이터(파라미터 스펙)를
데이터로 정의해 UI가 위젯을 동적으로 생성할 수 있게 한다.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data import load_prices  # noqa: E402
from engine import run_backtest, CostModel, metrics, walk_forward  # noqa: E402
from engine.indicators import analyze_ma60, apply_ma60_filter  # noqa: E402
from strategies import (  # noqa: E402
    SmaCrossStrategy, MomentumStrategy, MeanReversionStrategy,
    RiskParityStrategy, RsiStrategy, Ma60TrendStrategy,
)

# 프리셋 유니버스 (코드: 종목명)
PRESET_UNIVERSE = {
    "005930": "삼성전자", "000660": "SK하이닉스", "035420": "NAVER",
    "035720": "카카오", "005380": "현대차", "051910": "LG화학",
    "006400": "삼성SDI", "207940": "삼성바이오로직스", "068270": "셀트리온",
    "105560": "KB금융", "005490": "POSCO홀딩스", "012330": "현대모비스",
    "028260": "삼성물산", "066570": "LG전자", "003670": "포스코퓨처엠",
}


@dataclass
class ParamSpec:
    """UI 위젯 생성을 위한 파라미터 명세."""
    key: str
    label: str
    kind: str          # 'int' | 'float' | 'bool'
    default: object
    min: float = 0
    max: float = 0
    step: float = 1


# 전략 메타데이터: 클래스 + 파라미터 스펙
STRATEGY_SPECS: dict[str, dict] = {
    "이동평균 교차 (SMA)": {
        "cls": SmaCrossStrategy,
        "params": [
            ParamSpec("fast", "단기 이평", "int", 20, 5, 120, 1),
            ParamSpec("slow", "장기 이평", "int", 60, 20, 240, 5),
        ],
    },
    "모멘텀": {
        "cls": MomentumStrategy,
        "params": [
            ParamSpec("lookback", "모멘텀 기간", "int", 120, 20, 250, 10),
            ParamSpec("top_n", "보유 종목수", "int", 3, 1, 10, 1),
            ParamSpec("skip", "최근 제외일", "int", 20, 0, 40, 5),
        ],
    },
    "RSI": {
        "cls": RsiStrategy,
        "params": [
            ParamSpec("period", "RSI 기간", "int", 14, 5, 30, 1),
            ParamSpec("oversold", "과매도 기준", "float", 30, 10, 45, 1),
            ParamSpec("overbought", "과매수 기준", "float", 70, 55, 90, 1),
        ],
    },
    "평균회귀": {
        "cls": MeanReversionStrategy,
        "params": [
            ParamSpec("window", "측정 기간", "int", 20, 5, 60, 1),
            ParamSpec("entry_z", "진입 z-score", "float", -1.0, -3.0, -0.2, 0.1),
        ],
    },
    "리스크패리티": {
        "cls": RiskParityStrategy,
        "params": [
            ParamSpec("window", "변동성 기간", "int", 60, 20, 120, 5),
        ],
    },
    "60일선 추세추종": {
        "cls": Ma60TrendStrategy,
        "params": [
            ParamSpec("slope_lookback", "기울기 기간", "int", 5, 1, 20, 1),
            ParamSpec("require_rising", "상승 조건 요구", "bool", True),
        ],
    },
}


def build_strategy(name: str, params: dict):
    """전략명 + 파라미터로 전략 인스턴스 생성."""
    spec = STRATEGY_SPECS[name]
    valid_keys = {p.key for p in spec["params"]}
    kwargs = {k: v for k, v in params.items() if k in valid_keys}
    return spec["cls"](**kwargs)


def load_price_panel(tickers: list[str], start: str, end: str) -> pd.DataFrame:
    """종목 가격 패널 로드 (전 종목 데이터 있는 구간만)."""
    prices = load_prices(tickers, start, end).dropna()
    return prices


@dataclass
class BacktestOutput:
    summary: dict
    equity: pd.Series
    drawdown: pd.Series
    benchmark_equity: pd.Series | None
    turnover_mean: float
    final_equity: float
    ma60_table: pd.DataFrame = field(default_factory=pd.DataFrame)


def _drawdown(equity: pd.Series) -> pd.Series:
    return equity / equity.cummax() - 1


def run_single(
    prices: pd.DataFrame,
    strategy,
    cost: CostModel,
    use_ma60_filter: bool = False,
    benchmark: pd.Series | None = None,
) -> BacktestOutput:
    """단일 전략 백테스트 실행 후 표시용 산출물 반환."""
    weights = strategy.generate_weights(prices)
    if use_ma60_filter:
        weights = apply_ma60_filter(weights, prices, require_rising=True)

    res = run_backtest(prices, weights, cost=cost)

    bench_eq = None
    if benchmark is not None:
        bret = benchmark.reindex(prices.index).pct_change().fillna(0.0)
        bench_eq = (1 + bret).cumprod()

    return BacktestOutput(
        summary=metrics.summary(res.returns),
        equity=res.equity,
        drawdown=_drawdown(res.equity),
        benchmark_equity=bench_eq,
        turnover_mean=float(res.turnover.mean()),
        final_equity=res.final_equity,
        ma60_table=analyze_ma60(prices),
    )


# 워크포워드용 파라미터 그리드 (조합 수를 적게 유지해 웹에서도 빠르게)
WF_GRIDS: dict[str, dict] = {
    "이동평균 교차 (SMA)": {"fast": [5, 10, 20, 30], "slow": [40, 60, 90, 120]},
    "모멘텀": {"lookback": [60, 120, 180], "top_n": [2, 3, 5]},
    "RSI": {"period": [9, 14, 21], "oversold": [25, 30, 35]},
    "평균회귀": {"window": [10, 20, 30], "entry_z": [-1.5, -1.0, -0.5]},
    "리스크패리티": {"window": [40, 60, 90]},
    "60일선 추세추종": {"slope_lookback": [3, 5, 10]},
}


@dataclass
class WalkForwardView:
    oos_summary: dict
    oos_equity: pd.Series
    folds: pd.DataFrame
    is_sharpe_mean: float
    oos_sharpe_mean: float
    degradation: float


def run_walkforward(
    prices: pd.DataFrame,
    strat_name: str,
    cost: CostModel,
    train_days: int = 504,
    test_days: int = 126,
) -> WalkForwardView:
    """워크포워드 검증: 인샘플 최적화 → 아웃샘플 적용을 굴려가며 반복.

    IS/OOS 샤프 격차(degradation)가 크면 과최적화 신호. 데이터가 부족하면 예외.
    """
    grid = WF_GRIDS[strat_name]
    cls = STRATEGY_SPECS[strat_name]["cls"]
    wf = walk_forward(cls, grid, prices, train_days=train_days, test_days=test_days, cost=cost)
    if len(wf.oos_returns) == 0:
        raise ValueError(
            f"워크포워드 구간이 부족합니다. 최소 {train_days + test_days}거래일 이상 필요 "
            f"(현재 {len(prices)}일). 기간을 늘리세요."
        )
    folds = pd.DataFrame(wf.folds)
    oos_eq = (1 + wf.oos_returns).cumprod()
    is_mean = float(folds["is_sharpe"].mean())
    oos_mean = float(folds["oos_sharpe"].mean())
    return WalkForwardView(
        oos_summary=metrics.summary(wf.oos_returns),
        oos_equity=oos_eq,
        folds=folds,
        is_sharpe_mean=is_mean,
        oos_sharpe_mean=oos_mean,
        degradation=is_mean - oos_mean,
    )


def run_comparison(
    prices: pd.DataFrame,
    cost: CostModel,
    use_ma60_filter: bool = False,
) -> pd.DataFrame:
    """모든 전략을 기본 파라미터로 백테스트해 성과표 반환."""
    rows = []
    for name, spec in STRATEGY_SPECS.items():
        defaults = {p.key: p.default for p in spec["params"]}
        strat = build_strategy(name, defaults)
        w = strat.generate_weights(prices)
        if use_ma60_filter:
            w = apply_ma60_filter(w, prices, require_rising=True)
        res = run_backtest(prices, w, cost=cost)
        s = metrics.summary(res.returns)
        rows.append({
            "전략": name,
            "CAGR": s["CAGR"], "Sharpe": s["Sharpe"], "Sortino": s["Sortino"],
            "MDD": s["MDD"], "Calmar": s["Calmar"], "최종배수": res.final_equity,
        })
    return pd.DataFrame(rows).set_index("전략").sort_values("CAGR", ascending=False)

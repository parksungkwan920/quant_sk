"""백테스트 결과 시각화 및 HTML 리포트 생성.

- plot_performance: 자산곡선 + 낙폭(drawdown) 차트를 PNG로 저장
- make_html_report: 지표 테이블 + 차트를 묶은 단일 HTML 파일 생성

matplotlib는 한글 폰트 설정을 시도하되, 실패해도 동작하도록 fallback 한다.
"""
from __future__ import annotations

import base64
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # GUI 없는 환경에서 파일 저장 전용
import matplotlib.pyplot as plt
import pandas as pd

from .backtest import BacktestResult
from . import metrics


def _set_korean_font() -> None:
    """윈도우 기본 한글 폰트(Malgun Gothic) 설정 시도."""
    try:
        matplotlib.rcParams["font.family"] = "Malgun Gothic"
        matplotlib.rcParams["axes.unicode_minus"] = False
    except Exception:
        pass


def _drawdown(equity: pd.Series) -> pd.Series:
    peak = equity.cummax()
    return equity / peak - 1


def plot_performance(
    result: BacktestResult,
    benchmark_returns: pd.Series | None = None,
    title: str = "Backtest",
    out_path: str = "performance.png",
) -> str:
    """자산곡선과 낙폭을 2단 차트로 그려 PNG 저장. 파일 경로 반환."""
    _set_korean_font()

    fig, (ax1, ax2) = plt.subplots(
        2, 1, figsize=(11, 7), height_ratios=[3, 1], sharex=True
    )

    # 상단: 자산곡선
    ax1.plot(result.equity.index, result.equity.values, label="전략", linewidth=1.5)
    if benchmark_returns is not None:
        bench_eq = (1 + benchmark_returns.reindex(result.equity.index).fillna(0)).cumprod()
        ax1.plot(bench_eq.index, bench_eq.values, label="벤치마크",
                 linewidth=1.2, alpha=0.7, linestyle="--")
    ax1.set_title(f"{title} - 자산곡선", fontsize=13)
    ax1.set_ylabel("누적 자산 (시작=1.0)")
    ax1.legend(loc="upper left")
    ax1.grid(True, alpha=0.3)

    # 하단: 낙폭 (음영)
    dd = _drawdown(result.equity)
    ax2.fill_between(dd.index, dd.values, 0, color="crimson", alpha=0.4)
    ax2.set_ylabel("낙폭")
    ax2.set_title("Drawdown", fontsize=11)
    ax2.grid(True, alpha=0.3)

    fig.tight_layout()
    fig.savefig(out_path, dpi=120)
    plt.close(fig)
    return out_path


def _img_to_base64(path: str) -> str:
    data = Path(path).read_bytes()
    return base64.b64encode(data).decode("ascii")


def make_html_report(
    result: BacktestResult,
    strategy_name: str,
    benchmark_returns: pd.Series | None = None,
    out_path: str = "report.html",
) -> str:
    """지표 테이블 + 성과 차트를 묶은 HTML 리포트 생성. 파일 경로 반환."""
    chart_path = plot_performance(
        result, benchmark_returns, title=strategy_name,
        out_path="_report_chart.png",
    )
    chart_b64 = _img_to_base64(chart_path)

    s = metrics.summary(result.returns)
    bench_s = metrics.summary(benchmark_returns) if benchmark_returns is not None else None

    def pct(x: float) -> str:
        return f"{x:.2%}"

    def num(x: float) -> str:
        return f"{x:.2f}"

    # 지표 테이블 행 구성
    metric_defs = [
        ("CAGR", "CAGR", pct),
        ("연변동성", "연변동성", pct),
        ("Sharpe", "Sharpe", num),
        ("Sortino", "Sortino", num),
        ("MDD", "MDD", pct),
        ("Calmar", "Calmar", num),
        ("승률", "승률", pct),
    ]
    rows_html = ""
    for label, key, fmt in metric_defs:
        strat_val = fmt(s[key])
        bench_val = fmt(bench_s[key]) if bench_s else "-"
        rows_html += (
            f"<tr><td>{label}</td><td class='num'>{strat_val}</td>"
            f"<td class='num'>{bench_val}</td></tr>"
        )

    final_mult = result.final_equity
    avg_turnover = result.turnover.mean()

    html = f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<title>{strategy_name} 백테스트 리포트</title>
<style>
  body {{ font-family: 'Malgun Gothic', sans-serif; margin: 40px; color: #1a1a1a; background:#fafafa; }}
  h1 {{ font-size: 22px; border-bottom: 2px solid #333; padding-bottom: 8px; }}
  .meta {{ color:#666; font-size:13px; margin-bottom:24px; }}
  table {{ border-collapse: collapse; margin: 16px 0; background:#fff; }}
  th, td {{ border: 1px solid #ddd; padding: 8px 16px; text-align: left; font-size:14px; }}
  th {{ background: #f0f0f0; }}
  td.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  .chart {{ margin-top: 24px; }}
  .chart img {{ max-width: 100%; border:1px solid #ddd; background:#fff; }}
  .footer {{ color:#999; font-size:12px; margin-top:32px; }}
</style>
</head>
<body>
  <h1>{strategy_name} 백테스트 리포트</h1>
  <div class="meta">
    기간: {result.equity.index[0].date()} ~ {result.equity.index[-1].date()} ·
    최종자산 {final_mult:.2f}배 · 평균회전율 {avg_turnover:.2%}/일
  </div>

  <table>
    <thead><tr><th>지표</th><th class="num">전략</th><th class="num">벤치마크</th></tr></thead>
    <tbody>{rows_html}</tbody>
  </table>

  <div class="chart">
    <img src="data:image/png;base64,{chart_b64}" alt="performance chart">
  </div>

  <div class="footer">
    ※ 본 리포트는 리서치/백테스트용이며, 과거 성과가 미래 수익을 보장하지 않습니다.
  </div>
</body>
</html>"""

    Path(out_path).write_text(html, encoding="utf-8")
    return out_path

"""대시보드 HTML 생성기.

dashboard_data.json을 읽어
- dashboard.html         : 브라우저에서 바로 열 수 있는 standalone 페이지
- widget_fragment.html   : 채팅 인라인 위젯용 조각(doctype/head/body 없음, 데이터 경량화)
을 생성한다. 데이터는 HTML에 임베드하므로 오프라인에서도 동작(Chart.js만 CDN).
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = json.loads((HERE / "dashboard_data.json").read_text(encoding="utf-8"))

# 위젯에 표시할 자산곡선 (가독성 위해 4개만), 분기 샘플링
CURVE_KEYS = ["모멘텀", "리스크패리티", "평균회귀", "KOSPI(벤치마크)"]
CURVE_COLORS = {
    "모멘텀": "#378ADD",
    "리스크패리티": "#1D9E75",
    "평균회귀": "#E24B4A",
    "KOSPI(벤치마크)": "#888780",
}
CURVE_DASH = {"모멘텀": [], "리스크패리티": [6, 4], "평균회귀": [2, 3], "KOSPI(벤치마크)": [8, 4]}

# 60일선 신호 → 색상 램프(밝은 배경, 진한 글자)
SIGNAL_STYLE = {
    "강세": ("#E1F5EE", "#0F6E56"),
    "중립": ("#FAEEDA", "#854F0B"),
    "반등주의": ("#E6F1FB", "#185FA5"),
    "약세": ("#FCEBEB", "#A32D2D"),
}


def _sample(arr, step=3):
    return [arr[i] for i in range(0, len(arr), step)]


def _signal_key(sig: str) -> str:
    for k in SIGNAL_STYLE:
        if sig.startswith(k):
            return k
    return "약세"


def build_fragment() -> str:
    perf = DATA["performance"]
    dates_q = _sample(DATA["dates"])
    curves_q = {k: _sample(DATA["equity_curves"][k]) for k in CURVE_KEYS}

    best_cagr = max(perf, key=lambda p: p["cagr"])
    best_sharpe = max(perf, key=lambda p: p["sharpe"])

    # 차트용 데이터
    bar_labels = [p["name"] for p in perf]
    bar_values = [p["cagr"] for p in perf]

    chart_payload = {
        "barLabels": bar_labels,
        "barValues": bar_values,
        "dates": dates_q,
        "curves": [
            {"name": k, "data": curves_q[k], "color": CURVE_COLORS[k], "dash": CURVE_DASH[k]}
            for k in CURVE_KEYS
        ],
    }

    # 메트릭 카드
    cards = [
        ("분석 종목", f"{DATA['universe_size']}종목"),
        ("분석 기간", "2018–2024"),
        ("최고 CAGR", f"{best_cagr['name']} {best_cagr['cagr']:+.1f}%"),
        ("최고 Sharpe", f"{best_sharpe['sharpe']:.2f}"),
    ]
    card_html = "".join(
        f'<div style="background:var(--color-background-secondary);border-radius:var(--border-radius-md);padding:1rem">'
        f'<div style="font-size:13px;color:var(--color-text-secondary)">{label}</div>'
        f'<div style="font-size:20px;font-weight:500;margin-top:4px">{val}</div></div>'
        for label, val in cards
    )

    # 막대 범례
    bar_legend = (
        '<div style="display:flex;gap:16px;font-size:12px;color:var(--color-text-secondary);margin-bottom:8px">'
        '<span style="display:flex;align-items:center;gap:4px"><span style="width:10px;height:10px;border-radius:2px;background:#1D9E75"></span>플러스 수익</span>'
        '<span style="display:flex;align-items:center;gap:4px"><span style="width:10px;height:10px;border-radius:2px;background:#E24B4A"></span>마이너스 수익</span>'
        "</div>"
    )

    # 라인 범례
    line_legend = '<div style="display:flex;flex-wrap:wrap;gap:14px;font-size:12px;color:var(--color-text-secondary);margin-bottom:8px">'
    for k in CURVE_KEYS:
        line_legend += (
            f'<span style="display:flex;align-items:center;gap:4px">'
            f'<span style="width:14px;height:3px;background:{CURVE_COLORS[k]}"></span>{k}</span>'
        )
    line_legend += "</div>"

    # 60일선 진단 카드
    diag_html = ""
    for d in DATA["ma60_diagnosis"]:
        key = _signal_key(d["signal"])
        bg, fg = SIGNAL_STYLE[key]
        gap = d["gap"]
        diag_html += (
            f'<div style="border:0.5px solid var(--color-border-tertiary);border-radius:var(--border-radius-md);padding:10px 12px">'
            f'<div style="display:flex;justify-content:space-between;align-items:center">'
            f'<span style="font-weight:500;font-size:14px">{d["name"]}</span>'
            f'<span style="background:{bg};color:{fg};font-size:11px;padding:2px 8px;border-radius:var(--border-radius-md)">{key}</span></div>'
            f'<div style="font-size:12px;color:var(--color-text-secondary);margin-top:6px">'
            f'현재가 {d["price"]:,} · 60일선 {d["ma60"]:,}<br>이격도 {gap:+.1f}%</div></div>'
        )

    # 시스템 구조 카드
    modules = [
        ("ti-database", "데이터", "FinanceDataReader · 캐싱 · 스크리너"),
        ("ti-chart-candle", "백테스트 엔진", "벡터화 · 룩어헤드 차단 · 한국식 비용"),
        ("ti-bulb", "전략 6종", "모멘텀·RSI·60일선·리스크패리티 등"),
        ("ti-plug-connected", "실시간 브로커", "한국투자 · 키움 (동일 인터페이스)"),
    ]
    mod_html = ""
    for icon, title, desc in modules:
        mod_html += (
            f'<div style="border:0.5px solid var(--color-border-tertiary);border-radius:var(--border-radius-lg);padding:1rem">'
            f'<div style="display:flex;align-items:center;gap:8px;margin-bottom:6px">'
            f'<i class="ti {icon}" style="font-size:20px;color:var(--color-text-secondary)" aria-hidden="true"></i>'
            f'<span style="font-weight:500;font-size:15px">{title}</span></div>'
            f'<div style="font-size:13px;color:var(--color-text-secondary)">{desc}</div></div>'
        )

    # 실시간 트레이딩 패널
    safety = ["모의투자 기본", "미리보기(dry-run) 기본", "매도 우선 정렬",
              "단일주문 상한", "데이터 충분성 검사", "감사 로그"]
    safety_html = "".join(
        f'<span style="background:var(--color-background-secondary);color:var(--color-text-secondary);'
        f'font-size:12px;padding:4px 10px;border-radius:var(--border-radius-md)">'
        f'<i class="ti ti-shield-check" style="font-size:14px;vertical-align:-2px;margin-right:4px" aria-hidden="true"></i>{s}</span>'
        for s in safety
    )

    def h3(text):
        return f'<h3 style="font-size:16px;font-weight:500;margin:1.75rem 0 0.75rem">{text}</h3>'

    frag = f"""<h2 class="sr-only">한국 주식 퀀트 백테스팅·실시간 트레이딩 시스템 대시보드: 전략 6종의 성과, 자산곡선, 60일선 추세 진단, 시스템 구조 요약</h2>
<div style="padding:1rem 0;font-family:var(--font-sans);line-height:1.6">
  <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:12px">{card_html}</div>

  {h3("전략별 연복리수익 (CAGR, 2018–2024)")}
  {bar_legend}
  <div style="position:relative;width:100%;height:300px"><canvas id="barC" role="img" aria-label="전략별 CAGR 막대그래프"></canvas></div>

  {h3("자산곡선 (시작=1.0, 거래비용 반영)")}
  {line_legend}
  <div style="position:relative;width:100%;height:300px"><canvas id="lineC" role="img" aria-label="전략별 자산곡선 추이"></canvas></div>

  {h3(f"60일선 추세 진단 ({DATA['as_of']} 기준)")}
  <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px">{diag_html}</div>

  {h3("시스템 구조")}
  <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px">{mod_html}</div>

  {h3("실시간 트레이딩 안전장치")}
  <div style="display:flex;flex-wrap:wrap;gap:8px">{safety_html}</div>
</div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.js"></script>
<script>
(function(){{
  var D = {json.dumps(chart_payload, ensure_ascii=False)};
  new Chart(document.getElementById('barC'), {{
    type:'bar',
    data:{{labels:D.barLabels,datasets:[{{data:D.barValues,
      backgroundColor:D.barValues.map(function(v){{return v>=0?'#1D9E75':'#E24B4A';}})}}]}},
    options:{{responsive:true,maintainAspectRatio:false,plugins:{{legend:{{display:false}}}},
      scales:{{y:{{ticks:{{callback:function(v){{return v+'%';}}}}}},
        x:{{ticks:{{autoSkip:false,maxRotation:40,minRotation:20,font:{{size:11}}}}}}}}}}
  }});
  new Chart(document.getElementById('lineC'), {{
    type:'line',
    data:{{labels:D.dates,datasets:D.curves.map(function(c){{
      return {{label:c.name,data:c.data,borderColor:c.color,borderDash:c.dash,
        borderWidth:2,pointRadius:0,tension:0.15}};}})}},
    options:{{responsive:true,maintainAspectRatio:false,plugins:{{legend:{{display:false}}}},
      scales:{{x:{{ticks:{{maxTicksLimit:8,font:{{size:11}}}}}},
        y:{{ticks:{{font:{{size:11}}}}}}}}}}
  }});
}})();
</script>"""
    return frag


def build_standalone(fragment: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>한국 주식 퀀트 시스템 대시보드</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/@tabler/icons-webfont@2.47.0/tabler-icons.min.css">
<style>
  :root {{
    --color-background-primary:#fff; --color-background-secondary:#f5f4ef; --color-background-tertiary:#faf9f5;
    --color-text-primary:#1a1a1a; --color-text-secondary:#6b6a64; --color-text-tertiary:#9b9a92;
    --color-border-tertiary:rgba(0,0,0,0.12); --color-border-secondary:rgba(0,0,0,0.22);
    --font-sans:'Malgun Gothic','Segoe UI',sans-serif;
    --border-radius-md:8px; --border-radius-lg:12px;
  }}
  body {{ background:var(--color-background-tertiary); color:var(--color-text-primary);
    max-width:920px; margin:0 auto; padding:24px; font-family:var(--font-sans); }}
  h1 {{ font-size:22px; font-weight:500; }}
  h3 {{ color:var(--color-text-primary); }}
  .sr-only {{ position:absolute; width:1px; height:1px; overflow:hidden; clip:rect(0 0 0 0); }}
  .topbar {{ display:flex; justify-content:space-between; align-items:baseline; border-bottom:2px solid #333; padding-bottom:10px; }}
  .topbar .meta {{ font-size:13px; color:var(--color-text-secondary); }}
</style>
</head>
<body>
  <div class="topbar">
    <h1>한국 주식 퀀트 시스템</h1>
    <span class="meta">백테스트 · 60일선 차트분석 · 실시간 트레이딩(KIS·키움)</span>
  </div>
  {fragment}
  <p style="color:var(--color-text-tertiary);font-size:12px;margin-top:2rem">
    ※ 리서치용. 과거 성과가 미래 수익을 보장하지 않습니다. 거래비용·세금은 한국 시장 기준 가정값.
  </p>
</body>
</html>"""


if __name__ == "__main__":
    frag = build_fragment()
    (HERE / "widget_fragment.html").write_text(frag, encoding="utf-8")
    (HERE / "dashboard.html").write_text(build_standalone(frag), encoding="utf-8")
    print(f"생성: {HERE/'dashboard.html'}")
    print(f"생성: {HERE/'widget_fragment.html'} ({len(frag):,} bytes)")

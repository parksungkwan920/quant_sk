"""인터랙티브 백테스트 웹앱 (Streamlit).

실행:
    streamlit run web/app.py

종목·기간·전략·파라미터를 사이드바에서 고르면 서버에서 실시간으로 백테스트가 돈다.
순수 로직은 backtest_service.py에 있고, 여기서는 UI/표시만 담당한다.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

# 자격증명 브리지: 클라우드(st.secrets)에 넣은 값을 환경변수로도 노출
# → account_service는 로컬(환경변수)/클라우드(Secrets) 양쪽에서 동일하게 동작.
try:
    for _k, _v in st.secrets.items():
        if isinstance(_v, str):
            os.environ.setdefault(_k, _v)
except Exception:
    pass  # secrets 파일이 없으면 무시 (로컬 환경변수 사용)

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine import CostModel  # noqa: E402
import backtest_service as svc  # noqa: E402
import account_service as acct  # noqa: E402

st.set_page_config(page_title="한국 주식 퀀트 백테스터", page_icon="📈", layout="wide")


@st.cache_data(show_spinner="가격 데이터 불러오는 중...")
def cached_prices(tickers: tuple[str, ...], start: str, end: str) -> pd.DataFrame:
    """가격 패널 캐싱 (같은 입력은 재조회 안 함)."""
    return svc.load_price_panel(list(tickers), start, end)


def render_sidebar():
    st.sidebar.header("백테스트 설정")

    # 종목 선택
    codes = st.sidebar.multiselect(
        "종목 선택 (프리셋)",
        options=list(svc.PRESET_UNIVERSE.keys()),
        default=["005930", "000660", "035420", "035720", "005380"],
        format_func=lambda c: f"{svc.PRESET_UNIVERSE[c]} ({c})",
    )
    custom = st.sidebar.text_input("종목코드 직접 추가 (쉼표 구분)", "")
    if custom.strip():
        codes = codes + [c.strip() for c in custom.split(",") if c.strip()]

    # 기간
    col1, col2 = st.sidebar.columns(2)
    start = col1.date_input("시작일", pd.Timestamp("2018-01-01")).strftime("%Y-%m-%d")
    end = col2.date_input("종료일", pd.Timestamp("2024-12-31")).strftime("%Y-%m-%d")

    # 전략 + 파라미터 (스펙 기반 동적 위젯)
    strat_name = st.sidebar.selectbox("전략", list(svc.STRATEGY_SPECS.keys()))
    st.sidebar.caption("전략 파라미터")
    params = {}
    for p in svc.STRATEGY_SPECS[strat_name]["params"]:
        if p.kind == "bool":
            params[p.key] = st.sidebar.checkbox(p.label, value=bool(p.default))
        elif p.kind == "int":
            params[p.key] = st.sidebar.slider(
                p.label, int(p.min), int(p.max), int(p.default), int(p.step))
        else:  # float
            params[p.key] = st.sidebar.slider(
                p.label, float(p.min), float(p.max), float(p.default), float(p.step))

    # 옵션
    use_ma60 = st.sidebar.checkbox("60일선 추세필터 적용", value=False,
                                   help="60일선 위 + 상승 종목만 보유")
    use_bench = st.sidebar.checkbox("KOSPI 벤치마크 표시", value=True)

    # 거래비용
    with st.sidebar.expander("거래비용 (한국 기본값)"):
        buy = st.number_input("매수 수수료 %", 0.0, 1.0, 0.015, 0.005) / 100
        sell = st.number_input("매도 수수료 %", 0.0, 1.0, 0.015, 0.005) / 100
        tax = st.number_input("증권거래세 %", 0.0, 1.0, 0.18, 0.01) / 100
        slip = st.number_input("슬리피지 %", 0.0, 1.0, 0.10, 0.01) / 100
    cost = CostModel(buy_commission=buy, sell_commission=sell, sell_tax=tax, slippage=slip)

    run = st.sidebar.button("백테스트 실행 ▶", type="primary", width="stretch")
    return dict(codes=codes, start=start, end=end, strat_name=strat_name,
                params=params, use_ma60=use_ma60, use_bench=use_bench, cost=cost, run=run)


def show_single(cfg, prices, bench):
    strat = svc.build_strategy(cfg["strat_name"], cfg["params"])
    out = svc.run_single(prices, strat, cfg["cost"],
                         use_ma60_filter=cfg["use_ma60"], benchmark=bench)

    # 지표 카드
    s = out.summary
    c = st.columns(6)
    c[0].metric("CAGR", f"{s['CAGR']:.2%}")
    c[1].metric("Sharpe", f"{s['Sharpe']:.2f}")
    c[2].metric("Sortino", f"{s['Sortino']:.2f}")
    c[3].metric("MDD", f"{s['MDD']:.2%}")
    c[4].metric("Calmar", f"{s['Calmar']:.2f}")
    c[5].metric("최종자산", f"{out.final_equity:.2f}배")

    # 자산곡선
    st.subheader("자산곡선")
    eq_df = pd.DataFrame({cfg["strat_name"]: out.equity})
    if out.benchmark_equity is not None:
        eq_df["KOSPI"] = out.benchmark_equity
    st.line_chart(eq_df)

    # 낙폭
    st.subheader("낙폭 (Drawdown)")
    st.area_chart(out.drawdown)

    # 60일선 진단
    st.subheader("60일선 추세 진단 (최신 시점)")
    st.dataframe(out.ma60_table, width="stretch")
    st.caption(f"평균 회전율: {out.turnover_mean:.2%}/일")


def show_walkforward(cfg, prices):
    st.subheader("워크포워드 검증")
    st.caption("인샘플 2년에서 최적 파라미터를 찾고, 보지 않은 아웃샘플 6개월에 적용하는 과정을 "
               "굴려가며 반복합니다. 과최적화(curve-fitting)를 잡아내는 표준 기법입니다.")
    st.caption(f"대상 전략: **{cfg['strat_name']}** · 탐색 그리드: "
               f"{svc.WF_GRIDS.get(cfg['strat_name'], {})}")

    if not st.button("워크포워드 실행 ▶", type="primary"):
        st.info("버튼을 누르면 실행됩니다. (전략 그리드 × 폴드 수만큼 백테스트 — 수 초 소요)")
        return

    try:
        with st.spinner("워크포워드 검증 중..."):
            wf = svc.run_walkforward(prices, cfg["strat_name"], cfg["cost"])
    except Exception as e:
        st.error(str(e))
        return

    # 과최적화 진단
    c = st.columns(3)
    c[0].metric("평균 IS Sharpe", f"{wf.is_sharpe_mean:.2f}")
    c[1].metric("평균 OOS Sharpe", f"{wf.oos_sharpe_mean:.2f}")
    c[2].metric("성과 감쇠", f"{wf.degradation:.2f}",
                help="IS−OOS 격차. 클수록 과최적화 의심")

    if wf.degradation > 0.5:
        st.warning("성과 감쇠가 큽니다 (>0.5). 인샘플에 과최적화됐을 가능성이 높습니다.")
    else:
        st.success("성과 감쇠가 작습니다. 비교적 견고한 전략으로 보입니다.")

    # 종합 아웃샘플 성과
    s = wf.oos_summary
    c2 = st.columns(4)
    c2[0].metric("OOS CAGR", f"{s['CAGR']:.2%}")
    c2[1].metric("OOS Sharpe", f"{s['Sharpe']:.2f}")
    c2[2].metric("OOS MDD", f"{s['MDD']:.2%}")
    c2[3].metric("OOS Calmar", f"{s['Calmar']:.2f}")

    st.subheader("아웃샘플 자산곡선 (이어붙인 실전 추정)")
    st.line_chart(pd.DataFrame({"OOS 자산": wf.oos_equity}))

    st.subheader("폴드별 상세")
    fdf = wf.folds[["test_start", "test_end", "best_params", "is_sharpe", "oos_sharpe"]].copy()
    # best_params는 dict라 Arrow 직렬화 오류 방지를 위해 문자열로 변환
    fdf["best_params"] = fdf["best_params"].astype(str)
    fdf = fdf.rename(columns={"test_start": "OOS 시작", "test_end": "OOS 종료",
                              "best_params": "선택 파라미터", "is_sharpe": "IS Sharpe",
                              "oos_sharpe": "OOS Sharpe"})
    st.dataframe(fdf.style.format({"IS Sharpe": "{:.2f}", "OOS Sharpe": "{:.2f}"}),
                 width="stretch")


def show_account():
    st.subheader("실시간 계좌 조회 (읽기 전용)")
    st.caption("모의투자 계좌 권장. 이 패널은 잔고 조회만 하며 주문 기능은 없습니다.")

    col1, col2, col3 = st.columns([2, 1, 1])
    broker = col1.selectbox("증권사", list(acct.BROKERS.keys()))
    is_paper = col2.toggle("모의투자", value=True)
    refresh = col3.button("잔고 조회", width="stretch")

    if not acct.has_credentials(broker):
        miss = ", ".join(acct.missing_env(broker))
        st.warning(f"환경변수가 설정되지 않았습니다: {miss}")
        st.code(
            "# 예시 (모의투자 계좌)\n"
            "set KIS_APP_KEY=...\nset KIS_APP_SECRET=...\nset KIS_ACCOUNT=50012345-01\n"
            "# 또는 키움\n"
            "set KIWOOM_APP_KEY=...\nset KIWOOM_SECRET_KEY=...\nset KIWOOM_ACCOUNT=1234567890",
            language="bash",
        )
        st.info("증권사 개발자센터에서 앱키 발급 후 환경변수 설정 → 앱 재시작하면 조회됩니다.")
        return

    if not refresh:
        st.info("‘잔고 조회’ 버튼을 누르면 계좌를 불러옵니다.")
        return

    try:
        with st.spinner("계좌 조회 중..."):
            snap = acct.fetch_account(broker, is_paper)
    except Exception as e:
        st.error(f"계좌 조회 실패: {e}")
        st.caption("모의투자 계좌·자격증명·네트워크를 확인하세요. (응답 필드명은 계정/버전마다 다를 수 있음)")
        return

    c = st.columns(3)
    c[0].metric("예수금", f"{snap['cash']:,.0f}원")
    c[1].metric("주식 평가금액", f"{snap['eval']:,.0f}원")
    c[2].metric("총 자산", f"{snap['total']:,.0f}원")

    if snap["holdings"]:
        df = pd.DataFrame(snap["holdings"])
        df = df.rename(columns={"code": "종목코드", "name": "종목명", "qty": "보유수량",
                                "eval": "평가금액", "weight": "비중%"})
        st.dataframe(
            df.style.format({"평가금액": "{:,.0f}", "비중%": "{:.1f}", "보유수량": "{:,}"}),
            width="stretch",
        )
    else:
        st.info("보유 종목이 없습니다.")


def show_comparison(cfg, prices):
    st.subheader("전체 전략 비교 (기본 파라미터)")
    df = svc.run_comparison(prices, cfg["cost"], use_ma60_filter=cfg["use_ma60"])
    styled = df.style.format({
        "CAGR": "{:.2%}", "Sharpe": "{:.2f}", "Sortino": "{:.2f}",
        "MDD": "{:.2%}", "Calmar": "{:.2f}", "최종배수": "{:.2f}",
    })
    st.dataframe(styled, width="stretch")
    st.bar_chart(df["CAGR"])


def main():
    st.title("📈 한국 주식 퀀트 백테스터")
    st.caption("종목·기간·전략을 고르면 실시간으로 백테스트가 실행됩니다. (리서치용)")

    cfg = render_sidebar()

    if not cfg["codes"]:
        st.info("← 사이드바에서 종목을 1개 이상 선택하세요.")
        return

    # 실행 버튼을 누르지 않아도 첫 진입 시 한 번 보여주기 위해 세션 상태 사용
    if cfg["run"] or "ran_once" not in st.session_state:
        st.session_state["ran_once"] = True

    try:
        prices = cached_prices(tuple(cfg["codes"]), cfg["start"], cfg["end"])
    except Exception as e:
        st.error(f"가격 데이터 로드 실패: {e}")
        return

    if len(prices) < 60:
        st.warning(f"데이터가 부족합니다 (행 {len(prices)}). 기간을 늘리거나 종목을 확인하세요.")
        return

    bench = None
    if cfg["use_bench"]:
        try:
            bench = svc.load_price_panel(["KS11"], cfg["start"], cfg["end"])["KS11"]
        except Exception:
            st.warning("KOSPI 벤치마크 로드 실패 — 벤치마크 없이 진행합니다.")

    st.success(f"분석 종목 {len(prices.columns)}개 · 거래일 {len(prices)}일 · "
               f"{prices.index[0].date()} ~ {prices.index[-1].date()}")

    tab1, tab2, tab3, tab4 = st.tabs(["단일 전략", "전략 비교", "워크포워드", "실시간 계좌"])
    with tab1:
        show_single(cfg, prices, bench)
    with tab2:
        show_comparison(cfg, prices)
    with tab3:
        show_walkforward(cfg, prices)
    with tab4:
        show_account()


if __name__ == "__main__":
    main()

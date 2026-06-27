"""실시간 트레이딩 실행 진입점 (KIS).

기본은 모의투자(paper) + dry_run(미리보기). 실제 발주는 의도적으로 여러 단계를
거치게 했다. 사전 준비:
    1) KIS Developers에서 앱키 발급 + (권장) 모의투자 계좌 신청
    2) 환경변수 설정:
       set KIS_APP_KEY=...
       set KIS_APP_SECRET=...
       set KIS_ACCOUNT=50012345-01

사용 단계 (권장 순서):
    python run_live.py                          # 모의 + 미리보기 (주문 안 함)
    python run_live.py --paper --execute        # 모의투자 실제 발주 (검증용)
    python run_live.py --real --execute --yes-i-understand-risk   # 실전 발주

⚠️ 실전 발주는 본인 책임. 충분히 모의투자로 검증한 뒤 사용할 것.
"""
from __future__ import annotations

import argparse
import sys

from broker import (
    KisClient, KisConfig, KiwoomClient, KiwoomConfig, LiveTrader, RunnerConfig,
)
from strategies import RsiStrategy, MomentumStrategy, SmaCrossStrategy

UNIVERSE = ["005930", "000660", "035420", "035720", "005380"]


def build_client(broker: str, is_paper: bool):
    """증권사 선택에 따라 클라이언트 생성 (환경변수에서 자격증명 로드)."""
    if broker == "kis":
        return KisClient(KisConfig.from_env(is_paper=is_paper))
    if broker == "kiwoom":
        return KiwoomClient(KiwoomConfig.from_env(is_paper=is_paper))
    raise ValueError(f"알 수 없는 증권사: {broker}")


def build_strategy(name: str):
    if name == "rsi":
        return RsiStrategy()
    if name == "momentum":
        return MomentumStrategy(top_n=3)
    if name == "sma":
        return SmaCrossStrategy()
    raise ValueError(name)


def main() -> None:
    p = argparse.ArgumentParser(description="실시간 트레이딩 러너 (KIS/키움)")
    p.add_argument("--broker", default="kis", choices=["kis", "kiwoom"],
                   help="증권사 선택 (기본: kis)")
    p.add_argument("--strategy", default="rsi", choices=["rsi", "momentum", "sma"])
    p.add_argument("--real", action="store_true", help="실전투자 도메인 사용 (기본: 모의)")
    p.add_argument("--paper", action="store_true", help="모의투자 도메인 사용 (기본값)")
    p.add_argument("--execute", action="store_true", help="실제 발주 (미지정 시 미리보기)")
    p.add_argument("--yes-i-understand-risk", action="store_true",
                   help="실전+실제발주 시 필수 확인 플래그")
    p.add_argument("--max-order-pct", type=float, default=0.20)
    p.add_argument("--ma60-filter", action="store_true",
                   help="60일선 추세필터 적용 (60일선 위+상승 종목만 보유)")
    args = p.parse_args()

    is_paper = not args.real  # --real 없으면 모의

    # 안전장치: 실전 + 실제발주는 명시적 위험 확인 플래그 필수
    if args.real and args.execute and not args.yes_i_understand_risk:
        print("거부: 실전 실제발주에는 --yes-i-understand-risk 플래그가 필요합니다.")
        print("      먼저 모의투자(--paper --execute)로 충분히 검증하세요.")
        sys.exit(1)

    try:
        client = build_client(args.broker, is_paper)
    except Exception as e:
        print(f"설정 오류: {e}")
        sys.exit(1)

    strategy = build_strategy(args.strategy)
    runner = LiveTrader(client, strategy, RunnerConfig(
        universe=UNIVERSE, max_order_pct=args.max_order_pct,
        use_ma60_filter=args.ma60_filter,
    ))

    mode = "모의투자" if is_paper else "★실전투자★"
    action = "실제발주" if args.execute else "미리보기(dry-run)"
    broker_name = {"kis": "한국투자증권", "kiwoom": "키움증권"}[args.broker]
    print(f"[{broker_name} / {mode} / {action}] 전략={strategy.name}\n")

    dry_run = not args.execute
    plan = runner.rebalance(dry_run=dry_run, ignore_market_hours=dry_run)

    print(f"총자산: {plan.equity:,.0f}원")
    print(f"목표가중치: {dict((k, round(v, 3)) for k, v in plan.target_weights.items())}")
    if plan.orders:
        print("주문 계획:")
        for o in plan.orders:
            print(f"  {o.side.upper():4} {o.ticker} x{o.qty}주  @~{o.ref_price:,.0f}  ({o.reason})")
    else:
        print("주문 계획: 없음 (목표와 현재 보유 일치)")
    if plan.skipped:
        print("생략/차단:")
        for s in plan.skipped:
            print(f"  - {s}")

    if dry_run:
        print("\n※ 미리보기입니다. 실제 주문은 발생하지 않았습니다.")
        print("  실제 발주: --execute (모의는 --paper, 실전은 --real --yes-i-understand-risk)")
    else:
        print(f"\n발주 완료. 상세 내역은 .cache/trade_audit.log 참고.")


if __name__ == "__main__":
    main()

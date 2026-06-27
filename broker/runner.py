"""실시간 트레이딩 러너 — 전략 시그널을 KIS 주문으로 연결.

설계 원칙 (라이브 트레이딩의 핵심 함정 방지)
1. Reconcile-and-diff: 목표가중치를 바로 주문으로 바꾸지 않는다. 매 사이클마다
   (a) 실제 잔고 조회 → (b) 목표 보유수량 계산 → (c) 현재 보유와의 '차이'만 주문.
   재시작 시 중복매수·체결 후 desync를 막고, 부분체결도 다음 사이클에 자가복구된다.
2. 백테스트와 동일한 시그널 타이밍: '마지막 완성된 일봉'까지의 데이터로 가중치를
   계산한다(장 마감 후 1일 1회 실행 권장). 장중 미완성 가격을 종가로 쓰면 백테스트와
   조용히 괴리된다.
3. 안전장치: 러너 자체 dry_run 기본 True / 장 운영시간 체크 / 단일주문 상한(계산·시그널
   버그 차단) / 모든 의도·실행 주문 audit 로그.

⚠️ 실제 발주(dry_run=False)는 반드시 모의투자에서 충분히 검증한 뒤, 본인 책임 하에.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from broker.base import Broker
from broker.kis_client import KisError
from strategies.base import Strategy

KST = ZoneInfo("Asia/Seoul")
AUDIT_LOG = Path(__file__).resolve().parent.parent / ".cache" / "trade_audit.log"


@dataclass
class RunnerConfig:
    """러너 동작 설정."""

    universe: list[str]                  # 거래 대상 종목코드
    lookback_days: int = 400             # 시그널 계산용 가격 조회 기간(캘린더일).
    #                                      모멘텀(skip20+lookback120=141영업일) 등도
    #                                      여유있게 커버하도록 넉넉히 설정.
    max_order_pct: float = 0.20          # 단일 주문 한도 (총자산 대비, 버그 차단용)
    min_order_amount: int = 10_000       # 이 금액 미만 차이는 주문 생략 (자투리 방지)
    order_type: str = "market"           # 'market' 또는 'limit'
    use_ma60_filter: bool = False        # 60일선 추세필터 적용 (위+상승 종목만 보유)
    min_data_rows: int = 60              # 시그널 산출에 필요한 최소 가격 행 수.
    #                                      이보다 적으면 '데이터 오류'로 보고 거래 보류.


def _now_kst() -> datetime:
    return datetime.now(KST)


def is_market_open(now: datetime | None = None) -> bool:
    """한국 주식 정규장 운영시간 여부 (평일 09:00~15:30, KST).

    공휴일은 고려하지 않으므로 참고용. 정확한 휴장일은 KIS/거래소 캘린더 확인 필요.
    """
    now = now or _now_kst()
    if now.weekday() >= 5:  # 토/일
        return False
    t = now.time()
    return t >= datetime.strptime("09:00", "%H:%M").time() and \
        t <= datetime.strptime("15:30", "%H:%M").time()


def _audit(record: dict) -> None:
    """주문 의도/실행 내역을 1줄 JSON으로 append."""
    AUDIT_LOG.parent.mkdir(exist_ok=True)
    record = {"ts": _now_kst().isoformat(), **record}
    with AUDIT_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


@dataclass
class PlannedOrder:
    ticker: str
    side: str            # 'buy' | 'sell'
    qty: int
    ref_price: float     # 사이징에 쓴 기준가
    reason: str = ""


@dataclass
class RebalancePlan:
    equity: float
    target_weights: dict[str, float]
    orders: list[PlannedOrder] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


class LiveTrader:
    """전략 → KIS 주문 연결 러너."""

    def __init__(self, client: Broker, strategy: Strategy, config: RunnerConfig):
        self.client = client
        self.strategy = strategy
        self.cfg = config

    # -------------------------------------------------------- 잔고/자산 파싱
    def _read_account(self) -> tuple[float, dict[str, int]]:
        """(총자산, {종목코드: 보유수량}) 반환.

        총자산 = 예수금 + 보유종목 평가금액 합. KIS 응답 필드명은 문서 대조 권장:
        output2.dnca_tot_amt(예수금), output1[].pdno/hldg_qty/evlu_amt.
        """
        bal = self.client.get_balance()
        cash = float(bal["summary"].get("dnca_tot_amt", 0) or 0)

        holdings: dict[str, int] = {}
        holdings_value = 0.0
        for h in bal["holdings"]:
            code = h.get("pdno")
            qty = int(float(h.get("hldg_qty", 0) or 0))
            if code and qty > 0:
                holdings[code] = qty
                holdings_value += float(h.get("evlu_amt", 0) or 0)

        equity = cash + holdings_value
        return equity, holdings

    # -------------------------------------------------------- 목표 가중치
    def _target_weights(self) -> dict[str, float]:
        """마지막 완성 일봉까지의 데이터로 종목별 목표가중치(최신 행) 산출.

        데이터 충분성 검사가 여기서 이뤄진다(데이터가 있는 유일한 지점). 데이터가
        부족/누락이면 거래를 보류(raise)한다. 반대로 '데이터는 충분한데 결과가 전부 0'인
        경우는 정당한 현금화 신호(예: 60일선 필터가 하락장에서 모두 청산)로 보고 그대로
        존중한다 — 이 둘을 구분하는 것이 핵심.
        """
        from data import load_prices  # 지연 import (네트워크 의존)

        end = _now_kst().strftime("%Y-%m-%d")
        start = (pd.Timestamp(end) - pd.Timedelta(days=self.cfg.lookback_days)).strftime("%Y-%m-%d")
        prices = load_prices(self.cfg.universe, start, end, use_cache=False).dropna()

        # 데이터 충분성 검사 (데이터 오류 ≠ 정당한 현금신호)
        if prices.empty or len(prices) < self.cfg.min_data_rows:
            raise KisError(
                f"가격 데이터 부족(행 {len(prices)} < 최소 {self.cfg.min_data_rows}). "
                "데이터 오류 가능성으로 거래를 보류합니다."
            )
        missing = [t for t in self.cfg.universe if t not in prices.columns]
        if missing:
            raise KisError(f"일부 종목 데이터 누락: {missing}. 거래를 보류합니다.")

        weights = self.strategy.generate_weights(prices)

        # 60일선 추세필터: 차트분석 원칙(60일선 중시)을 실거래에도 반영
        if self.cfg.use_ma60_filter:
            from engine.indicators import apply_ma60_filter
            weights = apply_ma60_filter(weights, prices, require_rising=True)

        last = weights.iloc[-1]  # 가장 최근(완성된 일봉) 목표가중치
        return {k: float(v) for k, v in last.items()}

    # -------------------------------------------------------- 계획 수립
    def plan_rebalance(self) -> RebalancePlan:
        """주문을 실행하지 않고 reconcile-and-diff 계획만 수립.

        데이터 오류로 인한 오발주는 _target_weights의 데이터 충분성 검사에서 차단된다.
        검사를 통과한 '전부 0' 목표는 정당한 현금화 신호로 보고 보유분을 매도한다.
        """
        equity, holdings = self._read_account()
        targets = self._target_weights()
        plan = RebalancePlan(equity=equity, target_weights=targets)

        for ticker in self.cfg.universe:
            weight = targets.get(ticker, 0.0)
            ref_price = float(self.client.get_price(ticker)["price"])
            if ref_price <= 0:
                plan.skipped.append(f"{ticker}: 가격조회 실패")
                continue

            target_value = weight * equity
            target_shares = math.floor(target_value / ref_price)
            current_shares = holdings.get(ticker, 0)
            delta = target_shares - current_shares

            if delta == 0:
                continue

            order_value = abs(delta) * ref_price
            # 자투리 주문 생략
            if order_value < self.cfg.min_order_amount:
                plan.skipped.append(f"{ticker}: 주문금액 {order_value:,.0f}원 < 최소금액")
                continue
            # 안전장치: 단일 주문이 총자산 대비 과도하면 차단 (계산/시그널 버그 방어)
            if equity > 0 and order_value > self.cfg.max_order_pct * equity:
                plan.skipped.append(
                    f"{ticker}: 주문금액 {order_value:,.0f}원이 한도({self.cfg.max_order_pct:.0%}) 초과 → 차단"
                )
                continue

            plan.orders.append(PlannedOrder(
                ticker=ticker,
                side="buy" if delta > 0 else "sell",
                qty=abs(delta),
                ref_price=ref_price,
                reason=f"목표 {target_shares}주 - 보유 {current_shares}주",
            ))

        # 매도를 매수보다 먼저 실행: 당일 매도대금으로 매수 자금을 충당해
        # 예수금 부족(insufficient funds) 거부를 방지한다.
        plan.orders.sort(key=lambda o: 0 if o.side == "sell" else 1)
        return plan

    # -------------------------------------------------------- 실행
    def rebalance(
        self,
        dry_run: bool = True,
        ignore_market_hours: bool = False,
    ) -> RebalancePlan:
        """리밸런싱 실행. dry_run=True(기본)면 계획만, False면 실제 발주.

        dry_run=False라도 장 운영시간이 아니면 거부(ignore_market_hours=True로 우회).
        매도는 매수보다 먼저 발주된다(plan_rebalance에서 정렬).
        """
        if not dry_run and not ignore_market_hours and not is_market_open():
            raise KisError("정규장 운영시간이 아닙니다. (ignore_market_hours=True로 우회 가능)")

        plan = self.plan_rebalance()
        _audit({
            "event": "plan",
            "dry_run": dry_run,
            "equity": plan.equity,
            "orders": [vars(o) for o in plan.orders],
            "skipped": plan.skipped,
        })

        for o in plan.orders:
            result = self.client.order_cash(
                ticker=o.ticker, qty=o.qty, side=o.side,
                price=int(o.ref_price), order_type=self.cfg.order_type,
                dry_run=dry_run,
            )
            _audit({"event": "order", "dry_run": dry_run, "order": vars(o), "result": result})

        return plan

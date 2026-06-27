"""LiveTrader reconcile-and-diff 로직 검증 (네트워크/실주문 없음).

가짜 클라이언트로 잔고·시세를 주입하고, 목표 대비 '차이만' 주문하는지,
안전장치(단일주문 상한/자투리 생략)가 작동하는지, 재실행 시 자가복구되는지 확인.
"""
from broker.runner import LiveTrader, RunnerConfig


class FakeClient:
    """KisClient 대역. plan_rebalance가 쓰는 메서드만 구현."""

    def __init__(self, cash, holdings, prices):
        self._cash = cash
        self._holdings = holdings          # {code: (qty, evlu_amt)}
        self._prices = prices              # {code: price}
        self.orders = []

    def get_balance(self):
        return {
            "summary": {"dnca_tot_amt": str(self._cash)},
            "holdings": [
                {"pdno": c, "hldg_qty": str(q), "evlu_amt": str(v)}
                for c, (q, v) in self._holdings.items()
            ],
        }

    def get_price(self, ticker):
        return {"price": self._prices.get(ticker, 0)}

    def order_cash(self, ticker, qty, side, price, order_type, dry_run):
        self.orders.append((side, ticker, qty, dry_run))
        return {"dry_run": dry_run, "order": {"ticker": ticker, "qty": qty, "side": side}}


def make_trader(client, weights):
    cfg = RunnerConfig(universe=["005930", "000660"], max_order_pct=0.20)
    trader = LiveTrader(client, strategy=None, config=cfg)
    # 네트워크 의존 _target_weights를 고정값으로 대체
    trader._target_weights = lambda: weights
    return trader


# 시나리오: 예수금 60만, 005930 5주(평가 40만) 보유 → 총자산 100만
client = FakeClient(
    cash=600_000,
    holdings={"005930": (5, 400_000)},
    prices={"005930": 80_000, "000660": 200_000},
)
trader = make_trader(client, {"005930": 0.5, "000660": 0.5})
plan = trader.plan_rebalance()

print(f"총자산: {plan.equity:,.0f}원")
for o in plan.orders:
    print(f"  주문: {o.side} {o.ticker} x{o.qty}주 ({o.reason})")
for s in plan.skipped:
    print(f"  생략: {s}")

# 검증
# 005930: 목표 500,000/80,000=6주, 보유 5주 → +1 매수 (주문액 8만, 한도 20만 이내)
# 000660: 목표 500,000/200,000=2주, 보유 0주 → +2 매수 (주문액 40만 > 한도 20만 → 차단)
assert len(plan.orders) == 1, f"주문 1건 기대, 실제 {len(plan.orders)}"
assert plan.orders[0].ticker == "005930" and plan.orders[0].side == "buy"
assert plan.orders[0].qty == 1, f"1주 기대, 실제 {plan.orders[0].qty}"
assert any("000660" in s and "차단" in s for s in plan.skipped), "000660 안전장치 차단 누락"
print("PASS: 차이(delta)만 주문 + 안전장치 상한 차단 작동")

# 자가복구: 005930이 목표 6주로 채워진 뒤 재실행 → 005930 추가주문 없어야
client2 = FakeClient(
    cash=120_000,
    holdings={"005930": (6, 480_000), "000660": (2, 400_000)},
    prices={"005930": 80_000, "000660": 200_000},
)
trader2 = make_trader(client2, {"005930": 0.5, "000660": 0.5})
plan2 = trader2.plan_rebalance()
# 총자산 = 12만+48만+40만=100만. 목표 각 50만.
# 005930 목표 6주=보유6주 → delta 0. 000660 목표 2주=보유2주 → delta 0.
assert len(plan2.orders) == 0, f"재실행 시 주문 0 기대, 실제 {len(plan2.orders)}"
print("PASS: 목표 도달 후 재실행 시 중복주문 없음 (자가복구)")

# dry_run 전파: rebalance(dry_run=True)면 order_cash가 dry_run=True로 호출
trader.rebalance(dry_run=True, ignore_market_hours=True)
assert all(o[3] is True for o in client.orders), "dry_run 전파 실패"
print("PASS: dry_run 플래그가 주문까지 전파됨")

# 매도-우선 정렬: 매수 종목(005930)이 매도 종목(000660)보다 유니버스 앞에 있어도
# 매도가 먼저 나가야 한다 (당일 매도대금으로 매수 충당).
from broker.runner import RunnerConfig as RC
client3 = FakeClient(
    cash=100_000,
    holdings={"000660": (2, 400_000)},   # 매도 대상 (목표 0)
    prices={"005930": 80_000, "000660": 200_000},
)
cfg3 = RC(universe=["005930", "000660"], max_order_pct=1.0)  # 가드 영향 배제
trader3 = LiveTrader(client3, strategy=None, config=cfg3)
trader3._target_weights = lambda: {"005930": 1.0, "000660": 0.0}
plan3 = trader3.plan_rebalance()
sides = [o.side for o in plan3.orders]
assert sides and sides[0] == "sell", f"매도 우선 실패: {sides}"
assert "buy" in sides, f"매수 누락: {sides}"
print(f"PASS: 매도 우선 정렬 (실행순서={sides})")

# 정당한 현금화: 데이터 충분 + 목표 전부 0(예: 60일선 필터 하락장) → 보유분 매도(현금화)
from broker.kis_client import KisError
client4 = FakeClient(
    cash=100_000,
    holdings={"005930": (5, 400_000)},
    prices={"005930": 80_000, "000660": 200_000},
)
cfg4 = RC(universe=["005930", "000660"], max_order_pct=1.0)  # 청산은 상한 넘기 쉬움
trader4 = LiveTrader(client4, strategy=None, config=cfg4)
trader4._target_weights = lambda: {"005930": 0.0, "000660": 0.0}  # 데이터검사 통과로 가정
plan4 = trader4.plan_rebalance()
assert any(o.side == "sell" for o in plan4.orders), "현금화 신호인데 매도 미발생"
print("PASS: 데이터 충분+전부 0은 정당한 현금화로 매도 실행 (60일선 필터 동작)")

# 데이터 충분성 가드: load_prices가 짧은 데이터를 주면 _target_weights가 거래 보류
import data as data_mod
import pandas as _pd
from strategies import Ma60TrendStrategy

orig_load = data_mod.load_prices
short_idx = _pd.date_range("2024-01-01", periods=10, freq="B")  # 10행(<60) 부족
data_mod.load_prices = lambda *a, **k: _pd.DataFrame(
    {"005930": range(10), "000660": range(10)}, index=short_idx, dtype=float)
trader5 = LiveTrader(client4, strategy=Ma60TrendStrategy(),
                     config=RC(universe=["005930", "000660"]))
try:
    trader5._target_weights()
    raise AssertionError("데이터 부족인데 보류되지 않음")
except KisError:
    print("PASS: 데이터 부족 시 거래 보류 (데이터 오류 ≠ 현금신호)")
finally:
    data_mod.load_prices = orig_load

# 60일선 필터 하락장 통합 검증: 전 종목이 하락 추세면 필터가 전부 0 → 현금화로 매도
down_idx = _pd.date_range("2023-01-01", periods=120, freq="B")
declining = _pd.DataFrame(
    {"005930": [100 - i * 0.4 for i in range(120)],
     "000660": [100 - i * 0.4 for i in range(120)]},
    index=down_idx)
data_mod.load_prices = lambda *a, **k: declining
trader6 = LiveTrader(client4, strategy=Ma60TrendStrategy(),
                     config=RC(universe=["005930", "000660"], use_ma60_filter=True,
                               max_order_pct=1.0))
tw = trader6._target_weights()
assert sum(abs(v) for v in tw.values()) <= 1e-9, f"하락장인데 목표 0 아님: {tw}"
plan6 = trader6.plan_rebalance()
assert any(o.side == "sell" for o in plan6.orders), "하락장 현금화 매도 미발생"
data_mod.load_prices = orig_load
print("PASS: 60일선 필터 하락장 → 전 종목 청산(현금화) 정상 작동")

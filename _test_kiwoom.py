"""키움 클라이언트 검증 (네트워크 호출 없음).

- dry_run 주문이 인증/발주 없이 미리보기만 반환하는지
- 모의/실전 도메인 분기
- 키움 포맷 숫자 파싱(_digits_to_int)
- 러너와의 인터페이스 호환(Broker Protocol 만족)
"""
from broker import KiwoomClient, KiwoomConfig, Broker
from broker.kiwoom_client import _digits_to_int, TRDE_MARKET, TRDE_LIMIT

cfg = KiwoomConfig(app_key="D", secret_key="D", account="1234567890", is_paper=True)
client = KiwoomClient(cfg)

# 도메인 분기
assert cfg.domain == "https://mockapi.kiwoom.com", cfg.domain
assert KiwoomConfig("D", "D", "1", is_paper=False).domain == "https://api.kiwoom.com"

# 키움 포맷 숫자 파싱
assert _digits_to_int("+5,000") == 5000
assert _digits_to_int("-0012300") == 12300
assert _digits_to_int(None) == 0
assert _digits_to_int("") == 0
print("PASS: 키움 숫자 포맷 파싱(_digits_to_int)")

# trde_tp 코드
assert TRDE_MARKET == "3" and TRDE_LIMIT == "0"

# dry_run 주문: 인증/네트워크 없이 미리보기만
res = client.order_cash("005930", qty=10, side="buy", order_type="market", dry_run=True)
assert res["dry_run"] is True
assert res["order"]["broker"] == "kiwoom"
assert res["order"]["ticker"] == "005930"
assert client._token is None, "dry_run인데 인증 발생!"
print("PASS: dry_run은 인증/발주 없이 미리보기만 반환")

# Broker Protocol 호환 (러너에 그대로 꽂힘)
assert isinstance(client, Broker), "Broker 인터페이스 불충족"
print("PASS: 키움 클라이언트가 Broker 인터페이스 만족 → 동일 러너 사용 가능")

# 실제로 러너에 주입해 reconcile-and-diff가 도는지 (가짜 잔고/시세 주입)
from broker.runner import LiveTrader, RunnerConfig

client._token = "FAKE"  # 인증 우회
client._token_expire = 9e18
client.get_balance = lambda: {"summary": {"dnca_tot_amt": "600000"},
                              "holdings": [{"pdno": "005930", "hldg_qty": "5", "evlu_amt": "400000"}]}
client.get_price = lambda t: {"price": {"005930": 80000, "000660": 200000}[t]}

trader = LiveTrader(client, strategy=None, config=RunnerConfig(universe=["005930", "000660"]))
trader._target_weights = lambda: {"005930": 0.5, "000660": 0.5}
plan = trader.plan_rebalance()
print(f"PASS: 키움 클라이언트로 러너 동작 (총자산 {plan.equity:,.0f}원, 주문 {len(plan.orders)}건)")
for o in plan.orders:
    print(f"   {o.side} {o.ticker} x{o.qty}")

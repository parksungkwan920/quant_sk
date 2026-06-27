"""KIS 클라이언트 안전장치 검증 (네트워크 호출 없음).

- 더미 자격증명으로 생성
- dry_run 주문이 실제 발주/인증 없이 미리보기만 반환하는지 확인
- 계좌번호 파싱(cano/acnt_prdt_cd), 모의/실전 도메인·TR_ID 분기 확인
"""
from broker import KisClient, KisConfig

cfg = KisConfig(app_key="DUMMY", app_secret="DUMMY", account="50012345-01", is_paper=True)
client = KisClient(cfg)

# 계좌 파싱
assert cfg.cano == "50012345", cfg.cano
assert cfg.acnt_prdt_cd == "01", cfg.acnt_prdt_cd
assert cfg.domain.endswith(":29443"), cfg.domain  # 모의투자 도메인

# TR_ID 분기 (모의)
assert client._tr_id("order_buy") == "VTTC0802U"
assert client._tr_id("order_sell") == "VTTC0801U"

# 실전 전환 시 TR_ID
real = KisClient(KisConfig("D", "D", "50012345-01", is_paper=False))
assert real._tr_id("order_buy") == "TTTC0802U"
assert real.cfg.domain.endswith(":9443")

# dry_run 주문: 네트워크/인증 없이 미리보기만
result = client.order_cash("005930", qty=10, side="buy", order_type="market", dry_run=True)
assert result["dry_run"] is True
assert result["order"]["ticker"] == "005930"
assert result["order"]["qty"] == 10
assert client._token is None, "dry_run인데 인증이 발생함!"  # 인증 안 일어나야 함

print("PASS: dry_run은 인증/발주 없이 미리보기만 반환")
print("PASS: 모의/실전 도메인·TR_ID 분기 정상")
print(f"미리보기 예시: {result}")

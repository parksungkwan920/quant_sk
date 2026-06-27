"""account_service 검증 (네트워크/자격증명 불필요)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "web"))

import account_service as acct


class FakeClient:
    """get_balance만 흉내내는 대역 (KIS/키움 정규화 형태)."""
    def get_balance(self):
        return {
            "summary": {"dnca_tot_amt": "300000"},
            "holdings": [
                {"pdno": "005930", "hldg_qty": "10", "evlu_amt": "500000"},
                {"pdno": "000660", "hldg_qty": "2", "evlu_amt": "200000"},
                {"pdno": "035420", "hldg_qty": "0", "evlu_amt": "0"},  # 0주 → 제외
            ],
        }


snap = acct.fetch_account("한국투자증권 (KIS)", is_paper=True, client=FakeClient())

assert snap["cash"] == 300000, snap["cash"]
assert snap["eval"] == 700000, snap["eval"]
assert snap["total"] == 1_000_000, snap["total"]
assert len(snap["holdings"]) == 2, "0주 종목이 제외되지 않음"
# 평가금액 내림차순 정렬 + 종목명 매핑
assert snap["holdings"][0]["code"] == "005930"
assert snap["holdings"][0]["name"] == "삼성전자"
# 비중 계산 (50만 / 100만 = 50%)
assert abs(snap["holdings"][0]["weight"] - 50.0) < 1e-6, snap["holdings"][0]["weight"]
print("PASS: 잔고 정규화 (예수금/평가/총자산/비중/0주제외/정렬)")

# 자격증명 미설정 감지
import os
for e in acct.BROKERS["키움증권"]["env"]:
    os.environ.pop(e, None)
assert not acct.has_credentials("키움증권")
assert set(acct.missing_env("키움증권")) == set(acct.BROKERS["키움증권"]["env"])
print("PASS: 자격증명 미설정 감지")

# 안전성: account_service에 주문 함수가 없어야 함
import inspect
src = inspect.getsource(acct)
assert "order_cash" not in src, "계좌 서비스에 주문 코드가 포함됨!"
print("PASS: 주문 기능 없음 (읽기 전용 보장)")
print("\nPASS: account_service 전체 정상")

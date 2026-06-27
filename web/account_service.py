"""실시간 계좌 조회 서비스 (읽기 전용).

KIS/키움 클라이언트의 get_balance()만 사용한다. 주문 기능은 일절 포함하지 않는다
(웹 패널에서 실수 발주를 원천 차단). 자격증명은 환경변수에서 읽는다.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from broker import KisClient, KisConfig, KiwoomClient, KiwoomConfig  # noqa: E402
from backtest_service import PRESET_UNIVERSE  # noqa: E402

BROKERS = {
    "한국투자증권 (KIS)": {
        "key": "kis",
        "env": ["KIS_APP_KEY", "KIS_APP_SECRET", "KIS_ACCOUNT"],
    },
    "키움증권": {
        "key": "kiwoom",
        "env": ["KIWOOM_APP_KEY", "KIWOOM_SECRET_KEY", "KIWOOM_ACCOUNT"],
    },
}


def has_credentials(broker_label: str) -> bool:
    """해당 증권사 환경변수가 모두 설정됐는지."""
    return all(os.environ.get(e) for e in BROKERS[broker_label]["env"])


def missing_env(broker_label: str) -> list[str]:
    return [e for e in BROKERS[broker_label]["env"] if not os.environ.get(e)]


def _build_client(broker_label: str, is_paper: bool):
    key = BROKERS[broker_label]["key"]
    if key == "kis":
        return KisClient(KisConfig.from_env(is_paper=is_paper))
    return KiwoomClient(KiwoomConfig.from_env(is_paper=is_paper))


def fetch_account(broker_label: str, is_paper: bool, client=None) -> dict:
    """계좌 스냅샷 조회.

    반환: {'cash', 'eval', 'total', 'holdings':[{code,name,qty,eval,weight}]}
    client 인자를 주면(테스트용) 그대로 사용하고, 없으면 환경변수로 생성한다.
    """
    if client is None:
        client = _build_client(broker_label, is_paper)

    bal = client.get_balance()
    cash = float(bal["summary"].get("dnca_tot_amt", 0) or 0)

    holdings = []
    total_eval = 0.0
    for h in bal.get("holdings", []):
        code = (h.get("pdno") or "").strip()
        qty = int(float(h.get("hldg_qty", 0) or 0))
        ev = float(h.get("evlu_amt", 0) or 0)
        if not code or qty <= 0:
            continue
        holdings.append({"code": code, "name": PRESET_UNIVERSE.get(code, code),
                         "qty": qty, "eval": ev})
        total_eval += ev

    total = cash + total_eval
    # 비중(평가금액 + 현금 기준)
    for h in holdings:
        h["weight"] = (h["eval"] / total * 100) if total > 0 else 0.0

    holdings.sort(key=lambda x: x["eval"], reverse=True)
    return {"cash": cash, "eval": total_eval, "total": total, "holdings": holdings}

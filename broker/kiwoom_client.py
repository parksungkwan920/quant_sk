"""키움증권(Kiwoom) REST API 클라이언트.

KisClient와 '동일한 인터페이스'(authenticate / get_price / get_balance / order_cash)로
구현해, 기존 LiveTrader 러너에 그대로 꽂아 쓸 수 있다.

⚠️ 중요 (검증 상태)
- 인증(api-id au10001, /oauth2/token)·주문(/api/dostk/ordr, 매수 kt10000/매도 kt10001,
  필드 stk_cd/ord_qty/ord_uv/trde_tp/dmst_stex_tp)·잔고(kt00018)·시세(ka10001)·
  일봉차트(ka10081)·도메인은 공식 가이드/래퍼로 대조 검증함.
  (출처: openapi.kiwoom.com, github.com/younghwan91/kiwoom-rest-api)
- 다만 라이브 API 호출은 미검증이며, 응답 JSON의 정확한 '필드명/포맷'은 계정·버전에
  따라 다를 수 있다. 특히 잔고(kt00018)의 보유수량/평가금액/예수금 키, 현재가(cur_prc)
  포맷(부호·콤마 포함 가능)은 첫 연동 시 실제 응답으로 반드시 확인할 것.
- trde_tp(거래구분) 코드는 출처에 따라 '0'/'00'로 엇갈린다. 기본은 '0'(보통)·'3'(시장가)로
  두되, 본인 계정의 kt10000 사양과 대조할 것.

자격증명(환경변수):
    KIWOOM_APP_KEY, KIWOOM_SECRET_KEY, KIWOOM_ACCOUNT
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path

import requests

from .kis_client import KisError  # 공통 예외 재사용

REAL_DOMAIN = "https://api.kiwoom.com"
PAPER_DOMAIN = "https://mockapi.kiwoom.com"
TOKEN_CACHE = Path(__file__).resolve().parent.parent / ".cache" / "kiwoom_token.json"

# 거래구분 코드 (※ 본인 계정 kt10000 사양과 대조 권장: '0'/'00' 출처 엇갈림)
TRDE_LIMIT = "0"   # 보통(지정가)
TRDE_MARKET = "3"  # 시장가

# api-id
API_TOKEN = "au10001"
API_ORDER_BUY = "kt10000"
API_ORDER_SELL = "kt10001"
API_BALANCE = "kt00018"   # 계좌평가잔고내역요청
API_STOCK_INFO = "ka10001"  # 주식기본정보요청 (현재가 cur_prc 포함)

# 엔드포인트 경로
EP_TOKEN = "/oauth2/token"
EP_ORDER = "/api/dostk/ordr"
EP_BALANCE = "/api/dostk/acnt"
EP_STKINFO = "/api/dostk/stkinfo"


@dataclass
class KiwoomConfig:
    """키움 접속 설정. account는 계좌번호(하이픈 허용)."""

    app_key: str
    secret_key: str
    account: str
    is_paper: bool = True

    @classmethod
    def from_env(cls, is_paper: bool = True) -> "KiwoomConfig":
        key = os.environ.get("KIWOOM_APP_KEY")
        secret = os.environ.get("KIWOOM_SECRET_KEY")
        account = os.environ.get("KIWOOM_ACCOUNT")
        if not (key and secret and account):
            raise KisError(
                "환경변수 KIWOOM_APP_KEY / KIWOOM_SECRET_KEY / KIWOOM_ACCOUNT 가 필요합니다."
            )
        return cls(app_key=key, secret_key=secret, account=account, is_paper=is_paper)

    @property
    def domain(self) -> str:
        return PAPER_DOMAIN if self.is_paper else REAL_DOMAIN

    @property
    def acnt_no(self) -> str:
        return self.account.replace("-", "")


def _digits_to_int(value: str | int | None) -> int:
    """'+5,000', '-0012300' 등 키움 포맷 문자열에서 정수 절댓값 추출."""
    if value is None:
        return 0
    if isinstance(value, int):
        return abs(value)
    m = re.sub(r"[^0-9]", "", str(value))
    return int(m) if m else 0


class KiwoomClient:
    """키움 REST API 클라이언트 (KisClient와 동일 인터페이스)."""

    def __init__(self, config: KiwoomConfig):
        self.cfg = config
        self._token: str | None = None
        self._token_expire: float = 0.0
        self._session = requests.Session()

    # ------------------------------------------------------------------ 인증
    def _load_cached_token(self) -> bool:
        if not TOKEN_CACHE.exists():
            return False
        try:
            data = json.loads(TOKEN_CACHE.read_text(encoding="utf-8"))
        except Exception:
            return False
        if data.get("domain") != self.cfg.domain or data.get("app_key") != self.cfg.app_key:
            return False
        if time.time() >= data.get("expire", 0) - 60:
            return False
        self._token = data["token"]
        self._token_expire = data["expire"]
        return True

    def _save_token(self) -> None:
        TOKEN_CACHE.parent.mkdir(exist_ok=True)
        TOKEN_CACHE.write_text(json.dumps({
            "domain": self.cfg.domain,
            "app_key": self.cfg.app_key,
            "token": self._token,
            "expire": self._token_expire,
        }), encoding="utf-8")

    def authenticate(self) -> str:
        """접근토큰 발급(또는 캐시 재사용)."""
        if self._token and time.time() < self._token_expire - 60:
            return self._token
        if self._load_cached_token():
            return self._token  # type: ignore[return-value]

        url = f"{self.cfg.domain}{EP_TOKEN}"
        body = {
            "grant_type": "client_credentials",
            "appkey": self.cfg.app_key,
            "secretkey": self.cfg.secret_key,
        }
        headers = {"content-type": "application/json;charset=UTF-8", "api-id": API_TOKEN}
        resp = self._session.post(url, json=body, headers=headers, timeout=10)
        data = self._parse(resp)
        token = data.get("token") or data.get("access_token")
        if not token:
            raise KisError(f"키움 토큰 발급 실패: {data}")
        self._token = token
        # expires_dt(YYYYMMDDHHMMSS) 제공 시 파싱, 없으면 보수적으로 12시간
        self._token_expire = self._parse_expire(data.get("expires_dt"))
        self._save_token()
        return token

    @staticmethod
    def _parse_expire(expires_dt: str | None) -> float:
        if expires_dt and len(str(expires_dt)) == 14:
            try:
                return time.mktime(time.strptime(str(expires_dt), "%Y%m%d%H%M%S"))
            except Exception:
                pass
        return time.time() + 12 * 3600

    def _headers(self, api_id: str) -> dict:
        return {
            "content-type": "application/json;charset=UTF-8",
            "authorization": f"Bearer {self.authenticate()}",
            "api-id": api_id,
            "cont-yn": "N",
            "next-key": "",
        }

    @staticmethod
    def _parse(resp: requests.Response) -> dict:
        if resp.status_code != 200:
            raise KisError(f"HTTP {resp.status_code}: {resp.text}")
        try:
            data = resp.json()
        except Exception as e:
            raise KisError(f"응답 파싱 실패: {resp.text}") from e
        # 키움은 return_code(0=정상) 또는 rt_cd 형태로 결과코드 제공
        rc = data.get("return_code", data.get("rt_cd"))
        if rc not in (None, 0, "0"):
            raise KisError(f"키움 API 오류: {data.get('return_msg') or data.get('msg1')} | {data}")
        return data

    # ------------------------------------------------------------------ 조회
    def get_price(self, ticker: str) -> dict:
        """현재가 조회 (주식기본정보 ka10001). {'price': int, 'raw': {...}}."""
        url = f"{self.cfg.domain}{EP_STKINFO}"
        body = {"stk_cd": ticker}
        resp = self._session.post(url, json=body, headers=self._headers(API_STOCK_INFO), timeout=10)
        data = self._parse(resp)
        # 현재가 필드명은 cur_prc로 알려져 있으나 계정/버전 확인 필요
        cur = data.get("cur_prc")
        if cur is None:
            output = data.get("output") or data.get("stk_info") or {}
            cur = output.get("cur_prc") if isinstance(output, dict) else None
        return {"price": _digits_to_int(cur), "raw": data}

    def get_balance(self) -> dict:
        """잔고 조회 (계좌평가잔고내역 kt00018).

        KisClient.get_balance와 동일한 정규화 형태로 반환:
            {'summary': {'dnca_tot_amt': 예수금}, 'holdings': [{'pdno','hldg_qty','evlu_amt'}]}
        ⚠️ 키움 응답 필드명은 계정/버전마다 다를 수 있어 후보키를 순차 탐색한다. 실제
        응답으로 검증 후 매핑을 확정할 것.
        """
        url = f"{self.cfg.domain}{EP_BALANCE}"
        body = {
            "qry_tp": "1",          # 조회구분 (사양 확인 권장)
            "dmst_stex_tp": "KRX",
        }
        resp = self._session.post(url, json=body, headers=self._headers(API_BALANCE), timeout=10)
        data = self._parse(resp)

        # 보유종목 리스트: 후보 키 탐색
        rows = (data.get("acnt_evlt_remn_indv_tot")
                or data.get("output1")
                or data.get("stk_acnt_evlt_prst")
                or [])
        holdings = []
        for r in rows:
            code = (r.get("stk_cd") or r.get("pdno") or "").replace("A", "")  # 키움은 'A005930' 형태일 수 있음
            qty = _digits_to_int(r.get("rmnd_qty") or r.get("hldg_qty"))
            evlu = _digits_to_int(r.get("evlt_amt") or r.get("evlu_amt"))
            if code and qty > 0:
                holdings.append({"pdno": code, "hldg_qty": str(qty), "evlu_amt": str(evlu)})

        # 예수금: kt00018 응답 또는 별도 필드. 후보 키 탐색.
        cash = _digits_to_int(
            data.get("prsm_dpst_aset_amt")   # 추정예수금
            or data.get("dnca_tot_amt")
            or data.get("entr")              # 예수금
        )
        return {"summary": {"dnca_tot_amt": str(cash)}, "holdings": holdings}

    # ------------------------------------------------------------------ 주문
    def order_cash(
        self,
        ticker: str,
        qty: int,
        side: str,
        price: int = 0,
        order_type: str = "market",
        dry_run: bool = True,
    ) -> dict:
        """현금 주문 (매수/매도). KisClient.order_cash와 동일 시그니처.

        dry_run=True(기본)면 발주하지 않고 미리보기만 반환.
        """
        if side not in ("buy", "sell"):
            raise ValueError("side는 'buy' 또는 'sell'")
        if qty <= 0:
            raise ValueError("qty는 1 이상")

        trde_tp = TRDE_MARKET if order_type == "market" else TRDE_LIMIT
        ord_uv = "0" if order_type == "market" else str(int(price))

        body = {
            "dmst_stex_tp": "KRX",        # 국내거래소구분
            "stk_cd": ticker,
            "ord_qty": str(int(qty)),
            "ord_uv": ord_uv,             # 주문단가 (시장가는 0)
            "trde_tp": trde_tp,           # 거래구분
        }

        preview = {
            "broker": "kiwoom",
            "side": side,
            "ticker": ticker,
            "qty": qty,
            "order_type": order_type,
            "price": price if order_type == "limit" else "시장가",
            "is_paper": self.cfg.is_paper,
        }

        # === 안전장치: 기본은 미리보기, 실제 발주 안 함 ===
        if dry_run:
            return {"dry_run": True, "order": preview}

        api_id = API_ORDER_BUY if side == "buy" else API_ORDER_SELL
        url = f"{self.cfg.domain}{EP_ORDER}"
        resp = self._session.post(url, json=body, headers=self._headers(api_id), timeout=10)
        data = self._parse(resp)
        return {"dry_run": False, "order": preview, "response": data}

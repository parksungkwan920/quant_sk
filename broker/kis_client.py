"""한국투자증권(KIS) OpenAPI 클라이언트.

국내주식 시세조회 / 잔고조회 / 현금주문을 감싼 얇은 래퍼.

⚠️ 중요
- 엔드포인트 경로와 TR_ID는 본 작성 시점 기준이며, KIS Developers 공식 문서와
  반드시 대조 검증할 것 (KIS는 사양을 갱신함). 문서: https://apiportal.koreainvestment.com
- 기본값은 '모의투자(paper)' 도메인이다. 실전 전환은 KisConfig(is_paper=False) 명시 필요.
- 주문 함수는 dry_run=True가 기본이다. 실제 발주는 호출자가 dry_run=False를
  명시적으로 넘겨야 하며, 본인 책임 하에 실행한다.

자격증명은 환경변수에서 읽는 것을 권장:
    KIS_APP_KEY, KIS_APP_SECRET, KIS_ACCOUNT (예: '50012345-01' 또는 '5001234501')
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

import requests


# 도메인 (포트 포함)
REAL_DOMAIN = "https://openapi.koreainvestment.com:9443"
PAPER_DOMAIN = "https://openapivts.koreainvestment.com:29443"

# 토큰 캐시 파일 (KIS는 토큰 발급을 분당 1회로 제한 → 재사용 필수)
TOKEN_CACHE = Path(__file__).resolve().parent.parent / ".cache" / "kis_token.json"


class KisError(RuntimeError):
    """KIS API 호출 실패."""


@dataclass
class KisConfig:
    """KIS 접속 설정.

    account 형식: '계좌8자리-상품2자리' (예: '50012345-01'). 하이픈 없이도 허용.
    is_paper=True 면 모의투자 도메인/모의 TR_ID 사용.
    """

    app_key: str
    app_secret: str
    account: str
    is_paper: bool = True

    @classmethod
    def from_env(cls, is_paper: bool = True) -> "KisConfig":
        key = os.environ.get("KIS_APP_KEY")
        secret = os.environ.get("KIS_APP_SECRET")
        account = os.environ.get("KIS_ACCOUNT")
        if not (key and secret and account):
            raise KisError(
                "환경변수 KIS_APP_KEY / KIS_APP_SECRET / KIS_ACCOUNT 가 필요합니다."
            )
        return cls(app_key=key, app_secret=secret, account=account, is_paper=is_paper)

    @property
    def domain(self) -> str:
        return PAPER_DOMAIN if self.is_paper else REAL_DOMAIN

    @property
    def cano(self) -> str:
        """계좌번호 앞 8자리."""
        return self.account.replace("-", "")[:8]

    @property
    def acnt_prdt_cd(self) -> str:
        """계좌상품코드 2자리 (없으면 '01')."""
        digits = self.account.replace("-", "")
        return digits[8:10] if len(digits) >= 10 else "01"


# 거래 TR_ID (모의/실전 구분). 매수=02, 매도=01.
_TR = {
    "order_buy":  {"real": "TTTC0802U", "paper": "VTTC0802U"},
    "order_sell": {"real": "TTTC0801U", "paper": "VTTC0801U"},
    "balance":    {"real": "TTTC8434R", "paper": "VTTC8434R"},
    # 시세조회는 실전/모의 공통
    "price":      {"real": "FHKST01010100", "paper": "FHKST01010100"},
}


class KisClient:
    """KIS OpenAPI 클라이언트."""

    def __init__(self, config: KisConfig):
        self.cfg = config
        self._token: str | None = None
        self._token_expire: float = 0.0
        self._session = requests.Session()

    # ------------------------------------------------------------------ 인증
    def _tr_id(self, key: str) -> str:
        return _TR[key]["paper" if self.cfg.is_paper else "real"]

    def _load_cached_token(self) -> bool:
        """유효한 캐시 토큰이 있으면 로드. (도메인 일치 + 만료 전)"""
        if not TOKEN_CACHE.exists():
            return False
        try:
            data = json.loads(TOKEN_CACHE.read_text(encoding="utf-8"))
        except Exception:
            return False
        if data.get("domain") != self.cfg.domain:
            return False
        if data.get("app_key") != self.cfg.app_key:
            return False
        if time.time() >= data.get("expire", 0) - 60:  # 만료 1분 전이면 폐기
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
        """접근토큰 발급(또는 캐시 재사용). access_token 반환.

        토큰 유효기간은 약 24시간. 캐시를 우선 사용해 분당 발급제한을 회피한다.
        """
        if self._token and time.time() < self._token_expire - 60:
            return self._token
        if self._load_cached_token():
            return self._token  # type: ignore[return-value]

        url = f"{self.cfg.domain}/oauth2/tokenP"
        body = {
            "grant_type": "client_credentials",
            "appkey": self.cfg.app_key,
            "appsecret": self.cfg.app_secret,
        }
        resp = self._session.post(url, json=body, timeout=10)
        data = self._parse(resp)
        token = data.get("access_token")
        if not token:
            raise KisError(f"토큰 발급 실패: {data}")
        self._token = token
        # expires_in(초) 제공 시 사용, 없으면 23시간으로 보수적 설정
        self._token_expire = time.time() + int(data.get("expires_in", 23 * 3600))
        self._save_token()
        return token

    def _headers(self, tr_id: str, hashkey: str | None = None) -> dict:
        h = {
            "content-type": "application/json; charset=utf-8",
            "authorization": f"Bearer {self.authenticate()}",
            "appkey": self.cfg.app_key,
            "appsecret": self.cfg.app_secret,
            "tr_id": tr_id,
            "custtype": "P",  # 개인
        }
        if hashkey:
            h["hashkey"] = hashkey
        return h

    def _hashkey(self, body: dict) -> str:
        """주문 body의 위변조 방지 해시 발급."""
        url = f"{self.cfg.domain}/uapi/hashkey"
        headers = {
            "content-type": "application/json; charset=utf-8",
            "appkey": self.cfg.app_key,
            "appsecret": self.cfg.app_secret,
        }
        resp = self._session.post(url, json=body, headers=headers, timeout=10)
        data = self._parse(resp)
        h = data.get("HASH")
        if not h:
            raise KisError(f"hashkey 발급 실패: {data}")
        return h

    @staticmethod
    def _parse(resp: requests.Response) -> dict:
        if resp.status_code != 200:
            raise KisError(f"HTTP {resp.status_code}: {resp.text}")
        try:
            return resp.json()
        except Exception as e:
            raise KisError(f"응답 파싱 실패: {resp.text}") from e

    # ------------------------------------------------------------------ 조회
    def get_price(self, ticker: str) -> dict:
        """국내주식 현재가 조회. {'price': int, 'raw': {...}} 반환."""
        url = f"{self.cfg.domain}/uapi/domestic-stock/v1/quotations/inquiry-price"
        params = {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": ticker}
        resp = self._session.get(url, headers=self._headers(self._tr_id("price")),
                                 params=params, timeout=10)
        data = self._parse(resp)
        if data.get("rt_cd") not in (None, "0"):
            raise KisError(f"현재가 조회 실패: {data.get('msg1')}")
        output = data.get("output", {})
        price = int(output.get("stck_prpr", 0)) if output.get("stck_prpr") else 0
        return {"price": price, "raw": output}

    def get_balance(self) -> dict:
        """주식 잔고 조회. {'holdings': [...], 'summary': {...}} 반환.

        holdings: 보유종목 리스트(종목코드/수량/평가금액 등)
        summary: 예수금/평가총액 등
        """
        url = f"{self.cfg.domain}/uapi/domestic-stock/v1/trading/inquiry-balance"
        params = {
            "CANO": self.cfg.cano,
            "ACNT_PRDT_CD": self.cfg.acnt_prdt_cd,
            "AFHR_FLPR_YN": "N",
            "OFL_YN": "",
            "INQR_DVSN": "02",
            "UNPR_DVSN": "01",
            "FUND_STTL_ICLD_YN": "N",
            "FNCG_AMT_AUTO_RDPT_YN": "N",
            "PRCS_DVSN": "00",
            "CTX_AREA_FK100": "",
            "CTX_AREA_NK100": "",
        }
        resp = self._session.get(url, headers=self._headers(self._tr_id("balance")),
                                 params=params, timeout=10)
        data = self._parse(resp)
        if data.get("rt_cd") not in (None, "0"):
            raise KisError(f"잔고 조회 실패: {data.get('msg1')}")
        return {
            "holdings": data.get("output1", []),
            "summary": (data.get("output2") or [{}])[0],
        }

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
        """현금 주문 (매수/매도).

        Parameters
        ----------
        ticker : str
            종목코드 6자리
        qty : int
            주문 수량 (> 0)
        side : str
            'buy' 또는 'sell'
        price : int
            지정가 가격. order_type='limit'일 때만 사용.
        order_type : str
            'market'(시장가, ORD_DVSN=01) 또는 'limit'(지정가, ORD_DVSN=00)
        dry_run : bool
            True(기본)면 실제 발주하지 않고 주문내역만 반환(미리보기).
            실제 발주는 호출자가 명시적으로 dry_run=False를 넘겨야 한다.

        Returns
        -------
        dict: dry_run이면 {'dry_run': True, 'order': {...}}, 실주문이면 KIS 응답.
        """
        if side not in ("buy", "sell"):
            raise ValueError("side는 'buy' 또는 'sell'")
        if qty <= 0:
            raise ValueError("qty는 1 이상")

        ord_dvsn = "01" if order_type == "market" else "00"
        ord_unpr = "0" if order_type == "market" else str(int(price))

        body = {
            "CANO": self.cfg.cano,
            "ACNT_PRDT_CD": self.cfg.acnt_prdt_cd,
            "PDNO": ticker,
            "ORD_DVSN": ord_dvsn,
            "ORD_QTY": str(int(qty)),
            "ORD_UNPR": ord_unpr,
        }

        preview = {
            "side": side,
            "ticker": ticker,
            "qty": qty,
            "order_type": order_type,
            "price": price if order_type == "limit" else "시장가",
            "is_paper": self.cfg.is_paper,
        }

        # === 안전장치: 기본은 미리보기. 실제 발주 안 함 ===
        if dry_run:
            return {"dry_run": True, "order": preview}

        tr_id = self._tr_id("order_buy" if side == "buy" else "order_sell")
        url = f"{self.cfg.domain}/uapi/domestic-stock/v1/trading/order-cash"
        hashkey = self._hashkey(body)
        resp = self._session.post(url, headers=self._headers(tr_id, hashkey=hashkey),
                                  json=body, timeout=10)
        data = self._parse(resp)
        if data.get("rt_cd") not in (None, "0"):
            raise KisError(f"주문 실패: {data.get('msg1')} | {data}")
        return {"dry_run": False, "order": preview, "response": data}

"""브로커 공통 인터페이스 (Protocol).

KisClient / KiwoomClient는 이 인터페이스를 동일하게 구현하므로, LiveTrader 러너는
어떤 증권사 클라이언트가 와도 동일하게 동작한다(브로커 교체 가능).
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class Broker(Protocol):
    """증권사 클라이언트가 만족해야 하는 최소 인터페이스."""

    def get_price(self, ticker: str) -> dict:
        """현재가 조회. {'price': int, ...} 반환."""
        ...

    def get_balance(self) -> dict:
        """잔고 조회. {'summary': {'dnca_tot_amt': ...}, 'holdings': [...]} 반환."""
        ...

    def order_cash(
        self,
        ticker: str,
        qty: int,
        side: str,
        price: int = 0,
        order_type: str = "market",
        dry_run: bool = True,
    ) -> dict:
        """현금 주문. dry_run=True면 미리보기."""
        ...

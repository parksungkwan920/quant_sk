"""전략 베이스 클래스.

새 전략은 Strategy를 상속하고 generate_weights()만 구현하면
백테스트 엔진에 그대로 투입할 수 있다.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd


class Strategy(ABC):
    """모든 전략의 추상 베이스.

    규칙: generate_weights는 '미래 정보를 쓰지 않은' 목표가중치를 반환해야 한다.
    (예: t일 가중치는 t일 종가까지의 정보로만 계산. 체결 지연은 엔진이 처리.)
    """

    name: str = "base"

    @abstractmethod
    def generate_weights(self, prices: pd.DataFrame) -> pd.DataFrame:
        """가격 DataFrame을 받아 목표가중치 DataFrame을 반환한다.

        반환 형태는 prices와 동일 (index=Date, columns=ticker).
        """
        raise NotImplementedError

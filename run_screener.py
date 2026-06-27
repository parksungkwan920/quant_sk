"""스크리너 실행 예제 — 팩터로 종목을 자동 선별한다.

사용법:
    python run_screener.py --market KOSPI --top 10
"""
from __future__ import annotations

import argparse

import pandas as pd

from data import screen


def main() -> None:
    parser = argparse.ArgumentParser(description="멀티팩터 종목 스크리너")
    parser.add_argument("--market", default="KOSPI", choices=["KOSPI", "KOSDAQ"])
    parser.add_argument("--top", type=int, default=10, help="선별 종목 수")
    parser.add_argument("--pool", type=int, default=80, help="유동성 상위 후보군 크기")
    args = parser.parse_args()

    print(f"[스크리닝] {args.market} 시장, 유동성 상위 {args.pool}개 후보 → 상위 {args.top}개 선별\n")
    result = screen(
        market=args.market,
        top_n=args.top,
        candidate_pool=args.pool,
    )

    pd.options.display.float_format = lambda x: f"{x:,.3f}"
    show = result.copy()
    show["시총(조)"] = (show["Marcap"] / 1e12).round(2)
    show["거래대금(억)"] = (show["Amount"] / 1e8).round(0)
    cols = ["Name", "score", "momentum", "low_vol", "시총(조)", "거래대금(억)"]
    print(show[cols].to_string())

    codes = list(result.index)
    print(f"\n선별 종목코드: {codes}")
    print("→ 이 리스트는 '오늘 시점' 데이터(현재 시총·생존 종목·최근 모멘텀)로 뽑은 것입니다.")
    print("  ⚠ 이대로 과거 구간 백테스트에 쓰면 생존편향+룩어헤드로 성과가 부풀려집니다.")
    print("  실전(앞으로의) 종목 선정 용도로만 사용하세요. 과거 검증은 각 시점의")
    print("  당시 상장목록으로 유니버스를 다시 구성해야 합니다(point-in-time).")


if __name__ == "__main__":
    main()

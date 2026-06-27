"""백테스트 서비스 레이어 검증 (streamlit 비의존)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "web"))

import backtest_service as svc
from engine import CostModel

prices = svc.load_price_panel(["005930", "000660", "035420", "035720", "005380"],
                              "2019-01-01", "2024-12-31")
print(f"가격 패널: {prices.shape[0]}일 x {prices.shape[1]}종목")
bench = svc.load_price_panel(["KS11"], "2019-01-01", "2024-12-31")["KS11"]
cost = CostModel()

# 모든 전략을 기본 파라미터로 단일 실행
for name, spec in svc.STRATEGY_SPECS.items():
    defaults = {p.key: p.default for p in spec["params"]}
    strat = svc.build_strategy(name, defaults)
    out = svc.run_single(prices, strat, cost, benchmark=bench)
    s = out.summary
    assert len(out.equity) == len(prices), f"{name}: 자산곡선 길이 불일치"
    assert out.benchmark_equity is not None
    assert not out.ma60_table.empty
    print(f"  [{name:16}] CAGR {s['CAGR']:+7.2%}  Sharpe {s['Sharpe']:+.2f}  최종 {out.final_equity:.2f}배")

# 60일선 필터 적용 단일 실행
strat = svc.build_strategy("모멘텀", {"lookback": 120, "top_n": 3, "skip": 20})
out_f = svc.run_single(prices, strat, cost, use_ma60_filter=True, benchmark=bench)
print(f"  [모멘텀+60일선필터] CAGR {out_f.summary['CAGR']:+.2%}")

# 전략 비교
comp = svc.run_comparison(prices, cost)
assert len(comp) == len(svc.STRATEGY_SPECS)
print(f"\n전략 비교표 ({len(comp)}개 전략), CAGR 내림차순 1위: {comp.index[0]}")

# 파라미터 변경이 결과에 반영되는지 (SMA fast 변경)
a = svc.run_single(prices, svc.build_strategy("이동평균 교차 (SMA)", {"fast": 5, "slow": 60}), cost)
b = svc.run_single(prices, svc.build_strategy("이동평균 교차 (SMA)", {"fast": 30, "slow": 60}), cost)
assert a.final_equity != b.final_equity, "파라미터 변경이 반영 안 됨"
print(f"파라미터 반영 확인: SMA fast=5 → {a.final_equity:.2f}배, fast=30 → {b.final_equity:.2f}배")
print("\nPASS: 서비스 레이어 전체 정상")

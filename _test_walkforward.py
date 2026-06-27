"""워크포워드 서비스 검증."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "web"))

import backtest_service as svc
from engine import CostModel

prices = svc.load_price_panel(["005930", "000660", "035420", "035720", "005380"],
                              "2017-01-01", "2024-12-31")
print(f"가격 패널: {len(prices)}일")
cost = CostModel()

for name in ["이동평균 교차 (SMA)", "모멘텀", "60일선 추세추종"]:
    wf = svc.run_walkforward(prices, name, cost)
    assert len(wf.folds) > 0
    assert len(wf.oos_equity) > 0
    print(f"  [{name:16}] 폴드 {len(wf.folds)}개 · IS {wf.is_sharpe_mean:+.2f} → "
          f"OOS {wf.oos_sharpe_mean:+.2f} · 감쇠 {wf.degradation:+.2f} · "
          f"OOS CAGR {wf.oos_summary['CAGR']:+.2%}")

# 데이터 부족 시 예외
short = prices.iloc[:300]
try:
    svc.run_walkforward(short, "모멘텀", cost)
    raise AssertionError("데이터 부족인데 예외 없음")
except ValueError:
    print("PASS: 데이터 부족 시 안내 예외")

print("\nPASS: 워크포워드 서비스 정상")

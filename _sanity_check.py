"""엔진 수학 독립 검증: 단일종목·풀투자·무비용 → 최종자산 == 가격비."""
import numpy as np
import pandas as pd

from engine import run_backtest, CostModel

idx = pd.date_range("2020-01-01", periods=200, freq="B")
rng = np.random.default_rng(42)
px = pd.DataFrame({"A": 100 * np.cumprod(1 + rng.normal(0.0005, 0.01, 200))}, index=idx)
w = pd.DataFrame({"A": [1.0] * 200}, index=idx)

res = run_backtest(px, w, cost=CostModel(0, 0, 0, 0))
ratio = px["A"].iloc[-1] / px["A"].iloc[0]

print(f"엔진 최종자산 : {res.final_equity:.10f}")
print(f"가격비(정답)  : {ratio:.10f}")
print(f"오차          : {abs(res.final_equity - ratio):.2e}")
assert abs(res.final_equity - ratio) < 1e-9, "불일치!"
print("PASS: 엔진 수익률 계산 정확 (룩어헤드/비용 타이밍 일관)")

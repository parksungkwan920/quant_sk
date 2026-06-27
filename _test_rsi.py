"""RSI 전략 백테스트 + RSI 계산 검증."""
import numpy as np
import pandas as pd

from data import load_prices
from engine import run_backtest, CostModel, metrics
from strategies import RsiStrategy, compute_rsi

# RSI 계산 검증: 연속 상승이면 100, 연속 하락이면 0 근처
up = pd.DataFrame({"X": np.arange(1, 60, dtype=float)})
down = pd.DataFrame({"X": np.arange(60, 1, -1, dtype=float)})
print(f"연속상승 RSI(말단): {compute_rsi(up).iloc[-1, 0]:.1f} (기대 100)")
print(f"연속하락 RSI(말단): {compute_rsi(down).iloc[-1, 0]:.1f} (기대 0)")

# 실제 백테스트
UNIVERSE = ["005930", "000660", "035420", "035720", "005380"]
prices = load_prices(UNIVERSE, "2018-01-01", "2024-12-31").dropna()
strat = RsiStrategy(period=14, oversold=30, overbought=70)
res = run_backtest(prices, strat.generate_weights(prices), cost=CostModel())
print(f"\n[{strat.name}] 2018~2024, {len(prices)}일")
print(metrics.format_summary(res.returns))
print(f"  최종자산 : {res.final_equity:.2f}배")
print(f"  평균회전율: {res.turnover.mean():.2%}/일")

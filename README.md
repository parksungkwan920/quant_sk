# 퀀트 백테스팅 엔진 (한국 주식)

FinanceDataReader 기반 한국 주식 백테스팅 프레임워크. 룩어헤드 바이어스를
차단하고 한국식 거래비용(매수/매도 수수료 + 증권거래세)을 반영한다.

## 구조

```
quant/
├── data/
│   ├── loader.py        # FDR 데이터 로더 + Parquet 캐싱
│   └── screener.py      # 멀티팩터 종목 스크리너 (유니버스 자동 구성)
├── engine/
│   ├── backtest.py      # 벡터화 백테스트 엔진 + 거래비용 모델
│   ├── metrics.py       # 성과지표 (CAGR, Sharpe, Sortino, MDD, Calmar...)
│   ├── optimize.py      # 그리드서치 + 워크포워드 검증
│   └── report.py        # 자산곡선/낙폭 차트 + HTML 리포트
├── engine/
│   └── chart.py         # 60일선 중심 차트분석 (진단/추세필터/차트)
├── strategies/
│   ├── base.py          # 전략 추상 베이스 클래스
│   ├── sma_cross.py     # 이동평균 교차
│   ├── momentum.py      # 횡단면 모멘텀
│   ├── mean_reversion.py# 평균회귀 (z-score)
│   ├── risk_parity.py   # 역변동성 가중
│   ├── rsi.py           # RSI 과매도/과매수
│   └── ma60_trend.py    # 60일선 추세추종
├── broker/
│   ├── base.py          # 브로커 공통 인터페이스 (Protocol)
│   ├── kis_client.py    # 한국투자증권 OpenAPI 클라이언트
│   ├── kiwoom_client.py # 키움증권 REST API 클라이언트
│   └── runner.py        # 실시간 트레이딩 러너 (reconcile-and-diff)
├── run_backtest.py      # 단일 백테스트
├── compare_strategies.py# 전략 일괄 비교
├── run_optimize.py      # 파라미터 최적화 / 워크포워드
├── run_report.py        # HTML 리포트 생성
├── run_screener.py      # 종목 스크리닝
├── run_chart.py         # 60일선 차트분석
├── run_live.py          # 실시간 트레이딩 진입점 (KIS/키움)
├── web/
│   ├── app.py              # 인터랙티브 웹 백테스터 (Streamlit)
│   ├── backtest_service.py # 백테스트 서비스 레이어 (UI 비의존)
│   ├── build_data.py       # 정적 대시보드용 데이터 산출
│   ├── build_dashboard.py  # 정적 대시보드 HTML 생성
│   └── dashboard.html      # 정적 결과 대시보드 (브라우저로 열기)
└── requirements.txt
```

## 인터랙티브 웹 백테스터 (Streamlit)

웹에서 종목·기간·전략·파라미터를 고르면 **실시간으로 백테스트가 실행**된다.

```bash
streamlit run web/app.py
```

- 사이드바: 종목 선택(프리셋+직접입력) · 기간 · 전략 6종 · 전략별 파라미터 슬라이더 ·
  거래비용 · 60일선 필터 · KOSPI 벤치마크
- 탭 4종:
  1. **단일 전략** — 지표 카드(CAGR/Sharpe/Sortino/MDD/Calmar) · 자산곡선 · 낙폭 · 60일선 진단
  2. **전략 비교** — 6종 일괄 성과표 + CAGR 막대
  3. **워크포워드** — IS/OOS 성과감쇠 진단 · 폴드별 선택 파라미터 · OOS 자산곡선
  4. **실시간 계좌** — KIS/키움 모의계좌 예수금·보유종목·비중 (읽기 전용, 주문 없음)
- 가격 데이터는 `@st.cache_data`로 캐싱. 로직은 `web/backtest_service.py` /
  `web/account_service.py`에 분리(streamlit 없이 단위 테스트 가능).

### 클라우드 배포

Streamlit Community Cloud로 무료 배포해 URL 공유 가능. 단계별 가이드는
[DEPLOY.md](DEPLOY.md) 참고. 자격증명은 `.streamlit/secrets.toml`(로컬) 또는 클라우드
Secrets에 넣으면 앱이 자동으로 환경변수로 변환해 읽는다. **공개 배포 시 실거래
자격증명 금지** — 모의투자 키만 사용하거나 계좌 패널을 제외할 것.

## 설치

```bash
pip install -r requirements.txt
```

## 실행

```bash
python run_backtest.py                       # 단일 전략 백테스트
python compare_strategies.py                 # 4개 전략 성과 비교
python run_optimize.py                       # 그리드서치 + 워크포워드 검증
python run_report.py --strategy momentum     # HTML 리포트 생성
python run_screener.py --market KOSPI --top 10  # 팩터 종목 선별
```

## 핵심 설계 원칙

1. **룩어헤드 차단**: 전략이 `t`일 종가로 산출한 목표가중치는 엔진 내부에서
   1일 shift되어 `t+1`일부터 적용된다. 미래 정보로 과거를 거래하는 오류를 막는다.
2. **한국식 거래비용**: 매수 수수료(0.015%), 매도 수수료(0.015%),
   증권거래세(0.18%, 매도 시에만), 슬리피지(0.1%)를 분리 계산.
   `engine.backtest.CostModel`에서 조정 가능.
3. **전략 플러그인**: `Strategy`를 상속하고 `generate_weights(prices)`만 구현하면
   엔진에 바로 투입할 수 있다.

## 새 전략 추가 예시

```python
from strategies.base import Strategy
import pandas as pd

class MomentumStrategy(Strategy):
    name = "Momentum_120"

    def generate_weights(self, prices: pd.DataFrame) -> pd.DataFrame:
        # 120일 모멘텀 상위 종목에 동일가중
        momentum = prices.pct_change(120)
        rank = momentum.rank(axis=1, ascending=False)
        signal = (rank <= 3).astype(float)  # 상위 3종목
        return signal.div(signal.sum(axis=1), axis=0).fillna(0.0)
```

## 60일선 중심 차트분석

60일선(중기 추세선)을 핵심 지표로 사용. `engine/chart.py` 제공:
- `analyze_ma60(prices)`: 종목별 60일선 위/아래·기울기·이격도·신호 진단표
- `apply_ma60_filter(weights, prices)`: **어떤 전략에도** 60일선 추세필터를 덧씌움
  (60일선 위 + 상승 종목만 보유) — 백테스트·실거래 공통 적용 가능
- `plot_price_ma60(...)`: 60일선을 굵게 강조한 가격 차트
- `Ma60TrendStrategy`: 60일선 추세추종 전략

```bash
python run_chart.py --charts   # 진단표 + 종목별 60일선 차트 + 필터효과 비교
```

실거래에도 반영: `python run_live.py --ma60-filter`

## 실시간 트레이딩 (KIS / 키움)

한국투자증권(KIS)·키움증권 REST API 연동. **기본은 모의투자 + 미리보기(dry-run)**.
두 증권사 클라이언트는 동일 인터페이스(`broker/base.py`)라 러너를 공유한다.

```bash
# 1) 환경변수 설정 (각 증권사 개발자센터에서 앱키 발급, 모의투자 계좌 권장)
# KIS:
set KIS_APP_KEY=...
set KIS_APP_SECRET=...
set KIS_ACCOUNT=50012345-01
# 키움:
set KIWOOM_APP_KEY=...
set KIWOOM_SECRET_KEY=...
set KIWOOM_ACCOUNT=1234567890

# 2) 단계적 사용 (--broker kis(기본) | kiwoom)
python run_live.py                              # KIS 모의 + 미리보기
python run_live.py --broker kiwoom --ma60-filter  # 키움 + 60일선필터 미리보기
python run_live.py --paper --execute            # 모의투자 실제 발주 (검증)
python run_live.py --real --execute --yes-i-understand-risk  # 실전
```

핵심 설계:
- **Reconcile-and-diff**: 목표가중치를 바로 주문하지 않고, 매번 실제 잔고를 읽어
  목표와의 *차이만* 주문. 재시작 시 중복매수·부분체결 desync를 방지하고 자가복구.
- **백테스트와 동일 타이밍**: 마지막 완성 일봉까지의 데이터로 시그널 계산
  (장 마감 후 1일 1회 실행 권장). 일 1회 실행은 `schedule`/Windows 작업스케줄러로.
- **안전장치**: dry_run 기본값 / 장 운영시간 체크 / 단일주문 상한 / `.cache/trade_audit.log`.

> ⚠️ **검증 상태**: KIS·키움 클라이언트는 구조·안전장치·로직은 검증됐으나 **라이브 API
> 호출은 미검증**이다(엔드포인트·TR_ID/api-id는 공식 문서와 대조 확인 완료). 반드시
> **모의투자 계좌로 실제 발주까지 테스트**한 뒤 실전에 쓸 것. 특히 키움 잔고(kt00018)
> 응답 필드명·현재가(cur_prc) 포맷, trde_tp 코드값('0'/'00')은 계정/버전에 따라 다를
> 수 있으니 첫 연동 시 실제 응답으로 확인 필요(코드에 후보키 탐색·검증 주석 포함).

## 주의

- 백테스트 엔진은 **리서치용**이며, 과거 성과가 미래 수익을 보장하지 않는다.
- 거래비용·세금 가정은 증권사/계좌 유형에 따라 다르므로 `CostModel`을 본인 조건에
  맞게 보정할 것.
- 스크리너 출력은 **현재 시점** 데이터 기반이므로 실전 종목선정용이다. 과거 백테스트에
  그대로 쓰면 생존편향·룩어헤드로 성과가 부풀려진다(point-in-time 유니버스 필요).

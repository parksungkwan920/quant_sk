# 클라우드 배포 가이드 (Streamlit Community Cloud)

인터랙티브 백테스터(`web/app.py`)를 무료로 웹에 올려 URL로 공유하는 방법.

## 사전 준비

- GitHub 계정
- Streamlit Community Cloud 계정 (https://share.streamlit.io, GitHub로 로그인)
- 이 `quant/` 폴더가 **Git 저장소의 루트**여야 함 (requirements.txt가 루트에 위치)

## 1) GitHub에 올리기

```bash
cd quant
git init
git add .
git commit -m "퀀트 백테스터 웹앱"
git branch -M main
git remote add origin https://github.com/<사용자명>/<레포명>.git
git push -u origin main
```

`.gitignore`가 `.cache/`, 로그, **`secrets.toml`(비밀키)** 를 제외하므로 안전합니다.
커밋 전 `git status`로 secrets.toml이 목록에 없는지 꼭 확인하세요.

## 2) Streamlit Community Cloud에서 배포

1. https://share.streamlit.io → **Create app** → **Deploy a public app from GitHub**
2. 설정값
   - Repository: `<사용자명>/<레포명>`
   - Branch: `main`
   - **Main file path: `web/app.py`**  ← 중요
   - Python version: **3.12** (Advanced settings)
3. **Deploy** 클릭 → 의존성(requirements.txt) 자동 설치 후 빌드

빌드가 끝나면 `https://<레포명>.streamlit.app` 형태의 공개 URL이 생성됩니다.

## 3) (선택) 실시간 계좌 패널용 비밀키 설정

계좌 조회 패널을 쓰려면 App settings → **Secrets** 에 아래를 붙여넣으세요
(`.streamlit/secrets.toml.example` 참고). 앱이 자동으로 환경변수로 변환해 읽습니다.

```toml
KIS_APP_KEY = "..."
KIS_APP_SECRET = "..."
KIS_ACCOUNT = "50012345-01"
```

> ⚠️ **보안 경고**: 공개(public) 앱에 실거래 자격증명을 넣지 마세요. 계좌 패널은
> 조회 전용이지만, 자격증명 자체가 노출되면 위험합니다. 공개 배포 시에는
> **모의투자 자격증명만** 사용하거나, 계좌 패널을 빼고 백테스터만 공개하세요.
> 민감한 용도는 비공개 앱(유료) 또는 로컬 실행을 권장합니다.

## 로컬 실행 (배포 없이)

```bash
pip install -r requirements.txt
streamlit run web/app.py
```

## 참고: 데이터 소스

가격은 FinanceDataReader로 실시간 조회됩니다. 클라우드에서도 외부 네트워크가
허용되므로 동작하나, 최초 조회는 캐시가 없어 다소 느릴 수 있습니다
(`@st.cache_data`로 이후 조회는 빨라집니다).

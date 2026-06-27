"""Streamlit 앱 end-to-end 검증 (AppTest, 브라우저 불필요).

앱 스크립트를 실제 실행해 예외 없이 지표 카드/차트가 렌더되는지 확인한다.
"""
from streamlit.testing.v1 import AppTest

at = AppTest.from_file("web/app.py", default_timeout=120)
at.run()

# 1) 예외 없이 첫 렌더 (기본 5종목 자동 실행)
assert not at.exception, f"앱 실행 중 예외: {at.exception}"
print("PASS: 앱 초기 렌더 예외 없음")

# 2) 지표 카드(st.metric) 존재 — CAGR/Sharpe 등 6개
assert len(at.metric) >= 6, f"지표 카드 부족: {len(at.metric)}"
labels = [m.label for m in at.metric]
assert "CAGR" in labels and "Sharpe" in labels, labels
print(f"PASS: 지표 카드 {len(at.metric)}개 렌더 ({labels[:6]})")

# 3) 성공 메시지(분석 종목/거래일) 존재
assert any("거래일" in s.value for s in at.success), "분석 요약 메시지 없음"
print("PASS: 분석 요약 메시지 표시")

# 4) 전략 변경 시 재실행 예외 없음 (옵션으로 전략 selectbox 탐색)
strat_box = next(sb for sb in at.selectbox if "60일선 추세추종" in sb.options)
strat_box.select("60일선 추세추종").run()
assert not at.exception, f"전략 변경 후 예외: {at.exception}"
new_labels = [m.label for m in at.metric]
assert "CAGR" in new_labels
print("PASS: 전략 변경(60일선 추세추종) 재실행 정상")

# 5) 60일선 필터 체크박스 토글 후 예외 없음
# (사이드바 체크박스 중 '60일선 추세필터 적용' 토글)
toggled = False
for cb in at.checkbox:
    if "60일선" in cb.label:
        cb.check().run()
        toggled = True
        break
assert toggled, "60일선 필터 체크박스를 찾지 못함"
assert not at.exception, f"필터 토글 후 예외: {at.exception}"
print("PASS: 60일선 필터 토글 재실행 정상")

# 6) 워크포워드 탭 실행 버튼 클릭 → 결과 렌더 경로(폴드 테이블/OOS 차트) 구동
wf_btn = next((b for b in at.button if "워크포워드 실행" in b.label), None)
assert wf_btn is not None, "워크포워드 실행 버튼을 찾지 못함"
wf_btn.click().run()
assert not at.exception, f"워크포워드 실행 후 예외: {at.exception}"
# 폴드 테이블 등 dataframe이 렌더됐는지 (dict 컬럼 Arrow 직렬화 포함)
assert len(at.dataframe) >= 1, "워크포워드 결과 테이블이 렌더되지 않음"
print("PASS: 워크포워드 탭 실행 → 결과 렌더(폴드 테이블/OOS 차트) 정상")

print("\nPASS: Streamlit 앱 end-to-end 검증 완료")

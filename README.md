# 시장 공포 신호등 대시보드

원/달러 환율, VIX, CNN 공포·탐욕 지수, S&P 500, 나스닥 100, 필라델피아 반도체(SOX), 코스피, 미 국채 10년물, 미 장단기 금리차 9개 지표를 3×3 신호등으로 보여 주는 정적 웹앱(GitHub Pages)입니다.

- S&P 500·나스닥 100·SOX는 52주 고점 대비 하락률(MDD, 기본 주의 -10%·공포 -20%, SOX는 -15%·-25%)로 판정하고, 200일선 대비 이격도를 함께 표시합니다. 코스피는 지수 레벨 기준선에 52주 고점 대비 하락률·200일선 이격도를 덧붙입니다.
- 미 국채 10년물(^TNX)은 금리 레벨 기준(4.5% 이상 주의, 5.0% 이상 공포)입니다.

- 배포 주소: https://kimtaeyoun0917.github.io/market-fear-dashboard/
- 데이터: `data/market.json` (야후 파이낸스 · CNN Fear & Greed)
- 갱신: `.github/workflows/update-market.yml`이 평일 낮(KST)에 주기적으로 `scripts/fetch_market.py`를 실행해 `data/market.json`을 커밋합니다. Actions 탭에서 **Run workflow**로 바로 갱신할 수도 있습니다.
- 기준선(`threshold_<id>`)과 판단 메모(`note_<ts>`)는 브라우저 `localStorage`에만 저장됩니다.
- 수치는 조회 시점 기준이며 투자 권유가 아닙니다.

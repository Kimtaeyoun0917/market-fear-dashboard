# 시장 공포 신호등 대시보드

원/달러 환율, VIX, CNN 공포·탐욕 지수, 코스피, 미 장단기 금리차 5개 지표를 신호등으로 보여 주는 정적 웹앱(GitHub Pages)입니다.

- 배포 주소: https://kimtaeyoun0917.github.io/market-fear-dashboard/
- 데이터: `data/market.json` (야후 파이낸스 · CNN Fear & Greed)
- 갱신: `.github/workflows/update-market.yml`이 평일 낮(KST)에 주기적으로 `scripts/fetch_market.py`를 실행해 `data/market.json`을 커밋합니다. Actions 탭에서 **Run workflow**로 바로 갱신할 수도 있습니다.
- 기준선(`threshold_<id>`)과 판단 메모(`note_<ts>`)는 브라우저 `localStorage`에만 저장됩니다.
- 수치는 조회 시점 기준이며 투자 권유가 아닙니다.

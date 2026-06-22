# ProjectBTC

업비트 기반 가상화폐 자동매매 실험 프로젝트입니다. 맥에서 봇 서버를 24시간 실행하고, 아이폰에서는 모바일 웹앱으로 상태 확인, 시작/중지, 주문/판단/이벤트 이력을 확인합니다.

> 자동매매는 손실 가능성이 큽니다. 이 프로젝트는 수익을 보장하지 않으며, 처음에는 3만 원/5천 원 단위 같은 소액과 강한 안전장치로만 운영하는 것을 전제로 합니다.

## 현재 기본값

- 거래소: 업비트
- 화면: 아이폰용 모바일 웹앱/PWA
- 실행 위치: 24시간 켜둘 맥
- 거래 모드: 실거래 지원, 기본은 안전 모드(`LIVE_TRADING=false`, `PAPER_TRADING=false`)
- 코인: `KRW-BTC`, `KRW-ETH`, `KRW-XRP`, `KRW-SOL`, `KRW-DOGE`, `KRW-SUI`, `KRW-NEAR`, `KRW-XLM`, `KRW-ONDO`, `KRW-LINK`, `KRW-ADA`, `KRW-AVAX`
- 기준 봉: 10분봉
- 실행 주기: 10분마다, 캔들 종료 2분 후
- 주문 단위: 5,000원
- 시작 운용금: 100,000원
- 현재 운용 한도: 100,000원
- 총 운용 상한: 100,000원
- 알림: Telegram
- 저장소: SQLite
- 저장 이력: 판단, 주문, 체결, 수수료, 손익, 포지션, 평가금, 이벤트, 당시 지표/캔들 요약, 전략 프로필

## 빠른 실행

```bash
cd /Users/leewoohyung/Documents/ProjectBTC
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env
```

`.env`에 업비트 API 키와 텔레그램 값을 넣은 뒤 실행합니다.

```bash
cd /Users/leewoohyung/Documents/ProjectBTC/backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

또는 스크립트를 사용할 수 있습니다.

```bash
./scripts/run_dev.sh
```

24시간 운영처럼 reload가 필요 없는 실행은 다음 스크립트를 사용합니다.

```bash
./scripts/run_server.sh
```

맥에서 확인:

```text
http://127.0.0.1:8000
```

아이폰에서 확인하려면 맥과 같은 Wi-Fi에 연결한 뒤 맥의 로컬 IP로 접속합니다.

```text
http://맥의_IP주소:8000
```

## 실거래를 켜기 전 체크

1. 업비트 API 키는 `자산조회`, `주문조회`, `주문하기` 권한만 사용하세요.
2. 출금 권한은 절대 켜지 마세요.
3. 업비트 API 키에 맥의 고정 IP 또는 현재 공인 IP를 등록하세요.
4. `.env`의 `ORDER_KRW`, `STARTING_CAPITAL_KRW`, `DAILY_LOSS_LIMIT_KRW`, `MAX_TOTAL_CAPITAL_KRW`를 확인하세요.
5. Telegram 테스트 알림이 오는지 확인하세요.
6. 준비가 끝난 뒤에만 `LIVE_TRADING=true`로 바꾸세요.
7. 운용금을 늘릴 때는 `STARTING_CAPITAL_KRW`를 조금씩 올리세요. `MAX_TOTAL_CAPITAL_KRW`는 절대 상한입니다.

## 주요 문서

- [설계 문서](docs/DESIGN.md)
- [운영 가이드](docs/OPERATIONS.md)
- [인수인계 문서](docs/HANDOFF.md)

## 테스트

```bash
cd /Users/leewoohyung/Documents/ProjectBTC
source .venv/bin/activate
pytest backend/tests
```

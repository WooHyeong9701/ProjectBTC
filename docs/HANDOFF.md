# ProjectBTC 인수인계 문서

이 문서는 다른 맥에서 ProjectBTC를 이어받아 실행하기 위한 절차와 운영 주의사항을 정리한 문서입니다. 다른 AI/Codex에게 인수인계를 맡길 때는 이 문서를 먼저 읽게 하세요.

## 현재 프로젝트 요약

ProjectBTC는 업비트 Open API 기반 자동매매 봇입니다. 맥에서 FastAPI 서버를 실행하고, 아이폰/브라우저에서 모바일 웹앱으로 상태와 이력을 확인합니다.

- 거래소: 업비트
- 서버: FastAPI
- 화면: 모바일 웹앱/PWA
- DB: SQLite
- 기준 봉: 업비트 10분봉
- 실행 주기: 10분마다, 캔들 종료 2분 후
- 주문 단위: 5,000원
- 현재 운용 한도: 100,000원
- 전체 절대 상한: 100,000원
- 코인별 포지션 한도: 15,000원
- 일일 손실 제한: 2,000원
- 현재 전략 프로필: 모든 코인 `trend_rsi_v1`
- 현재 대상 마켓: `KRW-BTC`, `KRW-ETH`, `KRW-XRP`, `KRW-SOL`, `KRW-DOGE`, `KRW-SUI`, `KRW-NEAR`, `KRW-XLM`, `KRW-ONDO`, `KRW-LINK`, `KRW-ADA`, `KRW-AVAX`

## 중요한 안전 원칙

1. 봇은 한 번에 한 곳에서만 실행하세요.
2. 기존 맥에서 서버를 끄지 않고 새 맥에서 켜면 중복 주문이 나갈 수 있습니다.
3. `.env`는 Git에 올리지 않습니다.
4. `data/projectbtc.sqlite3`는 매매 이력과 봇 포지션 상태가 들어 있으므로, 인수인계 시 반드시 복사하세요.
5. 업비트 API 키에는 출금 권한을 절대 켜지 마세요.
6. 업비트 API IP 제한을 사용 중이면 새 맥의 공인 IP로 변경해야 합니다.

## GitHub 저장소

```text
https://github.com/WooHyeong9701/ProjectBTC.git
```

Git에는 코드와 문서만 올라갑니다.

Git에 올라가지 않는 파일:

- `.env`: 업비트 API 키, 실거래 설정
- `data/`: SQLite DB, 매매 이력
- `logs/`: 서버/수면방지 로그
- `.venv/`: Python 가상환경

## 기존 맥에서 먼저 할 일

새 맥으로 옮기기 전에 기존 맥에서 봇과 서버를 반드시 중단합니다.

```bash
cd /Users/leewoohyung/Documents/ProjectBTC
curl -X POST http://127.0.0.1:8000/api/bot/stop
```

서버 터미널이 열려 있다면 `Ctrl+C`로 종료합니다.

프로세스가 남아 있는지 확인합니다.

```bash
pgrep -fl 'uvicorn app.main:app|caffeinate' || true
```

아무것도 출력되지 않으면 서버와 수면방지 프로세스가 내려간 상태입니다.

## 새 맥에서 코드 받기

새 맥에서 다음 명령을 실행합니다.

```bash
cd ~/Documents
git clone https://github.com/WooHyeong9701/ProjectBTC.git
cd ProjectBTC
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env
```

## `.env` 설정

새 맥의 `ProjectBTC/.env`에 실제 값을 넣습니다.

필수 값:

```env
UPBIT_ACCESS_KEY=
UPBIT_SECRET_KEY=
LIVE_TRADING=true
PAPER_TRADING=false
START_ENABLED=true
STARTING_CAPITAL_KRW=100000
MAX_TOTAL_CAPITAL_KRW=100000
ORDER_KRW=5000
```

권장 전체 설정은 `.env.example`을 기준으로 유지합니다.

Telegram은 없어도 봇 실행에는 문제가 없습니다.

```env
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
```

## 업비트 API IP 변경

업비트 API 키가 IP 제한을 사용한다면 새 맥의 공인 IP로 변경해야 합니다.

1. 새 맥에서 공인 IP 확인
2. 업비트 API 관리 화면 접속
3. API 키의 허용 IP를 새 맥의 공인 IP로 변경
4. 권한 확인

권장 권한:

- 자산조회
- 주문조회
- 주문하기

금지 권한:

- 출금

## DB와 매매 이력 복사

현재 매매 이력과 포지션 상태는 다음 파일에 있습니다.

```text
data/projectbtc.sqlite3
```

기존 맥에서 새 맥으로 이 파일을 복사합니다.

예시:

```bash
mkdir -p ~/Documents/ProjectBTC/data
scp old-mac:/Users/leewoohyung/Documents/ProjectBTC/data/projectbtc.sqlite3 ~/Documents/ProjectBTC/data/
```

AirDrop, USB, iCloud Drive 등으로 복사해도 됩니다. 중요한 것은 새 맥의 경로가 다음처럼 되는 것입니다.

```text
~/Documents/ProjectBTC/data/projectbtc.sqlite3
```

DB를 복사하지 않고 실행하면 기존 매매 이력과 봇 포지션 상태를 모르는 새 봇처럼 동작할 수 있습니다. 실거래에서는 권장하지 않습니다.

## 새 맥에서 실행 전 점검

테스트를 먼저 실행합니다.

```bash
cd ~/Documents/ProjectBTC
source .venv/bin/activate
pytest backend/tests
```

업비트 키와 KRW 잔고 확인은 서버 실행 전 또는 실행 후에 합니다.

```bash
cd ~/Documents/ProjectBTC/backend
source ../.venv/bin/activate
python - <<'PY'
from app.config import Settings
from app.upbit import UpbitClient

s = Settings()
client = UpbitClient(s)
accounts = client.get_accounts()
krw = sum(float(a.get("balance") or 0) for a in accounts if a.get("currency") == "KRW")
print(f"live_trading={s.live_trading}")
print(f"markets={len(s.market_list)}")
print(f"order_krw={s.order_krw}")
print(f"active_limit={s.starting_capital_krw}")
print(f"krw_enough_for_one_order={krw >= s.order_krw}")
PY
```

## 새 맥에서 서버 실행

서버 실행:

```bash
cd ~/Documents/ProjectBTC
scripts/run_server.sh
```

브라우저에서 확인:

```text
http://127.0.0.1:8000
```

아이폰에서 보려면 새 맥과 같은 Wi-Fi에 연결하고 새 맥의 로컬 IP로 접속합니다.

새 맥 로컬 IP 확인:

```bash
ipconfig getifaddr en0
```

예:

```text
http://192.168.x.x:8000
```

## 봇 시작과 정지

서버가 켜져 있어도 봇이 정지 상태일 수 있습니다. 웹 화면에서 `시작` 버튼을 누르거나 API로 시작합니다.

시작:

```bash
curl -X POST http://127.0.0.1:8000/api/bot/start
```

정지:

```bash
curl -X POST http://127.0.0.1:8000/api/bot/stop
```

상태 확인:

```bash
curl -sS http://127.0.0.1:8000/api/status | python3 -m json.tool
```

## 수면 방지

맥북이 잠자기 상태가 되면 서버와 봇도 멈춥니다. 새 맥에서도 전원 어댑터를 연결하고 수면 방지를 켜세요.

```bash
nohup caffeinate -dimsu > logs/caffeinate.log 2>&1 < /dev/null &
```

실행 확인:

```bash
pgrep -fl caffeinate || true
```

macOS 배터리 설정에서도 다음을 권장합니다.

- 전원 어댑터 연결 상태 유지
- 디스플레이가 꺼져도 자동 잠자기 방지
- 네트워크 연결 시 깨우기
- 저전력 모드 끄기

## 모바일 웹앱 사용법

화면에서 확인 가능한 것:

- 봇 실행/정지 상태
- 실거래 여부
- 평가 손익
- 투입금
- 다음 실행 시간
- 마켓별 가격과 보유 상태
- 최근 판단
- 최근 주문
- 전체 이력

전체 이력 탭:

- 주문
- 판단
- 이벤트
- 손익

상단 회전 화살표 버튼은 전체 화면 데이터를 새로고침합니다.

## 튜닝용 데이터

튜닝 요청 시 필요한 데이터:

- `data/projectbtc.sqlite3`
- `/api/export` JSON

브라우저에서 export:

```text
http://127.0.0.1:8000/api/export
```

튜닝 시 확인할 핵심:

- 코인별 승률
- 코인별 손익
- 매수 직후 손절 반복 여부
- 특정 코인에서 손실 집중 여부
- 10분봉 전략이 너무 자주 진입하는지
- 수수료 대비 기대 수익이 충분한지
- 코인별로 다른 전략 프로필이 필요한지

## 전략 프로필 계획

현재는 모든 코인에 동일한 기본 전략을 사용합니다.

```env
DEFAULT_STRATEGY_PROFILE=trend_rsi_v1
STRATEGY_PROFILES=
```

첫 튜닝 이후에는 코인별로 다른 전략 프로필을 줄 수 있게 확장할 계획입니다.

예:

```env
STRATEGY_PROFILES=KRW-BTC:trend_rsi_v1,KRW-DOGE:volatility_breakout_v1,KRW-XRP:mean_reversion_v1
```

현재 코드에는 전략 프로필 이름을 이력에 저장하는 구조가 들어가 있습니다. 실제로 프로필별 매매 로직을 다르게 하는 작업은 첫 운용 데이터 분석 후 진행합니다.

## 자주 생기는 문제

### 업비트 인증 실패

가능한 원인:

- `.env`에 API 키가 없음
- API 키 권한 부족
- 업비트 API IP 제한이 기존 맥 IP로 되어 있음
- 출금 권한 등 불필요 권한 설정으로 키를 다시 만드는 과정에서 값이 바뀜

### 모바일에서 접속 안 됨

확인할 것:

- 새 맥과 아이폰이 같은 Wi-Fi인지
- 서버가 `0.0.0.0:8000`으로 실행 중인지
- macOS 방화벽이 Python/포트 8000을 막고 있지 않은지
- 접속 주소가 `127.0.0.1`이 아니라 새 맥의 로컬 IP인지

### 주문이 너무 많이 나갈까 걱정됨

현재 안전장치:

- 주문 단위 5,000원
- 활성 운용 한도 100,000원
- 전체 상한 100,000원
- 코인별 포지션 한도 15,000원
- 일일 손실 제한 2,000원
- 같은 10분 실행 슬롯 중복 실행 방지

운용을 멈추려면 먼저 봇 정지:

```bash
curl -X POST http://127.0.0.1:8000/api/bot/stop
```

그 다음 서버 종료:

```bash
Ctrl+C
```

## 새 맥에서 최종 체크리스트

1. 기존 맥 봇 정지 확인
2. 기존 맥 서버 종료 확인
3. GitHub에서 코드 clone
4. `.env` 작성
5. `data/projectbtc.sqlite3` 복사
6. 업비트 API 허용 IP를 새 맥 공인 IP로 변경
7. `pytest backend/tests` 통과
8. 업비트 인증 확인
9. `scripts/run_server.sh` 실행
10. 웹 화면 접속
11. 상태가 정상인지 확인
12. `시작` 버튼 또는 `/api/bot/start`로 봇 시작
13. 새 맥 수면 방지 설정


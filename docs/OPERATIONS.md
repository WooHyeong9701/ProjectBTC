# 운영 가이드

## 업비트 API 키

업비트에서 API 키를 만들 때 권장 권한은 다음과 같습니다.

- 자산조회
- 주문조회
- 주문하기

출금 권한은 사용하지 마세요. API 키에는 맥에서 접속하는 공인 IP를 등록해야 합니다.

업비트 공식 문서는 인증, 요청 제한, 오류 처리, 로깅을 안정적인 연동의 핵심으로 안내합니다.

- https://docs.upbit.com/kr/docs/rest-api-best-practice
- https://docs.upbit.com/kr/v1.5.9/docs/user-request-guide

## Telegram 설정

1. Telegram에서 `BotFather`로 봇을 만듭니다.
2. 발급받은 토큰을 `.env`의 `TELEGRAM_BOT_TOKEN`에 넣습니다.
3. 봇에게 메시지를 한 번 보낸 뒤 chat id를 확인합니다.
4. `.env`의 `TELEGRAM_CHAT_ID`에 넣습니다.
5. 모바일 웹앱에서 Telegram 테스트 버튼을 누릅니다.

## 실거래 시작

처음 실행은 `LIVE_TRADING=false` 상태로 서버와 화면만 확인하세요. 준비가 끝나면 서버를 중지하고 `.env`를 수정합니다.

```env
LIVE_TRADING=true
START_ENABLED=false
```

서버 재시작 후 모바일 웹앱에서 수동으로 봇을 시작합니다.

## 긴급 정지

모바일 웹앱에서 `정지` 버튼을 누르면 다음 스케줄 실행을 멈춥니다. 이미 거래소에 접수된 주문은 업비트 앱 또는 웹에서 직접 확인하세요.

## 로그 전달

튜닝 분석을 요청할 때는 다음 파일을 전달하면 됩니다.

- `data/projectbtc.sqlite3`
- `/api/export`에서 내려받은 JSON

## 추천 초기 운용

- 시작금: 100,000원
- 주문 단위: 5,000원
- 코인: BTC, ETH, XRP, SOL, DOGE, SUI, NEAR, XLM, ONDO, LINK, ADA, AVAX
- 기준 봉: 10분봉
- 실행 주기: 10분마다, 캔들 종료 2분 후
- 하루 손실 제한: 2,000원
- 1~2주 동안 설정 변경 최소화

운용금을 늘릴 때는 `STARTING_CAPITAL_KRW`를 먼저 올리고, `MAX_TOTAL_CAPITAL_KRW`는 최악의 실수까지 막는 상한으로 두세요.

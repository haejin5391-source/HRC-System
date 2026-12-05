# Hana Railroad Corporation API

하나철도공사 Roblox 게임과 Discord 봇을 연결하기 위한 초기 API 서버입니다.

## 포함 기능
- `/health`: 서버 상태 확인
- `/api/v1/database/check`: Supabase 연결 확인
- `/api/v1/employees`: 직원 목록 조회
- `/api/v1/employees/verify`: Roblox UserId로 직원 등록 여부 확인

## 환경변수
Render의 Environment 설정에서 아래 값을 등록합니다.

- `SUPABASE_URL`: Supabase 프로젝트 URL
- `SUPABASE_SERVICE_ROLE_KEY`: Supabase service_role 키
- `API_SECRET`: 내부 API 인증용 비밀 문자열

**주의:** `SUPABASE_SERVICE_ROLE_KEY`와 `API_SECRET`을 Roblox LocalScript, 공개 저장소, Discord 메시지 등에 올리지 마세요. 이 저장소는 Private으로 유지하세요.

## API 인증
인증이 필요한 API는 요청 헤더에 다음 값을 포함해야 합니다.

`x-api-key: API_SECRET에 설정한 값`

## 배포
Render에서 이 저장소를 Web Service로 연결하면 `render.yaml` 설정을 읽어 배포할 수 있습니다.

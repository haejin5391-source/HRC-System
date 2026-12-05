# 하나철도공사 Discord Bot — Termalix 배포 안내

## 1. 실행 환경

- Python: `3.12.11`
- 실행 파일: `main.py`
- 시작 명령: `python main.py`
- 의존성 설치: `pip install -r requirements.txt`
- 프로세스 유형: 항상 실행되는 Worker / Background Bot

Termalix에서 Git 저장소의 하위 디렉터리를 지정할 수 있다면 작업 디렉터리(Working Directory)를 `discord_bot`으로 설정하세요. 하위 디렉터리 지정이 불가능하고 파일 업로드 방식만 지원한다면 이 폴더 안의 파일들을 봇 프로젝트의 최상위 디렉터리에 업로드하세요. `api` 폴더의 파일은 봇 프로젝트에 복사하지 않습니다.

## 2. 환경변수

Termalix의 환경변수(Environment Variables) 설정에 다음 값을 등록합니다.

| 변수 | 필수 | 값 |
|---|---:|---|
| `DISCORD_TOKEN` | 예 | Discord Developer Portal에서 발급한 Bot Token |
| `HRC_API_URL` | 예 | `https://hrc-api-cg6m.onrender.com` |
| `HR_API_SECRET` | 예 | Render의 `hrc-api` 서비스에 설정한 `HR_API_SECRET`과 동일한 값 |
| `HR_STAFF_ROLE_ID` | 예 | Discord 인사담당자 역할의 숫자형 Role ID |
| `GUILD_ID` | 아니요 | 테스트 서버 ID. 설정하면 해당 서버에 슬래시 명령어를 동기화 |

실제 토큰이나 API 비밀키를 GitHub에 올리지 마세요. `.env.example`은 변수 이름과 입력 위치를 안내하는 템플릿이며, 실제 비밀값을 입력해 커밋하는 용도가 아닙니다.

## 3. Termalix 설정

1. Termalix에서 새 Python Bot / Worker 프로젝트를 생성합니다.
2. 런타임을 Python `3.12.11`로 선택합니다.
3. 프로젝트 파일을 `discord_bot` 폴더 기준으로 배치합니다.
4. 의존성 설치 명령을 `pip install -r requirements.txt`로 설정합니다.
5. 시작 명령을 `python main.py`로 설정합니다.
6. 위 환경변수 4개(선택적으로 `GUILD_ID`)를 등록합니다.
7. 저장 후 Start / Restart로 실행합니다.

`Procfile`을 읽는 배포 방식이라면 `worker: python main.py`를 사용합니다. Termalix 화면에 별도 Start Command 입력란이 있다면 그 입력란에 `python main.py`를 지정하는 것이 우선입니다.

## 4. Discord 설정

- Discord Developer Portal에서 봇을 초대할 때 `bot`과 `applications.commands` 스코프를 선택합니다.
- 봇이 명령어 응답을 보낼 수 있도록 해당 서버와 채널 권한을 확인합니다.
- `HR_STAFF_ROLE_ID`에는 인사담당자 역할의 ID를 넣습니다. 개발자 모드 활성화 후 역할을 우클릭해 ID를 복사할 수 있습니다.
- `GUILD_ID`를 설정하면 해당 서버에 명령어를 동기화합니다. 테스트 중에는 설정하는 편이 확인하기 쉽습니다. 운영 전역 명령어를 사용하려면 비워두세요.

## 5. 제공 명령어

- `/직원등록`
- `/직원조회`
- `/직급변경`
- `/직책변경`
- `/로블록스연동`
- `/연동확인`
- `/연동상태`
- `/그룹역할지급` (인사담당자 전용)

명령어는 인사담당자 역할이 필요한 기능에 대해 봇 코드에서 역할을 확인합니다.

## 6. Roblox 계정 연동

### Discord에서 시작
1. Discord에서 `/로블록스연동`을 실행합니다.
2. 안내받은 8자리 코드를 하나철도공사 Roblox 게임 채팅에 `!연동 코드` 형식으로 입력합니다.
3. 게임 서버가 실제 접속자의 Roblox UserId를 API로 전달하고, 계정 연동을 완료합니다.

### Roblox 게임에서 시작
1. Roblox 게임 채팅에 `!연동코드`를 입력합니다.
2. 게임에서 표시된 8자리 코드를 Discord의 `/연동확인`에 입력합니다.
3. `/연동상태`로 연결 결과를 확인합니다.

인증 코드는 10분 동안 유효하며 한 번만 사용할 수 있습니다. Roblox 게임에서는 아래 스크립트를 지정된 위치에 넣어야 합니다.

- `roblox/ServerScriptService/HRCAccountLink.server.lua` → ServerScriptService
- `roblox/StarterPlayer/StarterPlayerScripts/HRCLinkFeedback.client.lua` → StarterPlayerScripts

Supabase SQL Editor에서 `supabase/roblox_linking.sql`을 한 번 실행해야 합니다.

## 7. Roblox 그룹 역할 자동 지급 설정

Render의 `hrc-api` 서비스 Environment에 다음 변수를 추가합니다.

| 변수 | 설명 |
|---|---|
| `ROBLOX_GROUP_ID` | 하나철도공사 Roblox 그룹 ID |
| `ROBLOX_OPEN_CLOUD_API_KEY` | 그룹 역할 관리 권한이 있는 Roblox Open Cloud API 키 |
| `ROBLOX_GAME_SECRET` | Roblox 게임 서버 인증용 긴 비밀값 |
| `ROBLOX_ROLE_MAP_JSON` | 직원 직책과 Roblox 그룹 역할 ID 연결 JSON |

예시 형식(역할 ID는 실제 값으로 교체):

```json
{"사장":"ROLE_ID","부사장":"ROLE_ID","본부장":"ROLE_ID","실장":"ROLE_ID","부장":"ROLE_ID","팀장":"ROLE_ID","사원":"ROLE_ID"}
```

Roblox Creator Dashboard에서 경험의 Secret 이름을 `HRC_ROBLOX_GAME_SECRET`으로 만들고, 값은 Render의 `ROBLOX_GAME_SECRET`과 동일하게 설정합니다. 게임의 HTTP Requests도 활성화해야 합니다.

역할 자동 지급은 연동 시 직원 명부의 정확한 직책과 `ROBLOX_ROLE_MAP_JSON`의 키가 일치할 때 실행됩니다. 직원이 Roblox 그룹의 구성원이어야 하며, Open Cloud API 키에는 그룹 역할 관리에 필요한 `group:write` 권한이 필요합니다. API 키 소유자는 자신의 최고 역할보다 아래에 있는 역할만 지급할 수 있습니다.

직책에 자동 매핑하지 않은 역할은 인사담당자가 `/그룹역할지급`으로 직원번호와 역할 ID를 지정해 지급할 수 있습니다.

실제 Roblox API 키와 게임 비밀값은 GitHub나 Discord에 올리지 말고 Render 환경변수와 Roblox Secret에만 저장하세요.

## 8. 정상 실행 확인

## 8. 정상 실행 확인

Termalix 콘솔에 다음과 비슷한 로그가 표시되어야 합니다.

```text
로그인 완료: <봇 이름> (<봇 ID>)
서버 명령어 <개수>개 동기화 완료
```

그다음 Discord 서버에서 `/직원조회`를 실행해 API 응답을 확인합니다.

## 9. 문제 해결

- `DISCORD_TOKEN 환경변수가 없습니다.`: `DISCORD_TOKEN` 환경변수를 확인합니다.
- `HR_API_SECRET 환경변수가 없습니다.`: `HR_API_SECRET`을 Render API와 동일하게 설정합니다.
- `HR_STAFF_ROLE_ID 환경변수가 없습니다.`: 인사담당자 역할 ID를 숫자로 입력합니다.
- `ModuleNotFoundError`: 프로젝트 디렉터리에서 `pip install -r requirements.txt`가 실행됐는지 확인합니다.
- API 인증 실패(401): Termalix의 `HR_API_SECRET`과 Render의 값이 일치하는지 확인합니다.
- 명령어가 보이지 않음: `applications.commands` 스코프로 봇을 초대했는지, `GUILD_ID`가 올바른지, 명령어 동기화 로그가 있는지 확인합니다.

## 10. 보안 주의

현재 API는 공통 `HR_API_SECRET`으로 요청을 인증합니다. 봇 내부의 역할 확인만으로 API 자체의 권한 경계가 완성되는 것은 아닙니다. API의 역할별 서버 측 권한 검증을 추가하기 전까지 API 비밀키는 인사담당자 등 제한된 관리자만 관리하고 외부에 공유하지 마세요.

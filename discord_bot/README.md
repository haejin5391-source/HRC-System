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

명령어는 인사담당자 역할이 있는 서버 구성원만 사용할 수 있도록 봇 코드에서 확인합니다.

## 6. 정상 실행 확인

Termalix 콘솔에 다음과 비슷한 로그가 표시되어야 합니다.

```text
로그인 완료: <봇 이름> (<봇 ID>)
서버 명령어 <개수>개 동기화 완료
```

그다음 Discord 서버에서 `/직원조회`를 실행해 API 응답을 확인합니다.

## 7. 문제 해결

- `DISCORD_TOKEN 환경변수가 없습니다.`: `DISCORD_TOKEN` 환경변수를 확인합니다.
- `HR_API_SECRET 환경변수가 없습니다.`: `HR_API_SECRET`을 Render API와 동일하게 설정합니다.
- `HR_STAFF_ROLE_ID 환경변수가 없습니다.`: 인사담당자 역할 ID를 숫자로 입력합니다.
- `ModuleNotFoundError`: 프로젝트 디렉터리에서 `pip install -r requirements.txt`가 실행됐는지 확인합니다.
- API 인증 실패(401): Termalix의 `HR_API_SECRET`과 Render의 값이 일치하는지 확인합니다.
- 명령어가 보이지 않음: `applications.commands` 스코프로 봇을 초대했는지, `GUILD_ID`가 올바른지, 명령어 동기화 로그가 있는지 확인합니다.

## 보안 주의

현재 API는 공통 `HR_API_SECRET`으로 요청을 인증합니다. 봇 내부의 역할 확인만으로 API 자체의 권한 경계가 완성되는 것은 아닙니다. API의 역할별 서버 측 권한 검증을 추가하기 전까지 API 비밀키는 인사담당자 등 제한된 관리자만 관리하고 외부에 공유하지 마세요.

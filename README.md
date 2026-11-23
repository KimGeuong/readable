# 읽어볼래 (readable)

**읽어볼래**는 도서관에 있지만 잘 알려지지 않은 **"숨은 책"**을 추천하는 웹 서비스입니다.
사용자가 "바다가 나오는 모험 이야기"처럼 읽고 싶은 책을 문장으로 쓰고 장르를 고르면, 다음 조건을 만족하는 책을 골라 줍니다.
- 도서관에 **소장 중**이라 실제로 빌릴 수 있는 책 (대출 가능 여부는 도서관 홈페이지에서 확인)
- **인기 대출 목록에는 없는** 책

결과 화면에서는 책 상세 정보와 소장 도서관 홈페이지 링크까지 보여줍니다.
지금은 AI 모델 대신 **임시 추천기(Mock)**와 **[샘플] 가짜 데이터**로 동작합니다. AI 모델과 실제 도서관 데이터는 AI팀과 연동할 예정입니다.

## 전체 구조

```
 [브라우저]  http://localhost:5173
     │  화면: React + TypeScript (Vite 개발 서버)          ← frontend/
     │  axios로 요청 (시간 제한 10초)
     ▼
 [FastAPI]   http://127.0.0.1:8000   ── Docker 컨테이너 readable-api   ← backend/
     │  CORS: http://localhost:5173 만 허용
     │  추천 규칙: 소장 중 + 인기 제외 + 장르
     ▼
 [PostgreSQL 16]  127.0.0.1:5432      ── Docker 컨테이너 readable-db
        표 4개: libraries / books / holdings / popularity_snapshots
        데이터는 Docker 볼륨(pgdata)에 저장 → 컨테이너를 꺼도 남음

 └──── FastAPI + PostgreSQL 은 Docker Compose(backend/docker-compose.yml)로 함께 켜고 끔 ────┘
```

- **Docker**: 프로그램을 "컨테이너"라는 상자에 담아, 어느 컴퓨터에서나 똑같이 실행하는 도구입니다. 우리 PC와 Azure VM에서 같은 방식으로 실행됩니다.
- **Docker Compose**: 컨테이너 여러 개(DB, API)를 파일 하나로 같이 관리하는 도구입니다.
- 모든 주소는 **내 컴퓨터(127.0.0.1 / localhost)에서만** 접속할 수 있게 열려 있습니다. 외부에 공개하는 방법은 [VM배포메모](docs/VM배포메모.md)를 참고하세요.

## 폴더 구조

```
readable/
  backend/    서버(API)와 DB
              FastAPI 코드(app/), 샘플 데이터 스크립트(scripts/), 테스트(tests/),
              Dockerfile, docker-compose.yml, .env.example
              → 자세한 내용: backend/README.md
  frontend/   화면
              React + TypeScript + Vite. 화면 3개(검색 / 결과 / 상세), API 연결(src/api/)
              → 자세한 내용: frontend/README.md
  docs/       문서
              API·DB·AI 연동 공유 문서, 배포 메모, 작업 기록
  .gitattributes  줄바꿈을 LF로 통일 (Windows ↔ Linux VM)
```

## 필요한 프로그램

| 프로그램 | 용도 | 확인 명령 (PowerShell) |
|---|---|---|
| Git | 코드 받기 | `git --version` |
| Docker Desktop | DB와 API 실행 | `docker --version`, `docker compose version` |
| Node.js 22 이상 (npm 포함) | 화면 실행 | `node --version`, `npm --version` |
| Python 3.13 (선택) | 백엔드 **테스트만** 내 PC에서 실행할 때 | `python --version` |

- Docker Desktop은 **실행 중이어야** 합니다. 작업 표시줄에 고래 아이콘이 보여야 합니다.
- Python은 서버를 실행하는 데는 필요 없습니다. 서버는 Docker 안에서 돌아갑니다.

## 실행 순서 (Windows PowerShell)

### 1) 코드 받기
```powershell
cd C:\dev
git clone https://github.com/<GitHub계정>/readable.git
cd readable
```

### 2) 백엔드 설정 파일(.env) 만들기
```powershell
cd C:\dev\readable\backend
Copy-Item .env.example .env
notepad .env
```
- `POSTGRES_PASSWORD=` 뒤의 값을 **직접 정한 비밀번호로 바꾸고** 저장합니다.
- 나머지 값은 그대로 둬도 됩니다.
- `.env`는 git에 올라가지 않습니다. 비밀번호를 다른 사람에게 보내거나 문서에 적지 마세요.
- ⚠️ DB는 **처음 만들어질 때**의 비밀번호로 고정됩니다. 나중에 `.env`의 비밀번호만 바꾸면 접속이 안 됩니다.

### 3) DB + API 켜기, 샘플 데이터 넣기
```powershell
docker compose up -d --build                             # 처음에는 이미지를 만드느라 몇 분 걸림
docker compose ps                                        # readable-db, readable-api 둘 다 (healthy) 가 될 때까지 기다림
docker compose exec api python -m scripts.seed_sample    # 표 4개 만들기 + [샘플] 데이터 (처음 한 번)
```
확인: 브라우저에서 http://127.0.0.1:8000/health 를 열면 `{"status":"ok"}`가 보여야 합니다. API 문서는 http://127.0.0.1:8000/docs 에 있습니다.

- 샘플 데이터 스크립트는 여러 번 실행해도 데이터가 중복으로 쌓이지 않습니다.

### 4) 프론트엔드 설정과 실행
**새 PowerShell 창**을 열고 실행합니다. 이 창은 개발 서버가 계속 차지합니다.
```powershell
cd C:\dev\readable\frontend
Copy-Item .env.example .env      # 기본값 그대로 사용 (API 주소 http://127.0.0.1:8000, 실제 모드)
npm install                      # 처음 한 번 (node_modules 폴더 생성)
npm run dev
```
- ⚠️ 프론트 `.env`의 값은 브라우저에서 누구나 볼 수 있습니다. **비밀값은 절대 넣지 마세요.**

### 5) 화면 열기
브라우저에서 **http://localhost:5173** 을 엽니다.
- 예를 들어 "모험"으로 검색하면 [샘플] 책 카드 3장이 나옵니다.
- 카드를 누르면 상세 화면과 소장 도서관 링크가 나옵니다.

## 끄기

```powershell
# 화면: 개발 서버 창에서 Ctrl+C

# DB + API (backend 폴더에서)
cd C:\dev\readable\backend
docker compose stop      # 잠깐 끄기 → 다시 켜기: docker compose start
docker compose down      # 컨테이너 정리 → 다시 켜기: docker compose up -d
```
위 명령들은 **DB 데이터를 지우지 않습니다.**

백엔드 코드나 `.env`를 바꿨을 때 다시 반영하는 방법입니다. DB 데이터는 그대로 남습니다.
```powershell
docker compose up -d --build              # 백엔드 코드를 바꿨을 때
docker compose up -d --force-recreate api # backend/.env 만 바꿨을 때
```

### ⚠️ DB 데이터가 지워지는 명령 (함부로 실행 금지)
| 명령 | 결과 |
|---|---|
| `docker compose down -v` | 컨테이너 + **DB 데이터(볼륨) 삭제** |
| `docker volume rm backend_pgdata` | **DB 데이터 삭제** |
| `docker system prune --volumes` | 쓰지 않는 볼륨 전부 삭제 (**DB 데이터가 포함될 수 있음**) |

`-v`는 "볼륨(데이터 저장 공간)까지 지우기"라는 뜻입니다. 실제 데이터를 넣은 뒤에는 특히 조심하세요.

## 자주 생기는 문제

| 증상 | 원인 | 해결 |
|---|---|---|
| 화면에 **"서버에 연결할 수 없어요"** | ① 주소를 `127.0.0.1:5173`으로 열었음 ② API가 꺼져 있음 ③ 10초 넘게 응답이 없음 | ① **`http://localhost:5173`** 으로 열기. CORS는 localhost만 허용합니다. ② `backend`에서 `docker compose ps`로 상태를 확인하고, `docker compose up -d`로 켠 뒤 화면의 "다시 시도"를 누르기 ③ `docker compose logs -f api`로 로그 확인 |
| 검색하면 "일시적인 오류가 생겼어요" | 표와 샘플 데이터를 아직 넣지 않았음 (표가 없어 서버 오류) | 3)의 `docker compose exec api python -m scripts.seed_sample` 실행 |
| `docker` 명령이 오류 (`cannot connect` / `pipe` / `daemon`) | **Docker Desktop이 꺼져 있음** | Docker Desktop을 실행하고 고래 아이콘이 "running"이 된 뒤 다시 실행 |
| `port is already allocated` (8000 또는 5432) | 다른 프로그램(PC에 직접 설치한 PostgreSQL, 직접 켠 uvicorn 등)이 그 포트를 사용 중 | `Get-NetTCPConnection -LocalPort 8000` (또는 `5432`)로 사용 중인 프로그램 번호(OwningProcess)를 찾아 그 프로그램을 끄기 |
| `npm run dev`가 `Port 5173 is already in use` | 다른 창에서 개발 서버가 이미 켜져 있음 | 그 창에서 Ctrl+C. 다른 포트로 바꾸지 마세요. CORS 허용 주소가 5173이라서 다른 포트에서는 연결이 실패합니다 |
| API가 계속 (unhealthy) / 재시작 반복 | `.env` 값 오류 (DB 비밀번호 불일치, `RECOMMENDER` 오타, `CORS_ALLOW_ORIGINS`에 `*`) | `docker compose logs api`에서 오류 문장 확인. 모르는 설정값이 있으면 서버가 일부러 켜지지 않습니다 |
| `.env`를 바꿨는데 그대로 | 다시 시작하지 않았음 | 백엔드: `docker compose up -d --force-recreate api` / 프론트: 개발 서버를 Ctrl+C로 껐다 `npm run dev` |

## 시연 안전장치: 가짜 데이터 모드

시연 중에 백엔드에 문제가 생기면, 화면만 가짜 데이터로 계속 보여줄 수 있습니다.

1. `frontend\.env`에서 한 줄을 바꿉니다.
   ```
   VITE_API_MODE=mock
   ```
2. 개발 서버를 껐다 켭니다. `Ctrl+C` 후 `npm run dev`를 실행합니다.
3. 화면 위에 노란색 **"가짜 데이터 모드"** 띠가 보이면 성공입니다. 이때는 백엔드 없이 동작합니다.
4. 끝나면 `VITE_API_MODE=real`로 되돌리고 개발 서버를 다시 켭니다.

가짜 모드에서만 쓸 수 있는 상태 화면 확인용 주소(`?mock_delay=`, `?mock_fail=`)는 [frontend/README.md](frontend/README.md)에 있습니다.

## 테스트

```powershell
# 백엔드 (처음 한 번: 파이썬 환경 만들기)
cd C:\dev\readable\backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt

.venv\Scripts\python -m pytest -q     # 전부 passed 면 성공. 메모리 SQLite를 써서 Docker가 꺼져 있어도 되고, 실제 DB를 건드리지 않음

# 프론트엔드
cd C:\dev\readable\frontend
npm run lint      # 코드 검사 (oxlint)
npm run build     # 타입 검사 + 배포용 파일 만들기 (dist/)
```

## 문서

| 문서 | 내용 |
|---|---|
| [backend/README.md](backend/README.md) | 백엔드 실행 방법 2가지, 설정, DB 직접 보기, 폴더 구조 |
| [frontend/README.md](frontend/README.md) | 화면 실행, mock/real 전환, 상태 화면 확인 주소, 폴더 구조 |
| [docs/API명세.md](docs/API명세.md) | API 4개의 요청·응답 예시, 칸 뜻, 오류 코드 |
| [docs/DB구조.md](docs/DB구조.md) | 표 4개, 표 연결, AI팀 CSV 칸과 주의사항 |
| [docs/AI연동규약.md](docs/AI연동규약.md) | AI 추천 모델 입출력, 전달 방식 비교, 회의에서 정할 것 |
| [docs/VM배포메모.md](docs/VM배포메모.md) | Azure VM(Ubuntu) 배포: Docker, Nginx, HTTPS, 방화벽, 프론트 올리기 |
| [docs/작업일지.md](docs/작업일지.md) | 단계별로 한 일, 문제와 해결 |
| [docs/기술스택.md](docs/기술스택.md) | 쓰는 기술: 무엇 / 왜 / 어디에 |
| [docs/결정기록.md](docs/결정기록.md) | 중요한 선택: 무엇을 / 왜 / 다른 선택지 |

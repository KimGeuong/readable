# Azure VM(Ubuntu) 배포 메모

> 대상: Ubuntu 22.04 / 24.04 LTS. 아래 `$`로 시작하는 줄은 VM의 터미널(SSH)에서 실행합니다.
> `<...>` 부분은 내 값으로 바꿉니다.

## 전체 그림

```
인터넷 ──443(HTTPS)/80──▶ [Nginx] ──▶ 127.0.0.1:8000 [api 컨테이너] ──▶ db:5432 [db 컨테이너]
                           VM에 직접 설치          Docker                     Docker
```
- 외부에 여는 문은 **80, 443(Nginx)과 22(SSH)뿐**입니다.
- 8000(FastAPI)과 5432(DB)는 `127.0.0.1`에만 열려 있어서 VM 밖에서는 접속할 수 없습니다.

---

## 0. VM 만들 때 (Azure Portal)
- 이미지: Ubuntu Server 24.04 LTS
- 크기: 메모리 2GB 이상 권장 (예: B2s). 나중에 AI 모델을 VM에서 직접 돌리면 더 필요합니다.
- 인증: SSH 키 권장
- 공용 IP의 **DNS 이름 레이블**을 설정하면 `<이름>.<지역>.cloudapp.azure.com` 주소가 생깁니다. 도메인이 없어도 HTTPS 인증서를 받을 수 있습니다.
- 인바운드 포트는 아래 [7. 방화벽](#7-방화벽-포트)을 따릅니다.

```bash
# 내 PC(PowerShell)에서 VM 접속
ssh <VM사용자>@<VM공용IP 또는 DNS이름>
```

## 1. Docker 설치 (공식 저장소)

```bash
$ sudo apt-get update
$ sudo apt-get install -y ca-certificates curl git
$ sudo install -m 0755 -d /etc/apt/keyrings
$ sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
$ sudo chmod a+r /etc/apt/keyrings/docker.asc
$ echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
$ sudo apt-get update
$ sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

# sudo 없이 docker 쓰기 → 설정 후 SSH를 끊었다가 다시 접속해야 적용됨
$ sudo usermod -aG docker $USER
```
확인:
```bash
$ docker --version
$ docker compose version
$ docker run --rm hello-world
```

## 2. 코드 받기

```bash
$ cd ~
$ git clone https://github.com/<GitHub계정>/readable.git
$ cd readable/backend
```
- 저장소가 비공개(private)이면 다음 중 하나로 인증합니다.
  - GitHub **Deploy key**: VM에서 `ssh-keygen`으로 키를 만들고, 저장소 Settings → Deploy keys에 읽기 전용으로 등록
  - 또는 `gh auth login`
- `.gitattributes` 덕분에 줄바꿈이 LF라서 리눅스에서 그대로 실행됩니다.

## 3. .env 만들기

```bash
$ cp .env.example .env
$ openssl rand -base64 24      # 랜덤 비밀번호 하나 만들기 → 복사
$ nano .env                    # POSTGRES_PASSWORD= 뒤에 붙여넣기, 저장: Ctrl+O, Enter, 나가기: Ctrl+X
$ chmod 600 .env               # 나만 읽을 수 있게
```
- `DB_HOST=127.0.0.1`은 그대로 둬도 됩니다. api 컨테이너 안에서는 docker-compose.yml이 `DB_HOST=db`로 덮어씁니다.
- `.env`는 git에 올라가지 않습니다. VM에서 직접 만들고 **비밀번호는 따로 안전하게 보관**합니다.
- ⚠️ DB는 **처음 만들어질 때**의 비밀번호로 고정됩니다. 나중에 `.env` 비밀번호만 바꾸면 접속이 안 됩니다.
- **CORS**: 프론트엔드를 열 주소를 적습니다. 끝에 `/`는 붙이지 않습니다.
  ```
  CORS_ALLOW_ORIGINS=https://<도메인>
  ```
  프론트와 API를 같은 도메인으로 서비스하면(아래 10번) 브라우저가 CORS 검사를 하지 않습니다. 그래도 정확한 주소를 적어 둡니다.

## 4. 실행

```bash
$ docker compose up -d --build     # 이미지 만들기 + DB/FastAPI 켜기 (DB가 healthy 된 뒤 api 시작)
$ docker compose ps                # 두 개 모두 (healthy) 인지 확인
$ docker compose exec api python -m scripts.seed_sample   # 표 만들기 + [샘플] 데이터 (실제 데이터 전까지)
$ curl http://127.0.0.1:8000/health                       # {"status":"ok"}
```
- 문제가 있을 때: `docker compose logs -f api` (나가기: Ctrl+C)
- `restart: unless-stopped`라서 VM을 재부팅해도 자동으로 다시 켜집니다.

## 5. Nginx (외부 요청을 FastAPI로 전달)

**Nginx**는 인터넷에서 오는 요청을 받아서 안쪽의 FastAPI(127.0.0.1:8000)로 넘겨주는 "문지기"입니다. 이런 역할을 **리버스 프록시**라고 합니다. HTTPS 처리도 Nginx가 맡습니다.

```bash
$ sudo apt-get install -y nginx
$ sudo nano /etc/nginx/sites-available/readable
```
내용:
```nginx
server {
    listen 80;
    server_name <도메인 또는 DNS이름>;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```
적용:
```bash
$ sudo ln -s /etc/nginx/sites-available/readable /etc/nginx/sites-enabled/
$ sudo rm /etc/nginx/sites-enabled/default      # 기본 환영 페이지 끄기
$ sudo nginx -t                                 # 설정 문법 검사 (successful 이면 OK)
$ sudo systemctl reload nginx
```
확인 (내 PC에서): `http://<도메인>/health`

## 6. HTTPS (Let's Encrypt 무료 인증서)

```bash
$ sudo apt-get install -y certbot python3-certbot-nginx
$ sudo certbot --nginx -d <도메인 또는 DNS이름>    # 이메일 입력, 약관 동의, HTTP→HTTPS 자동 이동 선택
$ sudo certbot renew --dry-run                     # 자동 갱신 테스트 (인증서는 90일마다 자동 갱신됨)
```
- 80번 포트가 열려 있어야 인증서 발급이 됩니다.
- 확인 (내 PC에서): `https://<도메인>/health`, `https://<도메인>/docs`

## 7. 방화벽 (포트)

**Azure NSG**(Azure Portal → VM → 네트워킹, 인바운드 규칙):

| 포트 | 용도 | 허용 대상 |
|---|---|---|
| 22 | SSH | **내 IP만** |
| 80 | HTTP (인증서 발급, HTTPS로 이동) | 모두 |
| 443 | HTTPS | 모두 |
| ~~8000~~, ~~5432~~ | FastAPI, DB | **열지 않음** |

**VM 안의 ufw**(Ubuntu 방화벽, 이중 잠금):
```bash
$ sudo ufw allow OpenSSH        # ⚠️ 이것부터! 안 하면 SSH가 끊겨 VM에 못 들어감
$ sudo ufw allow 'Nginx Full'   # 80, 443
$ sudo ufw enable
$ sudo ufw status
```
> ⚠️ Docker가 연 포트는 ufw 규칙을 **우회**합니다. 그래서 docker-compose.yml에서 `"127.0.0.1:8000:8000"`, `"127.0.0.1:5432:5432"`처럼 **127.0.0.1을 절대 빼면 안 됩니다**. `"8000:8000"`으로 바꾸면 ufw가 있어도 외부에 열릴 수 있습니다.

외부에서 막혀 있는지 확인 (내 PC에서, 연결 실패가 정상):
```powershell
Test-NetConnection <VM공용IP> -Port 8000
Test-NetConnection <VM공용IP> -Port 5432
```

## 8. 코드 업데이트할 때

```bash
$ cd ~/readable/backend
$ git pull
$ docker compose up -d --build     # 바뀐 이미지만 다시 만들고 재시작 (DB 데이터는 유지)
$ docker compose ps
```
- `.env.example`에 새 항목이 생겼으면 `.env`에도 추가합니다.
- 표 구조(models.py)가 바뀌었으면 `create_all`이 기존 표를 고치지 않습니다. 이때는 README의 "표 구조가 바뀌었을 때"를 참고합니다.

## 9. 백업

```bash
$ cd ~/readable/backend
$ docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > ~/backup_$(date +%F).sql
```
되돌리기 (빈 DB에):
```bash
$ docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < ~/backup_<날짜>.sql
```

## 10. 프론트엔드 올리기 (정적 파일)

프론트엔드는 빌드하면 HTML·JS·CSS 파일(`dist/`)이 됩니다. 이 파일들은 Nginx가 그대로 보내 주면 됩니다.

```bash
# Node.js 설치 (한 번만, 22 이상)
$ curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
$ sudo apt-get install -y nodejs

$ cd ~/readable/frontend
$ cp .env.example .env
$ nano .env      # VITE_API_BASE_URL=/   VITE_API_MODE=real   (/ = 화면과 같은 주소. 로그인 쿠키·구글 로그인에 필요)
$ npm ci         # package-lock.json 그대로 설치
$ npm run build  # → dist/
$ sudo mkdir -p /var/www/readable
$ sudo rsync -a --delete dist/ /var/www/readable/
```
Nginx 설정(`/etc/nginx/sites-available/readable`)의 `location /` 부분을 아래처럼 나눕니다.
```nginx
    root /var/www/readable;

    # 화면 (빌드 결과)
    location / {
        try_files $uri /index.html;
    }

    # API → FastAPI
    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
```
```bash
$ sudo nginx -t && sudo systemctl reload nginx
```
- 프론트 `.env`를 바꿨으면 **다시 `npm run build`**를 해야 적용됩니다. 값이 빌드 파일 안에 들어가기 때문입니다.
- `.env`의 값은 누구나 볼 수 있으니 비밀값은 넣지 않습니다.

## 11. 구글 로그인 (VM에 HTTPS가 생긴 뒤, 구글 로그인 L2)

구글 로그인은 **HTTPS 주소가 생긴 뒤에** 켭니다. 구글은 http(localhost 제외)로 돌아오는 주소를 받지 않고, 우리 서버도 `GOOGLE_REDIRECT_URI`가 `https://…`가 아니면 켜지지 않습니다.

1. **Google Cloud 콘솔** → 사용자 인증 정보 → OAuth 클라이언트 → **승인된 리디렉션 URI**에 추가
   ```
   https://<도메인>/api/auth/google/callback
   ```
   - 내 PC용 `http://localhost:5173/api/auth/google/callback`은 그대로 둬도 됩니다.
   - 여러 사람이 쓰려면 OAuth 동의 화면의 게시 상태를 "테스트 → 프로덕션"으로 바꾸는 검토가 필요합니다 (테스트 상태는 등록한 테스트 사용자만 로그인 가능).
2. **VM의 `backend/.env`**에 추가 (값은 `nano`로 직접 붙여넣기, 채팅·문서에 적지 않기)
   ```
   GOOGLE_CLIENT_ID=…
   GOOGLE_CLIENT_SECRET=…
   GOOGLE_REDIRECT_URI=https://<도메인>/api/auth/google/callback
   COOKIE_SECURE=true
   ```
   ```bash
   $ chmod 600 .env
   $ docker compose up -d --force-recreate api
   $ docker compose exec api python -m scripts.create_tables   # oauth_accounts 표 (없는 표만)
   ```
3. **Nginx 접속 로그에서 구글 code 빼기** ⚠️
   - Nginx 기본 접속 로그는 주소의 `?` 뒤까지 남겨서, 구글이 돌려보내는 `code=…&state=…`가 `/var/log/nginx/access.log`에 기록됩니다. (FastAPI 쪽 로그는 `app/log_filter.py`가 이미 가림)
   - 10번 설정의 `location /api/` **옆에** 아래 블록을 추가합니다 (Nginx는 더 긴 주소가 맞는 블록을 씀).
   ```nginx
    # 구글 로그인 주소: 접속 로그를 남기지 않음 (주소에 code·state가 들어 있음)
    location /api/auth/google/ {
        access_log off;
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
   ```
   ```bash
   $ sudo nginx -t && sudo systemctl reload nginx
   ```
4. 확인: `https://<도메인>/api/auth/google/enabled` → `{"enabled":true}`, 로그인 화면에 "구글로 계속하기"
   - 구글로 로그인한 뒤 `sudo grep -c 'code=' /var/log/nginx/access.log` 가 늘지 않으면 성공

## ⚠️ DB 데이터가 지워지는 명령 (함부로 실행 금지)

| 명령 | 결과 |
|---|---|
| `docker compose down -v` | 컨테이너 + **DB 데이터(볼륨) 삭제** |
| `docker volume rm backend_pgdata` | **DB 데이터 삭제** |
| `docker system prune --volumes` | 사용하지 않는 모든 볼륨 삭제 (**DB 데이터 포함될 수 있음**) |

데이터를 지우지 않는 명령: `docker compose stop`, `docker compose down`(`-v` 없이), `docker compose restart`, `docker compose up -d --build`

## 나중에 할 일 (지금은 안 해도 됨)
- 실제 사용자 IP를 로그에 남기려면 uvicorn의 프록시 헤더 설정(`--forwarded-allow-ips`)을 함께 조정
- 비밀값을 Azure Key Vault로 옮기기
- 정기 백업 자동화 (cron)

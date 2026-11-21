# 읽어볼래 FastAPI 서버 이미지
# 만들기: docker compose build   (보통은 docker compose up -d --build 로 한 번에)

# 1) 파이썬 3.13이 설치된 가벼운 리눅스(Debian slim)에서 시작
FROM python:3.13-slim

# 2) 파이썬 기본 설정
#    - .pyc 파일을 만들지 않음 / 로그를 바로바로 출력 / pip 캐시를 남기지 않음(이미지 크기 줄이기)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# 3) 컨테이너 안의 작업 폴더
WORKDIR /app

# 4) 패키지 목록만 먼저 복사해서 설치
#    → 코드만 바뀌었을 때는 이 단계를 다시 하지 않아서(캐시) 빌드가 빠름
COPY requirements.txt .
RUN pip install -r requirements.txt

# 5) 실행에 필요한 코드만 복사 (테스트, .env 등은 .dockerignore로 제외)
COPY app ./app
COPY scripts ./scripts

# 6) 관리자(root)가 아닌 일반 사용자로 실행 → 혹시 뚫려도 피해를 줄임
RUN useradd --create-home --uid 1000 appuser
USER appuser

# 7) 이 컨테이너는 8000번 포트를 쓴다는 표시 (실제 공개 여부는 docker-compose.yml의 ports가 결정)
EXPOSE 8000

# 8) 서버 실행. 컨테이너 안에서는 0.0.0.0 이어야 바깥(호스트)에서 들어올 수 있음
#    --reload 는 개발용이라 쓰지 않음
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

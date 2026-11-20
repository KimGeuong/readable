# 읽어볼래 백엔드

## 실행 방법 (Windows, 1단계)
```powershell
cd C:\dev\readable\backend
python -m venv .venv                       # 처음 한 번만
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
- API 문서: http://127.0.0.1:8000/docs
- 테스트: `.venv\Scripts\python -m pytest -q`

## 폴더 구조
```
backend/
  app/
    main.py        앱 시작점, 라우터를 모음
    schemas.py     요청/응답 데이터 모양 (Pydantic)
    mock_data.py   [샘플] 가짜 데이터 (3단계에서 DB로 대체)
    routers/       주소별 기능 (health, recommend, books, libraries)
  tests/           API 테스트
```

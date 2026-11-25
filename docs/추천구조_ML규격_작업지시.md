# 추천 구조 · ML 규격 Mock 작업 지시서 (L4 · Claude Code용)

> 이 파일 하나만 읽으면 작업할 수 있게 정리했습니다.
> 작성: 11/26(목). 작업자: Backend 담당. 시작 지점: `main` = `82af360` (태그 `v6-clarify`) 이후의 docs 커밋
> 근거: ML팀 · 데이터팀 답변(11/25, `docs/AI연동규약.md` 9장), PM 「추가 개발 요구사항 v0.3」 6장(실제 데이터 · ML 연동 준비). 앞 작업: L0~L3 작업지시서. 앞에서 정한 규칙은 이번에도 모두 그대로다.

---

## 0. 이번 작업의 범위 — 꼭 먼저 읽기

**목표:** 진짜 ML이 오기 전에, ML팀이 알려 준 **입력 · 출력 모양 그대로** 가짜(Mock) 추천 구조를 만들어 둔다. 12월에 진짜 모델이 오면 **설정 이름과 연결 부분만** 바꾸면 되게 한다.

**원칙: 기본 동작은 하나도 바뀌지 않는다.**
- `.env`의 `RECOMMENDER`가 없거나 `mock`이면 **지금과 완전히 같다** (같은 책 · 순서 · 점수 · 이유). 기존 pytest 549개 · ui-check 139/142개가 그대로 통과해야 한다.
- 새 추천기는 `RECOMMENDER=ml_mock`으로 **켤 때만** 동작한다.
- 화면(frontend)은 고치지 않는다. 새 추천기의 점수 · 이유는 지금 응답 칸(`score`, `reason`)에 그대로 담긴다.

**이번에 하는 것 (백엔드만)**
1. **수요 점수 표** `demand_scores` (ML팀 CSV 칸과 같은 모양) + **CSV 불러오기 스크립트**
2. **취향 모델 약속** `TasteModel` (ML팀 Endpoint 요청 · 응답 모양) + **가짜 취향 모델** `MockTasteModel`
3. **새 추천기** `MlMockRecommender` (`RECOMMENDER=ml_mock`): 취향 후보 최대 50권 → 수요 점수와 합치기 → 최종 점수 = 취향 × 0.8 + 수요 × 0.2 (`.env` 설정값) → 최대 5권, 일치 키워드로 추천 이유
4. **문학 샘플 책 스크립트** (따로 실행할 때만 들어감, 지우는 옵션 포함)

**이번에 하지 않는 것**
- 진짜 Azure ML 연결(키 · 주소), 실데이터 적재, books 표에 칸 추가(`literature_region` · `genre`), 동화 기본 제외 → 12월 실데이터 작업
- 화면 변경, 기존 DB 표 변경, 기본 추천기(mock) 결과 변경, 새 패키지

**고쳐도 되는 파일 (이 밖은 고치지 않는다)**
- `backend/app/` 안의 **새 파일**
- `backend/app/recommender.py`: 약속에 **선택 인자 `context` 추가**, `MockRecommender`는 인자만 받고 무시, `build_recommender`에 `ml_mock` 추가. **기존 로직(`filter_candidates`, `fake_score`, Mock 계산) 수정 금지**
- `backend/app/models.py`: **새 표 클래스 추가만** (기존 클래스 수정 금지)
- `backend/app/routers/recommend.py`: 추천기에 `context`를 넘기는 부분만 (L3 거르기 규칙 · 응답 만들기는 그대로)
- `backend/app/config.py` · `main.py`: 새 설정 읽기 · 서버 시작 때 검사만
- `backend/scripts/`: **새 파일만** (`seed_sample.py` · `create_tables.py` 수정 금지)
- `backend/tests/`: 새 파일 추가, `conftest.py`는 픽스처 추가만. 기존 테스트 파일은 수정 금지 (예외: 1단계에서 허락받은 것 — 예상: `test_tables.py`의 새 표 이름 한 줄)
- `backend/.env.example`, `backend/README.md`, `docs/` 안의 파일, 루트 `README.md`(5단계 문서 정리에서만)
- **고치지 않는 것:** `frontend/` 전부, `crud.py` · `security.py` · `schemas.py` · auth · bookshelf · google · `origin_check.py` · `clarifier.py` · `preferences.py` · `literature_rules.py`, Docker 설정, requirements
- `.env` 파일은 Claude Code가 열거나 고치지 않는다.

---

## 1. 절대 지켜야 할 규칙

1. CLAUDE.md의 모든 규칙
2. **작업은 `ml-mock` 브랜치에서 한다.**
3. 기존 pytest 549개, ui-check 139개(구글 설정 있음) / 142개(없음)는 고치지 않고 그대로 통과해야 한다 (예외: 4장 6번에서 허락받은 것만). **ui-check는 `RECOMMENDER=mock` + 기본 샘플 DB 기준**이다.
4. **검색 문장 · 답 · 설문 값은 로그에 남기지 않는다.** 로그에 남겨도 되는 것: 모델 버전 · 후보 수 · 걸린 시간 · 건너뛴 줄 수.
5. **Mock 결과를 진짜 추천처럼 보이게 하지 않는다** (PM 6.2): 새 추천기의 추천 이유는 `[샘플]`로 시작한다.
6. 중요한 검사는 **그 코드를 잠깐 빼고 테스트가 실패하는지** 확인한 뒤 되돌리고, 결과를 보고에 적는다 (L3 교훈).
7. 문서는 편집 기능으로 고친다 (PowerShell로 덧붙이지 않기). 보이지 않는 문자는 `chr(0x2028)`처럼 코드로 쓴다.
8. 한 단계가 끝날 때마다 멈추고, 보고에 `git status`와 `git diff main --stat`을 붙인 뒤 사용자의 "다음"을 기다린다.

---

## 2. 바뀌면 안 되는 동작

- 기존 API 15개의 요청 · 응답 모양 (새 API 없음)
- `RECOMMENDER` 없음/`mock`일 때 `/api/recommend` 결과 (예: "모험" → 0.90 · 0.82 · 0.58), L3 언어권 · 형식 거르기, 추가 질문 · 설문 · 구글 복귀
- 기존 DB 표 8개와 데이터, 로그인 · 책장 · 이어서 담기
- 서버 시작 검사들 (RECOMMENDER · CLARIFIER · COOKIE_SECURE · CORS · GOOGLE_ 설정)

---

## 3. 설계 (정해진 값)

### 3-1. 흐름 (`RECOMMENDER=ml_mock`일 때)
```
router (/api/recommend)
  └ recommender.recommend(db, 합친 문장, genre, lib_codes, top_k, context=RecommendContext)
       MlMockRecommender
         1) TasteModel.candidates(TasteRequest)  ← ML팀 Endpoint와 같은 모양 (지금은 MockTasteModel)
              → 후보 최대 50권 {isbn13, taste_score 0~1, keywords}
         2) 모델 출력 검사 (이상한 줄은 버림)
         3) demand_scores 표와 합치기 → 수요 점수가 없는 책은 제외 (ML팀 규칙)
         4) final = TASTE_WEIGHT × taste + DEMAND_WEIGHT × demand (기본 0.8 / 0.2)
         5) final 높은 순 → top_k (적으면 채우지 않음), 이유 = 일치 키워드 문장
  └ (L3 그대로) 언어권·형식을 골랐으면 router가 50권을 받아 KDC 규칙으로 한 번 더 거름 → 응답
```

### 3-2. 수요 점수 표 `demand_scores` (새로, ML팀 CSV와 같은 칸)
| 칸 | 모양 | 규칙 |
|---|---|---|
| `isbn13` | String(13), 기본키, `books.isbn13` 참조(책 삭제 시 함께 삭제) | 13자리 숫자 |
| `predicted_demand` | Float | 0 이상 (향후 대출 수 예측) |
| `demand_score` | Float | 0~1 |
| `model_version` | String(50) | 비어 있으면 안 됨 |
| `generated_at` | DateTime(UTC) | 예측을 만든 시각 |
| `prediction_start` · `prediction_end` | Date | start ≤ end |
| `loaded_at` | DateTime(UTC) | 불러온 시각 (서버가 넣음) |

- `create_tables`로 만든다 (없는 표만). 사용자가 `docker compose exec api python -m scripts.create_tables` 실행.

### 3-3. CSV 불러오기 `scripts/load_demand_csv.py` (새로)
- 실행: `python -m scripts.load_demand_csv <파일> [--dry-run]`
- UTF-8 (BOM 허용). 머리줄은 정확히 7칸 `isbn13, predicted_demand, demand_score, model_version, generated_at, prediction_start, prediction_end` (순서는 달라도 됨, 빠지거나 모르는 칸이 있으면 오류)
- 줄마다 검사: isbn13은 13자리 숫자 **문자열** (`9.79E+12`처럼 바뀐 값이면 "엑셀로 저장하면서 바뀐 것 같아요" 오류), 점수 0~1, 수요 0 이상, 날짜 ISO 형식, start ≤ end, 파일 안 같은 isbn 두 번 금지
- **하나라도 오류면 아무것도 쓰지 않는다** (줄 번호와 이유만 출력, 값은 출력하지 않음). 통과하면 한 번에 덮어쓰기(같은 isbn은 교체)
- DB에 없는 책은 건너뛰고 개수만 출력 (ML팀 결과에 우리 DB에 없는 책이 있을 수 있음)
- `--dry-run`: 검사만 하고 쓰지 않음
- 검사 함수는 파일 · DB 없이 테스트할 수 있게 나눈다

### 3-4. 취향 모델 약속 `TasteModel` (새 파일 `app/taste_model.py`, ML팀 규격)
```
TasteRequest:  query(원문), answers([{question_id, choices, text, skipped}]),
               preferences({regions, forms, story_types, moods, topics} 또는 없음),
               genre, lib_codes, max_candidates=50
TasteResponse: model_version(str), inference_ms(int),
               items: [{isbn13, taste_score(0~1), keywords([str])}]  — 최대 50개, 점수 높은 순
TasteModel.candidates(db, request) -> TasteResponse
```
- 나중에 Azure ML Online Endpoint(또는 FastAPI 추천 서버)를 부르는 클래스를 같은 약속으로 만들면 된다 (이번에는 만들지 않음).
- **모델 출력 검사 (추천기 쪽, 진짜 모델 대비 안전장치):** isbn13이 13자리 숫자가 아님 · 점수가 0~1 밖이거나 숫자가 아님 · 같은 isbn 중복 → 그 줄은 버림. 50개 넘으면 앞 50개만. 키워드는 문자열 · 20자 이하 · 최대 5개만 남김. 버린 줄 수만 로그에.

### 3-5. 가짜 취향 모델 `MockTasteModel` (정해진 규칙)
- **후보:** `filter_candidates(db, None, genre, lib_codes)` (소장 + 인기 제외 + 장르) → 언어권 · 형식을 골랐으면 `literature_rules.matches`로 거름
- **키워드 사전 `MOCK_KEYWORDS`** (한 곳에 상수로): 성장 · 위로 · 따뜻 · 잔잔 · 힐링 · 가족 · 우정 · 사랑 · 이별 · 추리 · 미스터리 · 판타지 · 모험 · 일상 · 여행 · 바다 · 고양이 · 역사 · 긴장 · 유쾌 · 희망 · 상처 · 회복 · 관계 · 꿈
- **물어본 단어:** 원문 + 건너뛰지 않은 답(선택 · 직접 입력) + 설문의 이야기 유형 · 분위기 · 주제를 합친 글자에 들어 있는 사전 단어
- **책의 키워드:** 물어본 단어 중 그 책의 제목 + 소개에 들어 있는 것 (사전 순서, 최대 5개)
- **취향 점수:** `기본 0.30~0.70` (원문 + isbn13의 SHA-256로 만든 고정값) `+ 0.15 × 키워드 수`, 최대 1.0, 소수 둘째 자리. 같은 입력이면 항상 같은 값
- 점수 높은 순(같으면 isbn 순), 최대 50개. `model_version="mock-taste-0.1"`, `inference_ms`는 실제 걸린 시간

### 3-6. 새 추천기 `MlMockRecommender` (`RECOMMENDER=ml_mock`)
- 3-1의 1)~5). 수요 점수는 후보 isbn으로 **한 번에** 조회
- 최종 점수는 소수 둘째 자리, 정렬은 (최종 점수 ↓, 취향 점수 ↓, isbn ↑)
- **추천 이유:** 키워드가 있으면 `[샘플] 취향 키워드 '성장 · 가족'이 책 소개와 겹쳐요 (인기 목록 밖의 소장 도서)` (키워드는 최대 3개, " · "로). 없으면 `None` → router의 기본 문장. 확률 · 퍼센트처럼 보이는 숫자는 이유에 넣지 않는다 (PM 6.2)

### 3-7. 추천기 약속 확장 (선택 인자)
```python
@dataclass
class RecommendContext:
    query: str                      # 원문 (합치기 전)
    answers: list[ClarifyAnswer-같은 dict]
    preferences: dict | None

def recommend(self, db, query, genre, lib_codes, top_k, *, context: RecommendContext | None = None)
```
- `MockRecommender`는 `context`를 받기만 하고 **쓰지 않는다** → 결과 그대로
- router는 두 호출(일반 · 50권) 모두 `context=`를 넘긴다. 그 밖의 router 코드는 그대로

### 3-8. 설정 (`backend/.env`, 모두 선택)
| 이름 | 기본 | 규칙 (어기면 서버 시작 실패) |
|---|---|---|
| `RECOMMENDER` | `mock` | `mock` · `ml_mock` |
| `TASTE_WEIGHT` | `0.8` | 0~1 숫자 |
| `DEMAND_WEIGHT` | `0.2` | 0~1 숫자, **두 값의 합 = 1** (±0.001) |
- `.env.example`에 세 줄을 주석으로 추가 (값은 기본값)

### 3-9. 문학 샘플 책 `scripts/seed_literature_sample.py` (새로, **따로 실행할 때만**)
- `[샘플]` 문학책 **15권**, ISBN `9790000000201`~`9790000000215` (테스트 픽스처의 101~번과 겹치지 않게)
  - 한국 소설 4 · 한국 시 2 · 한국 수필 2 · 한국 동화(813.8) 1 · 일본 소설 2 · 영미 소설 2 · 기타 외국 소설(프랑스 863 등) 2
  - 소개 글에 3-5 키워드 사전 단어가 골고루 들어가게 (시연용)
  - 소장: SAMPLE001 · SAMPLE002에 나눠서, 인기 목록에는 넣지 않음
- **가짜 수요 점수:** 이 15권 + 기존 샘플 5권 모두에 `demand_scores` 한 줄씩 (SHA-256 고정값, `model_version="sample-fake-0.1"`)
- 여러 번 실행해도 안전 (있는 줄은 건너뜀). 실행 결과에 추가한 책 · 수요 줄 수 출력
- `--remove`: 이 스크립트가 넣은 것만 지움 (`sample-fake-0.1` 수요 줄, 201~215번의 소장 · 책). **누군가의 내 책장에 담긴 책은 지우지 않고 개수만 알림**
- ⚠️ 이 책들이 들어가면 **기본 추천기(mock)의 결과도 바뀐다** (DB의 모든 소장 책이 후보라서). 그래서 **ui-check는 문학 샘플을 지운 상태에서 돌린다.** README에 "시연 전 넣기 / 점검 전 `--remove`"를 적는다.

---

## 4. 진행 순서 (단계마다 멈추기)

**준비 (사용자)**
```powershell
cd C:\dev\readable
git status
git switch main
git pull
git switch -c ml-mock
# docs\추천구조_ML규격_작업지시.md 로 이 파일을 넣은 뒤
git add docs
git commit -m "[11/26] L4 작업지시서: 추천 구조 · ML 규격 Mock"
git push -u origin ml-mock
```

1. **구조 파악 (코드 수정 없음, Plan 모드):** 바꿀/만들 파일, 3장 설계와 지금 코드가 부딪히는 곳, 추가할 테스트 목록, **바뀌어야 하는 기존 테스트 목록(6번)**, 설계 질문.
2. **수요 점수 표 + CSV 불러오기:** 표 클래스, 로더(검사 함수 분리), 테스트(정상 · 머리줄 오류 · 엑셀로 바뀐 isbn · 점수 범위 · 날짜 · 중복 · 오류 하나면 아무것도 안 씀 · DB에 없는 책 건너뜀 · dry-run). 사용자가 `docker compose up -d --build` → `create_tables`.
3. **취향 모델 약속 + MockTasteModel + 출력 검사:** 테스트(같은 입력 같은 결과, 키워드 규칙, 최대 50, 언어권 · 형식 거르기, 출력 검사가 이상한 줄을 버림 — **검사 코드를 빼면 실패하는지 확인**).
4. **MlMockRecommender + 약속 확장 + 설정:** 테스트(**`mock` 결과가 전과 같음**, 수요 없는 책 제외, 0.8/0.2 계산 확인, 가중치 바꾸면 순서 바뀜, 합이 1 아니면 시작 실패, 모르는 RECOMMENDER 시작 실패, 이유 문장 · `[샘플]`, 키워드 없으면 기본 이유, 로그에 문장 · 답 · 설문 없음).
5. **문학 샘플 스크립트 + 문서 + 최종 점검:** 스크립트와 `--remove` 테스트(메모리 DB), 문서 정리, 6장 점검 → main에 합치기, 태그 `v7-ml-mock`.

6. **기존 테스트 변경 허락 방식:** 기존 테스트는 원칙적으로 그대로 둔다. 새 표 때문에 반드시 실패하는 것(예상: `test_tables.py`의 새 표 이름 목록)이 있으면 **1단계에서 그 줄과 이유를 보고**하고, 허락받은 것만 같은 뜻으로 바꾼다 (주석 "L4 1단계 허락(11/26)").

**문서 정리 (해당 단계에서 바로)**
- `docs/AI연동규약.md`: TasteModel 약속(요청 · 응답 · 출력 검사), 수요 CSV 규칙과 로더 사용법, 최종 점수 식 · 설정, ML팀이 바꿀 곳(새 TasteModel 클래스 + `RECOMMENDER` 이름)
- `docs/DB구조.md`: `demand_scores` 표 (표 9개)
- `docs/결정기록.md`: 기본은 mock 유지 · ml_mock은 켤 때만 / 수요 없는 책 제외 / 가중치 `.env` · 합 1 / 출력 검사 / 이유에 `[샘플]` · 숫자 없음 / 문학 샘플은 따로 실행 · ui-check 전 `--remove`
- `docs/API명세.md`: 응답 모양은 같고 `ml_mock`일 때 score · reason의 뜻이 달라짐
- `docs/요구사항추적표.md`(PM v0.3 6장), `docs/구조설명.md`, `backend/README.md`, 작업일지 · 기술스택 · 발표예상질문
- **루트 `README.md` (5단계):** 설정 3개, 문학 샘플 넣기/지우기, 테스트 개수, 표 9개

---

## 5. 단계마다 / 마지막에 확인할 것

```powershell
cd C:\dev\readable\backend
.venv\Scripts\python -m pytest -q     # 기존 549개 + 새 테스트 모두 통과
cd ..\frontend
npm run ui-check                      # RECOMMENDER=mock, 문학 샘플 없음 → 139/139 그대로
cd ..
git diff main --stat
git diff main --dirstat=files,0       # frontend 변경 0, 0장 "고쳐도 되는 파일" 밖 없음
```

**사용자 직접 확인 (5단계)**
- [ ] `create_tables` → 새 표 `demand_scores`만 생김
- [ ] `RECOMMENDER` 없는 상태에서 "모험" → 0.90 · 0.82 · 0.58 그대로
- [ ] 문학 샘플 넣기 → `backend/.env`에 `RECOMMENDER=ml_mock` → `docker compose up -d --force-recreate api`
  - [ ] 화면에서 "가족 이야기가 있는 따뜻한 성장 소설" → 여러 권, 이유가 `[샘플] 취향 키워드 '…'`
  - [ ] 설문 한국문학 + 소설 → 여러 권, 일본문학 → 일본 소설
  - [ ] 추가 질문 · 구글 복귀 등 L3 기능 그대로
- [ ] `.env`의 `TASTE_WEIGHT=0.5`, `DEMAND_WEIGHT=0.5`로 바꾸면 순서가 달라짐 / `0.5`, `0.6`이면 서버가 안 켜짐(로그에 이유) → 되돌리기
- [ ] **되돌리기:** `RECOMMENDER` 줄 지우기(또는 `mock`) → 다시 켜기 → `seed_literature_sample --remove` → ui-check 139/139
- [ ] `docker compose logs api`에 검색 문장 · 답 · 설문 값 없음

모두 통과하면 사용자가 직접:
```powershell
git switch main
git merge ml-mock
git tag v7-ml-mock
git push
git push origin v7-ml-mock
```

---

## 6. 이번 작업 뒤로 미룬 것
- **실데이터 · ML 연동 (12/01~):** Azure ML Online Endpoint를 부르는 TasteModel(키는 `backend/.env`에만, 10초 제한 안에서), ML팀 수요 CSV를 로더로 불러오기, books 표 `literature_region` · `genre` 칸 → KDC 임시 규칙 교체, 동화 기본 제외, 응답 시간 측정(P95 5초)
- 기본 추천기를 `ml_mock`(또는 진짜 모델)로 바꿀 시점 · ui-check 기대값 정리 (실데이터가 들어올 때 함께)
- 화면에 키워드 칩 표시 등 (필요하면 디자인 v3 때)

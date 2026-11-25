# AI팀 연동 가이드 — 진짜 취향 모델 · 수요 CSV 붙이기

> 대상: AI팀(ML팀) 개발자, 또는 이 저장소에서 일하는 AI 코딩 도구. **이 파일 하나만 읽고** 진짜 모델을 붙일 수 있게 정리했습니다.
> 기준: `ml-mock` 브랜치(L4, 2026-11-26). 지금 추천기는 가짜(`mock` · `ml_mock`)이고, 12월에 진짜 모델로 바꿉니다.
> 더 자세한 배경: `docs/AI연동규약.md` 10장, `docs/추천구조_ML규격_작업지시.md`

---

## 0. 한 줄 요약

**`TasteModel` 약속을 지키는 클래스 하나를 만들고, `build_recommender`에 `RECOMMENDER` 이름 한 줄을 추가하면 됩니다.**
출력 검사 · 소장/인기 거르기 · 수요 점수 합치기 · 최종 점수 · 추천 이유 · API 응답은 이미 백엔드에 있고 그대로 재사용합니다.

```
화면 → POST /api/recommend → router → MlMockRecommender
                                         ├ ① TasteModel.candidates()   ← 여기만 진짜 모델로 바꿈
                                         ├ ② 출력 검사 (이상한 줄 버림, 50개)
                                         ├ ③ 소장 · 인기 제외 · 장르 · 도서관 거르기
                                         ├ ④ demand_scores 표와 합치기 (수요 없는 책 제외)
                                         ├ ⑤ 최종 = 0.8 × 취향 + 0.2 × 수요
                                         └ ⑥ 상위 top_k권 + 추천 이유
                             router: 언어권·형식을 골랐으면 kdc 규칙으로 한 번 더 → 응답
```

---

## 1. 바꿀 곳

| 무엇 | 파일 | 할 일 |
|---|---|---|
| 진짜 취향 모델 클래스 | **새 파일** `backend/app/azure_taste_model.py` (이름은 자유) | `TasteModel` 약속(`candidates(db, request) -> TasteResponse`)을 지키는 클래스 |
| 추천기 이름 | `backend/app/recommender.py`의 `build_recommender()` | `RECOMMENDER` 이름 추가 (아래 예). 다른 코드는 그대로 |
| 설정 읽기 | `backend/app/config.py` | Endpoint 주소 · 키를 `.env`에서 읽는 함수. 빠지거나 틀리면 서버 시작 때 오류 |
| 서버 시작 검사 | `backend/app/main.py`의 `lifespan` | 위 설정 검사 함수를 한 번 부름 (지금 `get_score_weights()`처럼) |
| 설정 예시 | `backend/.env.example` | 이름만, **값은 비워 둠** |
| 테스트 | `backend/tests/` 새 파일 | 진짜 Endpoint에 접속하지 않게 응답을 가짜로 바꿔치기 (아래 5장) |

**고치지 않는 곳**: `app/ml_mock_recommender.py`(합치기 · 점수 · 이유), `app/taste_model.py`의 약속과 `check_taste_output`, `routers/recommend.py`, `schemas.py`, 화면(`frontend/`), 기존 DB 표. API 요청 · 응답 모양은 프론트와의 약속이라 바꾸지 않습니다.

`build_recommender` 추가 예:
```python
if name == "azure_ml":
    from app.azure_taste_model import AzureTasteModel
    from app.config import get_azure_ml_settings, get_score_weights
    from app.ml_mock_recommender import MlMockRecommender

    taste_weight, demand_weight = get_score_weights()
    return MlMockRecommender(AzureTasteModel(get_azure_ml_settings()), taste_weight, demand_weight)
```
(함수 안에서 `import` 하는 이유: 그 파일들이 `recommender.py`를 불러 쓰므로, 맨 위에서 부르면 서로 불러오는 문제가 생깁니다.)

> 이름 `MlMockRecommender`는 지금 Mock 때 지은 것입니다. 진짜 모델에도 그대로 쓸 수 있고, 이름을 바꾸려면 따로 정합니다.

---

## 2. 약속: TasteRequest → TasteResponse

파이썬 정의는 `backend/app/taste_model.py`. Endpoint로 보낼 때는 아래 JSON 모양을 그대로 쓰면 됩니다.

### 2-1. 요청 `TasteRequest`

```json
{
  "query": "가족 이야기가 있는 따뜻한 성장 소설",
  "answers": [
    {"question_id": "mood", "choices": ["따뜻하고 잔잔한"], "text": null, "skipped": false},
    {"question_id": "theme", "choices": [], "text": null, "skipped": true}
  ],
  "preferences": {
    "regions": ["한국문학"], "forms": ["소설"],
    "story_types": ["성장"], "moods": ["위로와 공감"], "topics": ["가족"]
  },
  "genre": null,
  "lib_codes": null,
  "max_candidates": 50
}
```

| 칸 | 타입 | 범위 · 규칙 (백엔드가 이미 검사한 값) |
|---|---|---|
| `query` | 문자열 | 사용자가 쓴 **원문** 1~500자 (앞뒤 공백 제거). 설문으로 왔으면 `"취향 선택: 한국문학, 소설"` 같은 문장 |
| `answers` | 목록 (0~2개) | 추가 질문 답. 같은 `question_id` 두 번 없음 |
| `answers[].question_id` | 문자열 | `"mood"`(분위기) 또는 `"theme"`(이야기) |
| `answers[].choices` | 문자열 목록 | 그 질문의 선택지 안의 값만, 중복 없음. mood = 글의 분위기 8개, theme = 관심 주제 6개 (`backend/app/preferences.py`) |
| `answers[].text` | 문자열 또는 `null` | 직접 입력 1~100자 |
| `answers[].skipped` | 참/거짓 | `true`면 "잘 모르겠어요" → `choices`는 비고 `text`는 `null`. **무시하세요** |
| `preferences` | 객체 또는 `null` | 취향 설문. 설문을 안 했으면 `null`. 아래 5묶음 (생략한 묶음은 빈 목록) |
| `preferences.regions` | 문자열 목록 | `한국문학` · `일본문학` · `영미문학` · `기타 외국문학` |
| `preferences.forms` | 문자열 목록 | `소설` · `시` · `수필·에세이` · `동화` |
| `preferences.story_types` | 문자열 목록 | `로맨스` · `판타지` · `추리` · `성장` · `힐링` · `미스터리` |
| `preferences.moods` | 문자열 목록 | `따뜻하고 잔잔한` · `위로와 공감` · `몰입감 있는` · `유쾌하고 가벼운` · `생각할 거리가 있는` · `긴장감과 반전` · `성장과 도전` · `현실적인 이야기` |
| `preferences.topics` | 문자열 목록 | `관계와 사람` · `가족` · `일상과 휴식` · `상처와 회복` · `희망과 꿈` · `여운이 남는 이야기` |
| `genre` | 문자열 또는 `null` | 옛 장르 칸 (화면에서는 없어짐, API는 계속 받음). 예: `"문학"`, `"8"` |
| `lib_codes` | 문자열 목록 또는 `null` | 이 도서관에 있는 책만. `null`이면 전체 |
| `max_candidates` | 정수 | 지금 항상 50 |

- 언어권 · 형식 거르기 규칙(데이터팀): **같은 묶음 안은 OR, 묶음끼리는 AND**. 백엔드가 다시 거르지만, 모델이 미리 반영하면 후보를 덜 낭비합니다.

### 2-2. 응답 `TasteResponse`

```json
{
  "model_version": "taste-2026-12-01",
  "inference_ms": 420,
  "items": [
    {"isbn13": "9791190000001", "taste_score": 0.87, "keywords": ["성장", "가족", "따뜻"]},
    {"isbn13": "9791190000002", "taste_score": 0.81, "keywords": ["위로"]},
    {"isbn13": "9791190000003", "taste_score": 0.64, "keywords": []}
  ]
}
```

| 칸 | 타입 | 범위 · 규칙 |
|---|---|---|
| `model_version` | 문자열 | 모델 이름 · 버전. 로그에 남김 |
| `inference_ms` | 정수 | 모델이 계산하는 데 걸린 밀리초. 로그에 남김 |
| `items` | 목록 | **최대 50개, 취향 점수 높은 순** |
| `items[].isbn13` | **문자열** 13자리 숫자 | 숫자형(`9791190000001`)이나 지수 표기(`9.79E+12`)는 버려짐 |
| `items[].taste_score` | 숫자 0~1 | 문자열 `"0.87"`, `true`, `NaN`, 범위 밖은 버려짐 |
| `items[].keywords` | 문자열 목록 | 이 책이 사용자 취향과 겹치는 단어. 각 1~20자, 앞에서 5개만 씀. 추천 이유 문장에 최대 3개 들어감. **숫자 · 퍼센트가 들어간 키워드는 이유에 넣지 않음** |

파이썬에서는 JSON을 받아 이렇게 바꿔 돌려주면 됩니다 (칸 모양 검사는 백엔드가 함):
```python
TasteResponse(
    model_version=body["model_version"],
    inference_ms=int(body["inference_ms"]),
    items=[TasteItem(i.get("isbn13"), i.get("taste_score"), i.get("keywords", [])) for i in body["items"]],
)
```

### 2-3. 클래스 뼈대 (예시, 새 패키지 없이 파이썬 기본 `urllib`)

```python
import json, time, urllib.request
from app.taste_model import TasteItem, TasteRequest, TasteResponse

TIMEOUT_SECONDS = 8  # 화면 제한 10초 안에서 (DB · 응답 만들기 시간을 남김)

class AzureTasteModel:
    def __init__(self, settings):
        self.settings = settings  # 주소 · 키 (backend/.env 에서 읽은 값)

    def candidates(self, db, request: TasteRequest) -> TasteResponse:
        payload = json.dumps({
            "query": request.query, "answers": request.answers, "preferences": request.preferences,
            "genre": request.genre, "lib_codes": request.lib_codes, "max_candidates": request.max_candidates,
        }).encode("utf-8")
        req = urllib.request.Request(self.settings.endpoint, data=payload, method="POST", headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.settings.key}",  # ⚠️ 키를 로그 · 오류 문장에 넣지 않기
        })
        started = time.perf_counter()
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as res:
            body = json.load(res)
        ...  # 2-2처럼 TasteResponse 로 바꿔 돌려줌
```
- Endpoint 실패 · 시간 초과를 어떻게 처리할지(빈 결과 / `mock`으로 대신 / 오류)는 **12월 회의에서 정합니다**. 정하기 전 규칙: 서버 오류 내용을 응답 · 화면에 보여 주지 않습니다 (화면은 "일시적인 오류가 생겼어요").

---

## 3. 백엔드가 거르는 규칙 (모델이 몰라도 지켜짐)

순서대로 적용합니다 (`app/ml_mock_recommender.py`, `app/taste_model.py`의 `check_taste_output`).

1. **출력 검사** — 그 줄을 버림 (버린 줄 **수**만 로그에)
   - `isbn13`이 13자리 숫자 **문자열**이 아님
   - `taste_score`가 숫자가 아님 · 0~1 밖 · NaN · 무한대 · 참/거짓
   - 앞에서 이미 나온 `isbn13` (처음 것만 씀)
2. **최대 50권** — 검사를 통과한 줄 중 앞 50개만
3. **키워드 정리** — 문자열 · 1~20자 · 앞에서 5개. 목록이 아니면 빈 목록
4. **소장 · 인기 제외 · 장르 · 도서관** (`recommender.filter_candidates`)
   - 우리 도서관이 **소장 중인 책만** (`lib_codes`가 오면 그 도서관만)
   - **인기 대출 목록(`popularity_snapshots`)에 있는 책은 제외** — "숨은 책" 추천이 서비스 목적
   - `genre`가 오면 kdc 앞자리로
   - 우리 DB(`books`)에 없는 책도 여기서 빠짐
5. **수요 점수가 없는 책은 제외** — `demand_scores` 표에 그 책의 줄이 없으면 추천하지 않음 (0점으로 넣지 않음)
6. **최종 점수**로 정렬 → 상위 `top_k`권 (기본 5, 적으면 채우지 않음)
7. (router) 설문에서 언어권 · 형식을 골랐으면 kdc 임시 규칙(`literature_rules.py`)으로 한 번 더

→ **모델이 줄 후보 수 팁**: 4~7에서 꽤 빠질 수 있으니 50권을 꽉 채워 주는 것이 좋습니다.

---

## 4. 수요 예측 CSV

### 4-1. 파일 모양 (UTF-8, 엑셀 "CSV UTF-8" 괜찮음)

```csv
isbn13,predicted_demand,demand_score,model_version,generated_at,prediction_start,prediction_end
9791190000001,12.5,0.83,demand-2026-12,2026-11-30T09:00:00+09:00,2026-12-01,2026-12-31
9791190000002,3,0.21,demand-2026-12,2026-11-30T09:00:00+09:00,2026-12-01,2026-12-31
9791190000003,0,0,demand-2026-12,2026-11-30T09:00:00+09:00,2026-12-01,2026-12-31
```

| 칸 | 규칙 |
|---|---|
| `isbn13` | 13자리 숫자 **글자** (엑셀에서는 칸 서식을 "텍스트"로) |
| `predicted_demand` | 숫자, 0 이상 (예측 대출 수) |
| `demand_score` | 숫자, 0~1 (최종 점수에 쓰는 값) |
| `model_version` | 1~50자 |
| `generated_at` | ISO 시각. 시간대가 없으면 UTC로 봄 |
| `prediction_start` · `prediction_end` | `YYYY-MM-DD`, 시작 ≤ 끝 |

- 머리줄은 **정확히 이 7칸** (순서는 상관없음). 한 파일에 같은 책은 한 줄만
- 우리 DB에 없는 책은 건너뜀 (개수만 알려 줌)

### 4-2. 불러오기

```powershell
cd C:\dev\readable\backend
docker compose exec api python -m scripts.create_tables                       # 표 demand_scores 가 없을 때 한 번
docker compose exec api python -m scripts.load_demand_csv demand.csv --dry-run # 검사만 (쓰지 않음)
docker compose exec api python -m scripts.load_demand_csv demand.csv           # 불러오기
```
- 파일은 컨테이너 안에서 보이는 곳(예: `backend/` 폴더 안)에 둡니다
- **한 줄이라도 오류면 아무것도 쓰지 않습니다.** 줄 번호와 이유만 보여 주고 값은 보여 주지 않습니다
- 통과하면 **표 전체를 새 파일로 교체**합니다 (한 번에. 실패하면 예전 표 그대로)
- **쓸 줄(우리 DB에 있는 책)이 0개면 아무것도 쓰지 않고 멈춥니다**
- ⚠️ 불러오면 시연용 가짜 수요(`sample-fake-0.1`)도 함께 사라집니다

### 4-3. 오류 메시지 목록

출력 모양: `오류 2개 — 아무것도 쓰지 않았어요.` 다음 줄부터 `  3번째 줄: <이유>` (머리줄 = 1번째 줄, 한 줄에 이유가 여러 개면 ` / `로 이어짐)

| 메시지 | 뜻 · 고치는 법 |
|---|---|
| `파일을 찾을 수 없어요.` | 경로 확인 (컨테이너 안 경로) |
| `UTF-8로 저장된 파일이 아니에요. 엑셀에서는 'CSV UTF-8(쉼표로 분리)'로 저장해 주세요.` | 인코딩 |
| `파일이 비어 있어요` | 빈 파일 |
| `머리줄은 정확히 7칸(…)이어야 해요. 빠진 칸: … / 모르는 칸: … / 두 번 나온 칸: …` | 칸 이름 확인 |
| `머리줄 아래에 데이터 줄이 없어요` | 데이터 없음 |
| `칸 수가 머리줄(7칸)과 달라요` | 쉼표 개수 · 따옴표 확인 |
| `isbn13이 숫자로 바뀌었어요. 엑셀로 저장하면서 바뀐 것 같아요 (isbn13 칸을 '텍스트'로 저장해 주세요)` | `9.79E+12` · `9791190000001.0` 같은 값 |
| `isbn13은 13자리 숫자여야 해요` | 자리 수 · 공백 · 글자 |
| `predicted_demand는 숫자여야 해요` / `predicted_demand는 0 이상이어야 해요` | |
| `demand_score는 숫자여야 해요` / `demand_score는 0~1 사이여야 해요` | NaN · inf 도 숫자가 아닌 것으로 봄 |
| `model_version이 비어 있어요` / `model_version은 50자 이하여야 해요` | |
| `generated_at은 ISO 시각(예: 2026-11-25T09:00:00+09:00)이어야 해요` | |
| `prediction_start는 YYYY-MM-DD 날짜여야 해요` / `prediction_end는 YYYY-MM-DD 날짜여야 해요` | `2026/12/01`, `20261201`, 없는 날짜 거절 |
| `prediction_start가 prediction_end보다 늦어요` | |
| `isbn13이 N번째 줄과 같아요 (한 파일에 같은 책은 한 번만)` | 중복 줄 |
| `우리 DB에 있는 책이 한 권도 없어서 아무것도 쓰지 않았어요 (건너뛴 줄 N개). 다른 파일이 아닌지 확인해 주세요.` | 다른 파일이거나 우리 책 DB가 아직 없음 |

통과하면: `검사 통과: N줄` · `우리 DB에 없는 책이라 건너뛴 줄: N개` · `demand_scores 표를 새 파일로 교체했어요: N줄` (`--dry-run`이면 `[dry-run] 쓸 줄 N개 — 실제로는 쓰지 않았어요.`)

---

## 5. 최종 점수 · 설정 · 시간 제한

- **최종 점수** = `TASTE_WEIGHT × taste_score + DEMAND_WEIGHT × demand_score` (소수 둘째 자리). 정렬은 (최종 ↓, 취향 ↓, isbn ↑)
- 응답의 `score` 칸에 최종 점수, `reason` 칸에 `[샘플] 취향 키워드 'A · B · C'이 책 소개와 겹쳐요 (인기 목록 밖의 소장 도서)` (키워드가 없으면 기본 문장). 진짜 모델이 붙으면 `[샘플]` 문구는 회의에서 다시 정합니다
- 설정 (`backend/.env`, 바꾸면 `docker compose up -d --force-recreate api`)

| 이름 | 기본 | 규칙 (어기면 서버가 켜지지 않음) |
|---|---|---|
| `RECOMMENDER` | `mock` | `mock` · `ml_mock` (+ 새로 추가할 이름) |
| `TASTE_WEIGHT` | `0.8` | 0~1 숫자 |
| `DEMAND_WEIGHT` | `0.2` | 0~1 숫자, 두 값의 합 = 1 (±0.001) |

- **시간 제한**: 화면이 **10초**를 기다립니다 (넘으면 "시간이 너무 오래 걸렸어요"). 목표는 **P95 5초**. 모델 호출 제한은 10초보다 짧게(예: 8초) 잡으세요
- Azure ML Online Endpoint는 켜져 있는 동안 비용이 나가므로 시연 기간만 켭니다

---

## 6. 보안 · 개인정보 (꼭 지키기)

- **Endpoint 주소 · 키는 `backend/.env`에만.** 코드 · `.env.example`(이름만, 값은 비움) · 채팅 · 캡처 · 커밋에 넣지 않음
- 키 · 토큰을 로그 · 오류 문장 · 응답 본문에 넣지 않음 (오류 문장에는 설정 **이름**만)
- **검색 문장 · 추가 질문 답 · 설문 값 · 키워드는 로그에 남기지 않음.** 남겨도 되는 것: 모델 버전 · 후보 수 · 걸린 시간 · 버린 줄 수
- 검색 문장 · 답 · 설문은 DB에도 저장하지 않음
- 모델 서버에 보낸 요청도 모델 쪽 로그에 남지 않게 해 주세요 (Azure 요청 로그 설정 확인)
- 새 파이썬 패키지가 필요하면 먼저 백엔드 담당에게 이유를 말하고 허락받기 (지금은 `urllib`로 충분)

---

## 7. 연결 확인 체크리스트

**코드**
- [ ] 새 클래스가 `candidates(db, request) -> TasteResponse`를 지킴
- [ ] `build_recommender`에 새 이름 추가, 모르는 이름이면 여전히 서버 시작 실패
- [ ] 주소 · 키를 `.env`에서 읽고, 빠지면 서버 시작 때 오류 (값은 오류 문장에 없음)
- [ ] `.env.example`에 이름만 추가 (값 비움), `.env`는 커밋하지 않음

**테스트 (진짜 Endpoint에 접속하지 않게 `urlopen`을 가짜로 바꿔치기)**
- [ ] 정상 응답 → `/api/recommend` 결과 · 점수 · 이유
- [ ] 이상한 응답(isbn 숫자형, 점수 1.5, 중복, 60개) → 그 줄만 빠짐
- [ ] 시간 초과 · 연결 실패 → 정한 처리대로, 오류 내용이 응답에 없음
- [ ] 로그에 검색 문장 · 답 · 설문 · 키가 없음 (`caplog`)
- [ ] `RECOMMENDER`가 없거나 `mock`이면 결과가 전과 같음 (기존 테스트가 확인)

**실제로**
- [ ] 수요 CSV `--dry-run` → 오류 0 → 불러오기
- [ ] `backend/.env`에 `RECOMMENDER=<새 이름>` → `docker compose up -d --force-recreate api` → `docker compose ps`가 (healthy)
- [ ] 화면에서 문장 검색 · 추가 질문 · 취향 설문(한국문학 + 소설, 일본문학) → 결과 · 이유
- [ ] 응답 시간 측정 (P95 5초, 최대 10초 안)
- [ ] `docker compose logs api`에 검색 문장 · 답 · 설문 · 키가 없음
- [ ] 되돌리기: `RECOMMENDER` 줄을 지우거나 `mock` → 다시 켜기 → 예전 결과

**테스트 명령**
```powershell
cd C:\dev\readable\backend
.venv\Scripts\python -m pytest -q                                   # 전체 (지금 721개). 메모리 DB, Docker 꺼져 있어도 됨
.venv\Scripts\python -m pytest -q tests/test_taste_model.py         # 약속 · 출력 검사
.venv\Scripts\python -m pytest -q tests/test_ml_mock_recommender.py # 합치기 · 점수 · 설정
.venv\Scripts\python -m pytest -q tests/test_demand_csv.py          # 수요 CSV
cd ..\frontend
npm run ui-check   # 화면 자동 점검. RECOMMENDER=mock + 문학 샘플 없음 기준 139개(구글 설정 있음) / 142개(없음)
```

---

## 8. 시연용 [샘플] 데이터 (참고)

- `docker compose exec api python -m scripts.seed_literature_sample` — 문학책 15권(9790000000201~215) + 가짜 수요(`sample-fake-0.1`, 기존 샘플 5권 포함 20줄)
- `... --remove` — 넣은 것만 지움 (내 책장에 담긴 책은 남기고 소장만 지움)
- ⚠️ 넣으면 기본 추천기(`mock`) 결과도 바뀌므로 **ui-check 전에는 `--remove`**
- 가짜 취향 모델(`MockTasteModel`)의 규칙: 키워드 사전 25개, 원문 해시 0.30~0.70 + 키워드당 0.15 (`docs/AI연동규약.md` 10-2)

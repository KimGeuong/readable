# AI팀 연동 가이드 — 진짜 취향 모델 · 수요 CSV 붙이기

> **11/29 L6 (`realdata-v3`)**: ① 분위기 · 주제는 **ID**로 보냅니다(`warm_comforting`, `family` …) ② 사용자 문장이 없으면(설문만) **`query: ""`** — 만든 문장을 넣지 않음 ③ 세부 장르를 고르면 **장르마다 따로 부름**(최대 3번) ④ 실데이터 수요는 **(책, 장르)마다** 점수 — 백엔드가 고름 ⑤ 실데이터 책 8,731권(추천 후보는 LOW 중 수요가 있는 3,855권). 요청 · 응답 **JSON 모양은 그대로** (2-1 · 3장 · 4-4)
>
> **11/26 노션 초안 이름으로 변경** (L5, `genre14` 브랜치): 요청 · 응답 칸 이름을 PM 노션 "취향 기반 도서 추천 AI 개발" 7번 "API 입출력 명세(협의용 초안)"에 맞췄습니다. 옛 이름(`answers` · `preferences` · `max_candidates` / `items` · `taste_score` · `keywords` · `inference_ms`)은 이제 **거절**됩니다.
>
> 대상: AI팀(ML팀) 개발자, 또는 이 저장소에서 일하는 AI 코딩 도구. **이 파일 하나만 읽고** 진짜 모델을 붙일 수 있게 정리했습니다.
> 기준: `ml-mock` 브랜치(L4, 2026-11-26) + L5(`genre14`). 지금 추천기는 가짜(`mock` · `ml_mock`)이고, 12월에 진짜 모델로 바꿉니다.
> 더 자세한 배경: `docs/AI연동규약.md` 10장, `docs/추천구조_ML규격_작업지시.md`

---

## 0. 한 줄 요약

**`TasteModel` 약속을 지키는 클래스 하나를 만들고, `build_recommender`에 `RECOMMENDER` 이름 한 줄을 추가하면 됩니다.**
출력 검사 · 소장/인기 거르기 · 수요 점수 합치기 · 최종 점수 · 추천 이유 · API 응답은 이미 백엔드에 있고 그대로 재사용합니다.

```
화면 → POST /api/recommend → router → MlMockRecommender
                                         ├ ⓪ build_taste_request (설문 + 추가 질문 답 → 노션 6칸)
                                         ├ ① TasteModel.candidates()   ← 여기만 진짜 모델로 바꿈 (JSON 그대로 돌려줌)
                                         │    L6: 장르를 골랐으면 장르마다 한 번씩 (genres=[그 장르]) → 같은 ISBN 은 한 번만
                                         ├ ② 응답 검사 (하나라도 틀리면 전체 거절 → 503)
                                         ├ ③ 소장 · 인기 제외 · HIGH 제외 · 장르 · 도서관 거르기
                                         ├ ④ 수요 점수 합치기 (수요 없는 책 제외)
                                         │    실데이터: genre_demand_scores (맡는 장르 점수 / 장르 0개면 평균), [샘플]: demand_scores
                                         ├ ⑤ 최종 = 0.8 × preference_score + 0.2 × 수요
                                         └ ⑥ 장르 골랐으면 genre_fill(5 / 3·2 / 3·1·1), 아니면 점수 순 top_k권 + 추천 이유
```
(L5: 언어권 · 형식 kdc 거르기는 삭제. L6: 세부 장르 순위로 5권 채우기 `app/genre_fill.py` 연결)

---

## 1. 바꿀 곳

| 무엇 | 파일 | 할 일 |
|---|---|---|
| 진짜 취향 모델 클래스 | **새 파일** `backend/app/azure_taste_model.py` (이름은 자유) | `TasteModel` 약속(`candidates(db, request) -> dict`)을 지키는 클래스. 요청은 `request.to_json()`을 그대로 보내고, 받은 JSON(dict)을 **고치지 않고** 그대로 돌려줌 (검사는 백엔드가) |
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

## 2. 약속: 요청 → 응답 (PM 노션 7번 초안 이름)

파이썬 정의는 `backend/app/taste_model.py` (`TasteRequest` · `check_taste_output` · `TasteResponse` · `TasteCandidate`). Endpoint로 보낼 때는 아래 JSON 모양을 그대로 쓰면 됩니다.

### 2-1. 요청 `TasteRequest` (백엔드 → 모델)

> **⚠️ L6(11/29)부터: 세부 장르를 고르면 장르마다 따로 부릅니다** (결정기록 L6 ⑰)
> - 사용자가 장르를 1~3개 고르면, 백엔드는 **고른 장르마다 한 번씩** 모델을 부릅니다. 각 요청의 `genres`는 **그 장르 하나**(`["SF"]`)이고, 순위 순서(1순위 → 2순위 → 3순위)로 부릅니다. `query` · `moods` · `keywords` · `exclude_genres` · `top_k`(50)는 매번 같습니다.
> - 장르를 안 골랐으면(`genres: []`) 지금처럼 **한 번만** 부릅니다.
> - 요청 · 응답 **JSON 모양은 그대로**입니다. 모델은 "받은 `genres` 안의 책에서 최대 50권"만 주면 됩니다.
> - 백엔드는 받은 후보를 합칠 때 **같은 ISBN은 한 번만** 남깁니다(먼저 부른 = 더 높은 순위 장르 쪽 점수). 한 번이라도 응답이 약속과 다르면 전체를 버리고 503입니다.
> - 이유: 실데이터에서 SF(1순위, LOW 48권) + 동화·그림책(LOW 1,023권)을 **한 번에** 보내면 후보 50권이 **전부 동화·그림책**이라 SF가 0권이 됐습니다. 장르마다 따로 부르면 장르마다 50권까지 받아서 3·2 / 3·1·1 배분이 실제로 됩니다.

예 1) 설문만 — 장르 2개 · 분위기 1개 · 주제 1개 → **요청 2번** (장르만 다름)
```json
{"query": "", "genres": ["성장·가족"], "moods": ["warm_comforting"], "keywords": ["family"], "exclude_genres": [], "top_k": 50}
{"query": "", "genres": ["일상·힐링"], "moods": ["warm_comforting"], "keywords": ["family"], "exclude_genres": [], "top_k": 50}
```
예 2) 문장 + 추가 질문 답 (장르 없음) → **요청 1번**
```json
{"query": "재미있는 책 비 오는 날", "genres": [], "moods": ["bright_humorous"], "keywords": ["family", "growth_identity"], "exclude_genres": [], "top_k": 50}
```

| 칸 | 타입 | 범위 · 규칙 (백엔드가 이미 검사한 값, `build_taste_request`가 만듦) |
|---|---|---|
| `query` | 문자열 | 사용자가 쓴 **원문**(1~500자). 추가 질문에 **직접 입력**한 글이 있으면 원문 뒤에 띄어쓰기로 붙임. **L6: 문장 없이 설문만 왔으면 빈 글자 `""`** ("취향 선택: …" 같은 만든 문장을 넣지 않음 — 모델이 사용자 말로 착각하지 않게) |
| `genres` | 문자열 목록 | **L6: 장르를 골랐으면 늘 1개**(장르마다 따로 부름, 순위 순서로), 안 골랐으면 `[]`. 아래 14개 이름 중에서만 |
| `moods` | 문자열 목록 (ID) | 설문 분위기 + 추가 질문 mood 답, 중복 제거 · 순서 유지. 아래 9개 **ID** 중에서만 |
| `keywords` | 문자열 목록 (ID) | 설문 관심 주제 + 추가 질문 theme 답, 중복 제거 · 순서 유지. 아래 16개 **ID** 중에서만 |
| `exclude_genres` | 문자열 목록 | **항상 `[]`** (이번엔 기능 없음, PM 확정). 칸은 보냄 |
| `top_k` | 정수 | 항상 50 (장르마다 50) |

- **세부 장르 14개** (CSV `detailed_genres` 값 그대로, `·`은 가운뎃점 U+00B7, "문학 비평·작법"은 가운데 띄어쓰기 1칸): `로맨스` · `판타지·무협` · `SF` · `추리·스릴러` · `공포·호러` · `역사·전쟁` · `모험` · `성장·가족` · `일상·힐링` · `사회·심리` · `동화·그림책` · `에세이·기록` · `시·희곡` · `문학 비평·작법`
- **분위기 9개 ID** (PM 설문 v3): `warm_comforting` · `bright_humorous` · `calm_lyrical` · `moving` · `romantic` · `tense_immersive` · `dark_heavy` · `mysterious_imaginative` · `thought_provoking`
- **관심 주제 16개 ID**: `love_romance` · `family` · `friendship_relationships` · `growth_identity` · `mind_emotions` · `everyday_life` · `loss_mortality` · `work_school_career` · `social_issues` · `history` · `travel_adventure` · `nature_animals` · (extra) `science_future` · `crime_mystery` · `magic_imagination` · `literature_arts`
- 표시 글자 · 단서 단어(`cue_terms`)는 `backend/app/preferences.py`(원본: PM `survey_options_validated_or_draft.json`, SHA-256 `03dbb3ee…8650`). 분위기 · 주제로 후보를 **거르지 말고** 점수에만 반영해 주세요 (PM 규격)
- **보내지 않는 것**: 옛 `genre`(KDC) 칸 · 도서관(`lib_codes`) · 수요 점수 — 백엔드가 응답을 받은 뒤 우리 규칙으로 거르고 합칩니다 (3장). 모델은 대출 이력 · 수요를 쓰지 않습니다

### 2-2. 응답 (모델 → 백엔드, 이 모양만 받음)

```json
{
  "status": "success",
  "model_version": "taste-v1.0",
  "dataset_version": "books-v1.0",
  "candidate_count": 2,
  "candidates": [
    {"isbn13": "9780000000019", "preference_score": 0.94, "rank": 1, "matched_keywords": ["성장"]},
    {"isbn13": "9780000000026", "preference_score": 0.89, "rank": 2}
  ]
}
```

| 칸 | 타입 | 규칙 (하나라도 어기면 **응답 전체를 버림**) |
|---|---|---|
| `status` | 문자열 | 정확히 `"success"` |
| `model_version` | 문자열 | 빈 글자 아님. 로그에 남김 |
| `dataset_version` | 문자열 | 빈 글자 아님. 로그에 남김 |
| `candidate_count` | 정수 | `candidates`의 실제 개수와 같아야 함 (`true`나 `2.0`도 거절) |
| `candidates` | 목록 | **최대 50개** |
| `candidates[].isbn13` | **문자열** 13자리 숫자 | 숫자형(`9791190000001`) · 지수 표기(`9.79E+12`) · 공백 포함 거절. 같은 isbn 두 번 거절 |
| `candidates[].preference_score` | 숫자 0~1 | 문자열 `"0.87"` · `true` · `NaN` · 무한대 · 범위 밖 거절 |
| `candidates[].rank` | 정수 | 1부터 빠짐없이 1씩 증가 (1, 2, 3 …). **모든 후보에 없으면 받은 순서를 순위로 봄 (임시, AI팀 확인 대기)**. 일부에만 있으면 거절 |
| `candidates[].matched_keywords` | 문자열 목록 (**선택 칸**) | 노션에는 없고 **우리가 제안하는 칸**. 있으면 추천 이유에 씀(최대 3개, 숫자 · 퍼센트가 든 단어는 뺌). 없거나 `null`이면 `[]` → 추천 이유는 기본 문장. 글자 목록이 아니면 거절. 빈 글자 · 20자 넘는 단어는 빼고 앞 5개만 씀 |

- **모르는 칸은 무시**합니다 (AI팀이 칸을 더 넣어도 안 깨짐). 단 위 필수 칸이 빠지면 거절
- 걸린 시간(옛 `inference_ms`)은 받지 않습니다. 백엔드가 직접 잽니다
- 거절되면 `/api/recommend`가 **503** `{"detail": "추천을 잠시 사용할 수 없어요. 잠시 후 다시 시도해 주세요."}` (어느 검사에 걸렸는지는 로그에만 **검사 이름**으로, 받은 값은 남기지 않음)
- 확인 (11/26): L4 때 받은 옛 이름 샘플(`model_version` · `inference_ms` · `items[taste_score · keywords]`)은 `status 가 success 가 아님`으로 거절되고, 같은 내용을 위 이름으로 바꾸면 통과합니다

### 2-3. 클래스 뼈대 (예시, 새 패키지 없이 파이썬 기본 `urllib`)

```python
import json, urllib.request
from app.taste_model import TasteRequest

TIMEOUT_SECONDS = 8  # 화면 제한 10초 안에서 (DB · 응답 만들기 시간을 남김)

class AzureTasteModel:
    def __init__(self, settings):
        self.settings = settings  # 주소 · 키 (backend/.env 에서 읽은 값)

    def candidates(self, db, request: TasteRequest) -> dict:
        payload = json.dumps(request.to_json()).encode("utf-8")  # 2-1 모양 그대로
        req = urllib.request.Request(self.settings.endpoint, data=payload, method="POST", headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.settings.key}",  # ⚠️ 키를 로그 · 오류 문장에 넣지 않기
        })
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as res:
            return json.load(res)  # 고치지 않고 그대로 → 백엔드 check_taste_output 이 검사
```
- Endpoint 실패 · 시간 초과를 어떻게 처리할지(빈 결과 / `mock`으로 대신 / 오류)는 **12월 회의에서 정합니다**. 정하기 전 규칙: 서버 오류 내용을 응답 · 화면에 보여 주지 않습니다 (화면은 "일시적인 오류가 생겼어요"). 응답 모양이 틀린 경우는 위처럼 503입니다.

---

## 3. 백엔드가 거르는 규칙 (모델이 몰라도 지켜짐)

순서대로 적용합니다 (`app/ml_mock_recommender.py`, `app/taste_model.py`의 `check_taste_output`).

1. **응답 검사** — 2-2 표를 하나라도 어기면 **응답 전체를 버리고 503** (L5부터. 예전처럼 줄만 버리지 않음 — 틀린 모델이 조용히 섞이지 않게)
2. **순위** — `rank` 순서대로 (없으면 받은 순서)
3. **키워드 정리** — `matched_keywords`의 빈 글자 · 20자 넘는 단어는 빼고 앞에서 5개
4. **소장 · 인기 제외 · 장르 · 도서관** (`recommender.filter_candidates`, 모델에는 보내지 않은 조건)
   - 우리 도서관이 **소장 중인 책만** (`lib_codes`가 오면 그 도서관만)
   - **인기 대출 목록(`popularity_snapshots`)에 있는 책은 제외** — "숨은 책" 추천이 서비스 목적
   - **L6: 실데이터 `source_group = HIGH`(인기) 책은 제외** — 모델이 줘도 빠짐
   - `genre`가 오면 kdc 앞자리로
   - 우리 DB(`books`)에 없는 책도 여기서 빠짐
5. **수요 점수가 없는 책은 제외** (0점으로 넣지 않음)
   - 실데이터 LOW 책: `genre_demand_scores` — 장르를 골랐으면 **그 책이 맡는 장르**(고른 장르 중 그 책이 가진 가장 높은 순위)의 점수, 그 장르 점수가 없으면 제외. 장르를 안 골랐으면 그 책이 가진 장르 점수들의 **평균**
   - [샘플] 책: `demand_scores` 표에 그 책의 줄이 없으면 제외 (L4 그대로)
6. **최종 점수**로 정렬 → 상위 `top_k`권 (기본 5, 적으면 채우지 않음). L6: 같은 점수면 isbn 순
7. **(L6 5단계부터 연결됨)** 세부 장르를 골랐으면 장르 순위로 5권 채우기 `app/genre_fill.py` — 고른 장르가 하나도 없는 책은 빼고, 모두 가진 책을 가장 먼저 뽑고, 나머지는 설정 `GENRE_FILL`(`split` 3개 3·1·1 · 2개 3·2 · 1개 5 / `sequential` 1순위부터). 다 뽑은 5권은 **최종 점수 높은 순, 같으면 isbn 순**으로 돌려줍니다 (L5 보완, PM 확정 11/26). 장르를 안 골랐으면 배분 없이 점수 순 5권. 장르마다 따로 부른 후보를 합친 뒤에 적용합니다 (2-1 상자)

→ **모델이 줄 후보 수 팁**: 4~7에서 꽤 빠질 수 있으니 50권을 꽉 채워 주는 것이 좋습니다. 장르를 고른 요청에서는 **받은 `genres`(한 장르)의 책만** 주세요 — 다른 장르 책은 그 장르 몫으로 쓰이지 않습니다.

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

### 4-4. L6 실데이터: 장르별 수요 CSV (`genre_demand_scores`)

위 4-1~4-3은 L4 · [샘플]용 단일 점수 파일입니다. **실데이터 수요는 PM v3 모양**(책 · 장르마다 한 줄)이고 표 · 로더가 따로 있습니다 (`docs/DB구조.md` 10장, 결정기록 L6 ⑥⑧⑫).

```csv
isbn13,genre,demand_percentile_within_genre,genre_candidate_count,demand_model_version,ranking_population_id,dataset_version,normalization_version,as_of_date,prediction_period,score_status
9791155400968,SF,1,47,all_observed__M2_prior_genre_knn,retro-2026-01-10-other-prior0to3-c54c9f3e7444,nlp-master-sha256-5eba60ce8f49,method-A-midrank-v1,2025-12-31,2026-01_to_2026-10,VERIFIED_RETROSPECTIVE
```
- `demand_percentile_within_genre`: 같은 장르 안 상대 수요 위치 **0~1 (확률 아님)** — 최종 점수의 "수요"로 씀
- 한 파일 = 한 판: 버전 칸 6개(`demand_model_version` · `ranking_population_id` · `dataset_version` · `normalization_version` · `as_of_date` · `prediction_period`)는 모든 줄이 같은 값. `dataset_version`은 책 표와 같아야 함
- 책 표에 없는 책 · LOW가 아닌 책 · **그 책의 장르가 아닌** `genre` 는 **오류**(L4 로더처럼 건너뛰지 않음)
- 명령 (책을 먼저 불러온 뒤):
  ```powershell
  cd C:\dev\readable\backend
  .venv\Scripts\python -m scripts.load_genre_demand_csv "<파일>" --dry-run   # 검사만
  .venv\Scripts\python -m scripts.load_genre_demand_csv "<파일>"             # 표 전체 교체
  ```
- 지금 파일: `demand_scores_LOW_by_genre_STAGING_REVIEW_ONLY.csv` 3,886줄 · 3,855권. **STAGING(검증 전)이라 운영 VM에는 넣지 않음** (PM)

---

## 5. 최종 점수 · 설정 · 시간 제한

- **최종 점수** = `TASTE_WEIGHT × preference_score + DEMAND_WEIGHT × 수요` (소수 둘째 자리). 정렬은 (최종 ↓, isbn ↑) — L6에서 "취향 ↓" 단계를 뺌 (genre_fill 과 같은 규칙, 결정기록 L6 ⑨)
- 응답의 `score` 칸에 최종 점수 (L5 보완 11/27: **화면에는 점수 숫자를 보이지 않음**. 칸은 그대로 남아 있고 순서 · 검증용), `reason` 칸에 `[샘플] 취향 키워드 'A · B · C'이 책 소개와 겹쳐요 (인기 목록 밖의 소장 도서)` (`matched_keywords`가 없으면 기본 문장). L6: 실데이터 책은 앞머리가 `[샘플]` 대신 **`[시험용]`** (결정기록 L6 ㉑). 진짜 모델이 붙으면 이 문구는 회의에서 다시 정합니다
- 설정 (`backend/.env`, 바꾸면 `docker compose up -d --force-recreate api`)

| 이름 | 기본 | 규칙 (어기면 서버가 켜지지 않음) |
|---|---|---|
| `RECOMMENDER` | `mock` | `mock` · `ml_mock` (+ 새로 추가할 이름) |
| `TASTE_WEIGHT` | `0.8` | 0~1 숫자 |
| `DEMAND_WEIGHT` | `0.2` | 0~1 숫자, 두 값의 합 = 1 (±0.001) |
| `GENRE_FILL` | `split` | `split` · `sequential` (L5, 기본 `split`은 PM 확정 11/26. L6부터 `ml_mock` 추천에 씀) |

- **시간 제한**: 화면이 **10초**를 기다립니다 (넘으면 "시간이 너무 오래 걸렸어요"). 목표는 **P95 5초**. L6: 장르를 고르면 모델을 **최대 3번** 부르므로, 세 번을 합친 시간이 이 안에 들어와야 합니다 (한 번에 3초 안쪽을 목표로)
- Azure ML Online Endpoint는 켜져 있는 동안 비용이 나가므로 시연 기간만 켭니다

---

## 6. 보안 · 개인정보 (꼭 지키기)

- **Endpoint 주소 · 키는 `backend/.env`에만.** 코드 · `.env.example`(이름만, 값은 비움) · 채팅 · 캡처 · 커밋에 넣지 않음
- 키 · 토큰을 로그 · 오류 문장 · 응답 본문에 넣지 않음 (오류 문장에는 설정 **이름**만)
- **검색 문장 · 추가 질문 답 · 설문 값 · 키워드는 로그에 남기지 않음.** 남겨도 되는 것: 모델 버전 · 데이터 버전 · 후보 수 · 걸린 시간 · 거절한 검사 이름
- 검색 문장 · 답 · 설문은 DB에도 저장하지 않음
- 모델 서버에 보낸 요청도 모델 쪽 로그에 남지 않게 해 주세요 (Azure 요청 로그 설정 확인)
- 새 파이썬 패키지가 필요하면 먼저 백엔드 담당에게 이유를 말하고 허락받기 (지금은 `urllib`로 충분)

---

## 7. 연결 확인 체크리스트

**코드**
- [ ] 새 클래스가 `candidates(db, request) -> dict`를 지킴 (요청은 `request.to_json()`, 응답 JSON은 그대로)
- [ ] `build_recommender`에 새 이름 추가, 모르는 이름이면 여전히 서버 시작 실패
- [ ] 주소 · 키를 `.env`에서 읽고, 빠지면 서버 시작 때 오류 (값은 오류 문장에 없음)
- [ ] `.env.example`에 이름만 추가 (값 비움), `.env`는 커밋하지 않음

**테스트 (진짜 Endpoint에 접속하지 않게 `urlopen`을 가짜로 바꿔치기)**
- [ ] 정상 응답 → `/api/recommend` 결과 · 점수 · 이유
- [ ] 이상한 응답(isbn 숫자형, 점수 1.5, 중복, 60개, `candidate_count` 불일치, `status` ≠ success) → 응답 전체 거절 · 503, 내용은 응답에 없음
- [ ] 시간 초과 · 연결 실패 → 정한 처리대로, 오류 내용이 응답에 없음
- [ ] 로그에 검색 문장 · 답 · 설문 · 키가 없음 (`caplog`)
- [ ] `RECOMMENDER`가 없거나 `mock`이면 결과가 전과 같음 (기존 테스트가 확인)

**실제로**
- [ ] 수요 CSV `--dry-run` → 오류 0 → 불러오기
- [ ] `backend/.env`에 `RECOMMENDER=<새 이름>` → `docker compose up -d --force-recreate api` → `docker compose ps`가 (healthy)
- [ ] 화면에서 문장 검색 · 추가 질문 · 취향 설문(장르 0~3개 + 분위기 · 주제, 설문만 / 문장만 / 둘 다) → 결과 · 이유
- [ ] 장르 2개 · 3개를 골랐을 때 결과가 3·2 · 3·1·1로 나오는지 (두 장르를 모두 가진 책이 있으면 4·1처럼 1순위가 더 많을 수 있음, L5 보완 규칙)
- [ ] 응답 시간 측정 (P95 5초, 최대 10초 안)
- [ ] `docker compose logs api`에 검색 문장 · 답 · 설문 · 키가 없음
- [ ] 되돌리기: `RECOMMENDER` 줄을 지우거나 `mock` → 다시 켜기 → 예전 결과

**테스트 명령**
```powershell
cd C:\dev\readable\backend
.venv\Scripts\python -m pytest -q                                   # 전체 (L6 기준 1118개). 메모리 DB, Docker 꺼져 있어도 됨
.venv\Scripts\python -m pytest -q tests/test_taste_model.py         # 약속 · 요청 만들기 · 응답 검사
.venv\Scripts\python -m pytest -q tests/test_ml_mock_recommender.py # 합치기 · 점수 · 설정
.venv\Scripts\python -m pytest -q tests/test_realdata_recommend.py  # L6: 실데이터 수요 고르기 · 장르 채우기 · 장르마다 부르기
.venv\Scripts\python -m pytest -q tests/test_survey_v3.py           # L6: 설문 v3 ID · 요청 규칙 · 요청 JSON 모양
.venv\Scripts\python -m pytest -q tests/test_demand_csv.py tests/test_genre_demand_csv.py  # 수요 CSV (L4 · L6)
cd ..\frontend
npm run ui-check   # 화면 자동 점검. RECOMMENDER=mock 기준 156개(구글 설정 있음, L6). 실데이터를 넣어 둬도 같음
```

---

## 8. 시연용 [샘플] 데이터 (참고)

- `docker compose exec api python -m scripts.seed_literature_sample` — 문학책 15권(9790000000201~215) + 가짜 수요(`sample-fake-0.1`, 기존 샘플 5권 포함 20줄)
- `... --remove` — 넣은 것만 지움 (내 책장에 담긴 책은 남기고 소장만 지움)
- ⚠️ 넣으면 기본 추천기(`mock`) 결과도 바뀌므로 **ui-check 전에는 `--remove`**
- 가짜 취향 모델(`MockTasteModel`)의 규칙: 키워드 사전 25개 + **L6: 고른 분위기 · 주제의 단서 단어(cue_terms)**, 책 제목 · 소개 · **키워드**에서 찾음, 원문 해시 0.30~0.70 + 단어당 0.15(최대 5개). 장르를 받으면 그 장르 책만 (`docs/AI연동규약.md` 10-2)
- L6 실데이터로 장르 조합 10개를 돌린 결과(장르마다 받은 후보 권수 · 결과 권수)는 `docs/작업일지.md` L6 7단계 표

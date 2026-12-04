# AI팀 연동 가이드 — 진짜 취향 모델 · 수요 CSV 붙이기

> **12/02 L9.6 (`ai-once-v2`) — AI팀에 검토 부탁: 스토리(`moods`) · 소재(`topics`) 개수에 비례해 느려집니다.** VM 에서 api 컨테이너 → recommend-ai 를 직접 재 보니, `top_k` 나 `genres` 와는 거의 상관없이 moods · topics 가 하나 늘 때마다 약 0.7~0.8초씩 늘었습니다(아래 표). 항목마다 따로 임베딩하는 것으로 보여서, **한 번에 묶어 임베딩(batch)** 하는 방법을 검토해 주실 수 있을까요? 백엔드는 그동안 보충 호출을 "남은 시간 ≥ 직전 호출 시간 × 1.2" 일 때만 하도록 바꿔서 8초 제한을 넘지 않게 했습니다(요청 · 응답 모양은 그대로).
>
> | 요청 (12/02 18:30 VM) | 시간 |
> |---|---|
> | 장르만 (GB01, top 50) | 0.68초 |
> | genres [] · moods 1 · topics 1 · top 100 | 1.39초 |
> | genres [] · moods 2 · topics 3 · top 100 | 4.25초 |
> | GB01 · moods 2 · topics 3 · top 50 | 4.45초 |
>
> **12/02 L9.5 (`ai-once-v1`) — 가장 최근 변경: 장르를 여러 개 골라도 AI 를 보통 1번만 부릅니다.** 요청 · 응답 JSON 모양은 그대로이고, 바뀐 것은 ① 장르를 골랐고 문장 · 스토리 · 소재 중 하나라도 있으면 `genres: []` · **`top_k: 100`** 으로 1번 ② 그 결과로 몫이 모자란 장르만 `genres: ["GB0x"]` · `top_k: 50` 으로 보충(최대 2번, 차례로) ③ 장르만 있고 나머지가 모두 비면 예전처럼 장르마다. 이유: 12/02 VM 실측에서 장르 3개를 동시에 부르면 6.6초 · 503 (CPU 2개라 동시 호출 효과 없음). **AI 쪽은 `top_k` 1~100 을 받으면 됨 (이미 합의 범위)** — 0-1
>
> **12/01 L9.2 (`ai-v1`): 진짜 취향 AI 를 붙였습니다.** 지금 기준 규격은 **바로 아래 "0-1. 실제 규격"** 입니다.
> 백엔드 쪽 코드는 모두 만들었으므로(`RECOMMENDER=ai`), AI팀은 아래 규격대로 서버만 띄우면 됩니다.
> 2-2 · 2-3 의 옛 노션 응답 모양(`status` · `candidates[preference_score]`)은 이제 **가짜 모델(`ml_mock`)에만** 쓰입니다. 요청 칸 이름은 L9.2 부터 `keywords` → **`topics`**, `exclude_genres` → **`exclude_isbns`** (가짜 모델도 같은 이름)
>
> **11/30 L8 (`survey-v4`)**: ① 취향 값은 **PM 버튼 30개의 `button_id`** — `genres` = 장르 `GB01`~`GB07`, `moods` = **스토리** `SB01`~`SB11`, `keywords` = **소재** `MB01`~`MB12` (칸 이름 · JSON 모양은 그대로, 옛 14장르 이름 · 분위기 · 주제 ID 는 이제 오지 않음) ② 장르를 고르면 **버튼마다 따로** 부르고 `genres` 에는 **버튼 ID 하나** ③ 표준 태그 200개(`backend/app/standard_tags.py`)를 어떻게 쓸지는 AI 쪽 몫 (Mock 은 버튼의 태그 단어로 책을 찾음) ④ 수요는 **책 하나에 점수 하나 = PM 월간 대출량 예측**(0~1 확률 아님, 0 이상 실수), 점수 없는 책은 추천에서 빠짐 (2-1 · 4-4)
>
> **11/29 L6 (`realdata-v3`)**: ① 분위기 · 주제는 **ID**로 보냅니다(`warm_comforting`, `family` …) ② 사용자 문장이 없으면(설문만) **`query: ""`** — 만든 문장을 넣지 않음 ③ 세부 장르를 고르면 **장르마다 따로 부름**(최대 3번) ④ 실데이터 수요는 **(책, 장르)마다** 점수 — 백엔드가 고름 ⑤ 실데이터 책 8,731권(추천 후보는 LOW 중 수요가 있는 3,855권). 요청 · 응답 **JSON 모양은 그대로** (2-1 · 3장 · 4-4)
>
> **11/26 노션 초안 이름으로 변경** (L5, `genre14` 브랜치): 요청 · 응답 칸 이름을 PM 노션 "취향 기반 도서 추천 AI 개발" 7번 "API 입출력 명세(협의용 초안)"에 맞췄습니다. 옛 이름(`answers` · `preferences` · `max_candidates` / `items` · `taste_score` · `keywords` · `inference_ms`)은 이제 **거절**됩니다.
>
> 대상: AI팀(ML팀) 개발자, 또는 이 저장소에서 일하는 AI 코딩 도구. **이 파일 하나만 읽고** 진짜 모델을 붙일 수 있게 정리했습니다.
> 기준: `ml-mock` 브랜치(L4, 2026-11-26) + L5(`genre14`). 지금 추천기는 가짜(`mock` · `ml_mock`)이고, 12월에 진짜 모델로 바꿉니다.
> 더 자세한 배경: `docs/AI연동규약.md` 10장, `docs/추천구조_ML규격_작업지시.md`

---

## 0-1. 실제 규격 (L9.2, 12/01 AI팀 합의 — 지금 기준)

합의: 12/01 15:58 (상진님, API 코드는 지수님). 백엔드 코드: `backend/app/ai_taste.py`(호출 · 검사) · `backend/app/ai_recommender.py`(추천기 `ai`)

**요청** `POST {IREAD_TASTE_API_URL}/recommend`, 헤더 `X-API-Key: {IREAD_API_KEY}`, `Content-Type: application/json`
```json
{"query": "", "genres": ["GB03"], "moods": ["SB07"], "topics": ["MB02"], "exclude_isbns": [], "top_k": 50}
```
| 칸 | 규칙 (백엔드가 지킴) |
|---|---|
| `query` | 사용자 원문 (+ 추가 질문 직접 입력), 없으면 `""` |
| `genres` | `[]` 또는 장르 버튼 **1개** (`GB01`~`GB07`). ~~장르를 여러 개 고르면 장르마다 따로, 동시에 부름 (최대 3번)~~ → **L9.5(12/02)**: 장르를 골랐고 문장 · 스토리 · 소재 중 하나라도 있으면 먼저 `[]` 로 1번, 몫이 모자란 장르만 `["GB0x"]` 로 보충(순위 순 · 한 번에 하나 · 최대 2번). **장르만 있고 나머지가 모두 비면** 예전처럼 장르마다 동시에 (장르를 빼면 보낼 내용이 비므로) |
| `moods` | 스토리 버튼 `SB01`~`SB11` **0~3개** (설문 → 추가 질문 답 순서로 합치고 중복 뺀 뒤 **앞 3개만**) |
| `topics` | 소재 버튼 `MB01`~`MB12` **0~3개** (같은 방식, 앞 3개만) |
| `exclude_isbns` | 늘 `[]` (재검색용, 아직 기능 없음) |
| `top_k` | `50`. **L9.5**: 장르를 골랐을 때의 첫 호출(`genres: []`)만 **`100`** |

L9.5 예: 장르 3개 + 스토리 1개 → 보통 1번
```json
{"query": "", "genres": [], "moods": ["SB07"], "topics": [], "exclude_isbns": [], "top_k": 100}
```
그 결과에 2순위 장르 책이 몫보다 적으면 (보충, 첫 호출 다음에 차례로)
```json
{"query": "", "genres": ["GB06"], "moods": ["SB07"], "topics": [], "exclude_isbns": [], "top_k": 50}
```

**응답** (HTTP 200)
```json
{"results": [{"isbn13": "9791190000001", "taste_score": 0.93}, {"isbn13": "9791190000002", "taste_score": 0.88}]}
```
- 백엔드 검사 — **하나라도 어기면 응답 전체를 버리고 503**: 객체 · `results` 목록 · **최대 = 요청한 `top_k`**(50 또는 100, L9.5) · 후보마다 객체 · `isbn13` 은 **13자리 숫자 글자** · `taste_score` 는 **0~1 숫자**(글자 · `true` · NaN · 무한대 거절) · **ISBN 중복 금지** · 응답 64KB 이하 · JSON
- 모르는 칸은 무시. 순서는 검사하지 않음(백엔드가 점수로 다시 정렬). 결과가 없으면 `{"results": []}` (200)
- 오류: 401 키 틀림 · 422 요청 값 오류 · 503 모델 준비 안 됨 → 백엔드는 모두 **503**(화면 문장 고정), **가짜로 바꿔 보여 주지 않음**. 그 밖의 상태 · 3xx(따라가지 않음) · 시간 초과 · 연결 실패도 503

**백엔드가 받은 뒤 하는 일** (3장 규칙 그대로 + L9.2)
1. 응답(요청)마다 `taste_score` 를 **그 응답 안에서** 0~1로 맞춤 (AI 문서: 다른 요청의 점수는 직접 비교하지 말 것, 결정기록 L9.2 ⑨). L9.5 보충 응답도 같음
2. 합침(같은 ISBN 은 먼저 부른 쪽 — L9.5 에서는 첫 호출 쪽) → 소장 · 인기 · HIGH 거르기 → 수요 점수 없는 책 빼기
3. 수요(월간 대출량 예측)를 합친 후보 안에서 0~1로 맞춤 → 최종 = 0.8 × 취향 + 0.2 × 수요 (소수 넷째 자리, 결정기록 L9.2 ①)
4. 장르 채우기(5 / 3·2 / 3·1·1). **AI 가 다른 장르 책을 보내도 고른 장르가 없는 책은 넣지 않음** → 고른 장르 책이 모자라면 5권 미만 (GB01 은 추천 가능 책이 16권뿐, 결정기록 L9.2 ⑧)
5. 추천 이유: ~~모든 책에 R09 임시 문장 "입력하신 내용과 책 소개가 관련 있는 작품으로 찾았어요." (L9.3 전까지)~~ → **L9.3(12/02): 백엔드가 PM 문장 틀로 만듦 (AI 는 이유를 주지 않아도 됨). R09 문장은 검색 문장이 있고 장르 · 스토리 · 소재 근거가 없을 때만** (API명세 2장 "추천 이유 규칙", 결정기록 L9.3 ④). **L9.4(12/02): 검색 문장 없이 버튼만 골랐고 근거가 없으면 R12 "선택하신 취향을 고려하여 추천한 작품이에요." (진짜 AI 일 때만). AI 쪽에서 바꿀 것은 없음** (결정기록 L9.4 ④)

**시간**: 한 번 7초 · 한 추천 요청의 AI 호출 전체 8초 (화면은 10초). 하나라도 실패하면 나머지를 기다리지 않고 503. L9.5: 보충은 남은 시간이 1.5초 이상일 때만 (아니면 보충 없이 결과). L9.6: 그리고 남은 시간이 **직전 AI 호출에 걸린 시간 × 1.2 이상**일 때만
**설정** (`backend/.env`, 값은 채팅 · 캡처 금지): `RECOMMENDER=ai` · `IREAD_TASTE_API_URL`(기본 주소, `/recommend` 는 백엔드가 붙임, http/https 만) · `IREAD_API_KEY`. 둘 중 하나라도 비면 서버가 켜지지 않음. VM 에서 같이 띄우는 순서는 `backend/README.md` "VM 배포 때 할 일"
**로그**: 호출 수 · 권수 · 걸린 시간 · 오류 종류만 (검색 문장 · 키 · 응답 내용 없음). L9.5: 보충은 "보충 호출 (n순위 장르)"
**(선택) 확인 부탁**: `query` · `genres` · `moods` · `topics` 가 **모두 빈** 요청이 오면 어떻게 답하는지 (백엔드는 이 요청을 보내지 않도록 막아 두었지만, 규격에 적어 두면 좋음)

---

## 0. 한 줄 요약 (L4 ~ L8 때 쓴 안내 — L9.2 에서 아래 1장의 일을 백엔드가 모두 함)

**`TasteModel` 약속을 지키는 클래스 하나를 만들고, `build_recommender`에 `RECOMMENDER` 이름 한 줄을 추가하면 됩니다.**
출력 검사 · 소장/인기 거르기 · 수요 점수 합치기 · 최종 점수 · 추천 이유 · API 응답은 이미 백엔드에 있고 그대로 재사용합니다.

```
화면 → POST /api/recommend → router → MlMockRecommender
                                         ├ ⓪ build_taste_request (설문 + 추가 질문 답 → 노션 6칸)
                                         ├ ① TasteModel.candidates()   ← 여기만 진짜 모델로 바꿈 (JSON 그대로 돌려줌)
                                         │    L6: 장르를 골랐으면 장르마다 한 번씩 (genres=[그 장르]) → 같은 ISBN 은 한 번만
                                         │    L8: 장르 = 버튼 ID 하나 (genres=["GB03"])
                                         ├ ② 응답 검사 (하나라도 틀리면 전체 거절 → 503)
                                         ├ ③ 소장 · 인기 제외 · HIGH 제외 · 장르 · 도서관 거르기
                                         ├ ④ 수요 점수 합치기 (수요 없는 책 제외)
                                         │    실데이터(L8): genre_demand_scores 의 책 점수 하나 (월간 대출량 예측), [샘플]: demand_scores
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

> **L9.5(12/02) 바뀜 — 진짜 AI(`ai`)만**: 장르 + 문장 · 스토리 · 소재 중 하나라도 있으면 1번(`genres: []` · `top_k: 100`) + 모자란 장르만 보충. 아래 "장르마다 따로"는 가짜 모델(`ml_mock`)과, `ai` 에서 장르만 고른 경우에 그대로 (0-1 · 결정기록 L9.5)
>
> **⚠️ L6(11/29)부터: 세부 장르를 고르면 장르마다 따로 부릅니다** (결정기록 L6 ⑰)
> - 사용자가 장르를 1~3개 고르면, 백엔드는 **고른 장르마다 한 번씩** 모델을 부릅니다. 각 요청의 `genres`는 **그 장르 하나**(`["SF"]`)이고, 순위 순서(1순위 → 2순위 → 3순위)로 부릅니다. `query` · `moods` · `keywords` · `exclude_genres` · `top_k`(50)는 매번 같습니다.
> - 장르를 안 골랐으면(`genres: []`) 지금처럼 **한 번만** 부릅니다.
> - 요청 · 응답 **JSON 모양은 그대로**입니다. 모델은 "받은 `genres` 안의 책에서 최대 50권"만 주면 됩니다.
> - 백엔드는 받은 후보를 합칠 때 **같은 ISBN은 한 번만** 남깁니다(먼저 부른 = 더 높은 순위 장르 쪽 점수). 한 번이라도 응답이 약속과 다르면 전체를 버리고 503입니다.
> - 이유: 실데이터에서 SF(1순위, LOW 48권) + 동화·그림책(LOW 1,023권)을 **한 번에** 보내면 후보 50권이 **전부 동화·그림책**이라 SF가 0권이 됐습니다. 장르마다 따로 부르면 장르마다 50권까지 받아서 3·2 / 3·1·1 배분이 실제로 됩니다.

예 1) 설문만 — 장르 2개 · 스토리 1개 · 소재 1개 → **요청 2번** (장르만 다름, L8 버튼 ID)
```json
{"query": "", "genres": ["GB05"], "moods": ["SB07"], "topics": ["MB02"], "exclude_isbns": [], "top_k": 50}
{"query": "", "genres": ["GB06"], "moods": ["SB07"], "topics": ["MB02"], "exclude_isbns": [], "top_k": 50}
```
예 2) 문장 + 추가 질문 답 (장르 없음) → **요청 1번**
```json
{"query": "재미있는 책 비 오는 날", "genres": [], "moods": ["SB08"], "topics": ["MB02", "MB03"], "exclude_isbns": [], "top_k": 50}
```
(L9.2: 칸 이름 `keywords` → `topics`, `exclude_genres` → `exclude_isbns`. 값 · 순서 · 뜻은 그대로)

| 칸 | 타입 | 범위 · 규칙 (백엔드가 이미 검사한 값, `build_taste_request`가 만듦) |
|---|---|---|
| `query` | 문자열 | 사용자가 쓴 **원문**(1~500자). 추가 질문에 **직접 입력**한 글이 있으면 원문 뒤에 띄어쓰기로 붙임. **L6: 문장 없이 설문만 왔으면 빈 글자 `""`** ("취향 선택: …" 같은 만든 문장을 넣지 않음 — 모델이 사용자 말로 착각하지 않게) |
| `genres` | 문자열 목록 (`button_id`) | **장르를 골랐으면 늘 1개**(버튼마다 따로 부름, 순위 순서로), 안 골랐으면 `[]`. L9.5: 진짜 AI 는 첫 호출이 `[]`, 보충만 1개 (0-1). **L8: 장르 버튼 `GB01`~`GB07`** 중에서만 |
| `moods` | 문자열 목록 (`button_id`) | 설문 **스토리** + 추가 질문 mood 답, 중복 제거 · 순서 유지. **L8: `SB01`~`SB11`** 중에서만 |
| `topics` (L9.2 전 `keywords`) | 문자열 목록 (`button_id`) | 설문 **소재** + 추가 질문 theme 답, 중복 제거 · 순서 유지. **L8: `MB01`~`MB12`** 중에서만. 진짜 AI 에는 앞 3개만 (0-1) |
| `exclude_isbns` (L9.2 전 `exclude_genres`) | 문자열 목록 | **항상 `[]`** (재검색용, 이번엔 기능 없음). 칸은 보냄 |
| `top_k` | 정수 | 항상 50 (장르마다 50). L9.5: 진짜 AI 의 첫 호출(`genres: []`)만 100 (0-1) |

**L8 버튼 30개** (PM `C:\dev\v4\읽어볼래_취향버튼_30.csv`, 서버 상수 `backend/app/preferences.py`, 원본 대조 `tests/test_survey_v4.py`)
- **장르 7** (`genres`): `GB01` 로맨스 · `GB02` 추리·스릴러 · `GB03` 판타지·SF · `GB04` 역사·시대물 · `GB05` 일반 문학 · `GB06` 에세이 · `GB07` 기타 문학 형식
- **스토리 11** (`moods`): `SB01` 성장·인생 · `SB02` 만남·연애·이별 · `SB03` 관계·갈등 · `SB04` 사건·범죄 · `SB05` 판타지·모험 · `SB06` 경험·실화 · `SB07` 따뜻하고 편안한 분위기 · `SB08` 즐겁고 설레는 분위기 · `SB09` 슬프고 감성적인 분위기 · `SB10` 긴장감 있고 어두운 분위기 · `SB11` 비판적 이야기
- **소재 12** (`keywords`): `MB01` 사랑·연애 · `MB02` 가족·인간관계 · `MB03` 자아·심리 · `MB04` 일상·취미·생활 · `MB05` 추리·범죄 소재 · `MB06` 판타지·초자연적 존재 · `MB07` 과학·미래사회 · `MB08` 사회문제·가치관 · `MB09` 역사·시대적 배경 · `MB10` 공간·생활 배경 · `MB11` 인물·직업 · `MB12` 기타 관심 소재
- **L8.1(12/04)**: `SB02`(스토리, `moods` 칸) 표시명이 "사랑·연애" → **"만남·연애·이별"** 로 바뀜. **ID 는 그대로**라 AI 요청 · 응답은 바뀌는 것 없음. `MB01`(소재, `keywords` 칸)은 "사랑·연애" 그대로. PM 원본 CSV 는 아직 옛 글자 — 글자로 구분하지 말고 ID 로
- **책이 장르 버튼에 속함** = 도서 마스터 `major_1~3_genre_id` (백엔드 `books.major_genre_ids_json`). 백엔드는 이 기준으로 배분하므로, 모델도 `genres=["GB03"]`이면 이 기준으로 GB03 에 속하는 책에서 후보를 주면 됩니다
- **표준 태그 200개**(`backend/app/standard_tags.py`, 원본 `읽어볼래_표준태그_200.csv`): 버튼마다 붙은 태그(대표 이름 · 다른 말). 백엔드 Mock 은 이 단어로 책 제목 · 소개 · 키워드를 찾지만, **진짜 모델에서 태그를 어떻게 쓸지는 AI 쪽 몫**입니다 (작업지시서 L8 0-4)
- 스토리 · 소재로 후보를 **거르지 말고** 점수에만 반영해 주세요 (PM 규격, L6 그대로)
- (L6 의 세부 장르 14개 · 분위기 9 · 주제 16 ID 는 L8 부터 오지 않습니다 — 서버가 422 로 막음)
- **보내지 않는 것**: 옛 `genre`(KDC) 칸 · 도서관(`lib_codes`) · 수요 점수 — 백엔드가 응답을 받은 뒤 우리 규칙으로 거르고 합칩니다 (3장). 모델은 대출 이력 · 수요를 쓰지 않습니다

### 2-2. 응답 (모델 → 백엔드, 이 모양만 받음)

> **L9.2: 이 모양은 이제 가짜 모델(`ml_mock`) 전용입니다.** 진짜 AI 응답은 0-1 의 `{"results": [{isbn13, taste_score}]}`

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

> **L9.2: 실제로 만든 것은 `backend/app/ai_taste.py`** (헤더는 `Authorization` 이 아니라 `X-API-Key`, 실패 · 시간 초과는 503 으로 정함). 아래는 L4 때 예시로 남겨 둠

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

### 4-4. L8 실데이터: PM 통합 수요 파일 → `genre_demand_scores` (11/30, 지금 기준)

- 파일: `book_demand_integrated_rank_2026.csv` (PM 최종 데이터, 8,490줄, **책 하나에 한 줄**). 점수 칸 = **`predicted_monthly_demand_selected`** (선택 모델 `history_holdings_only`, **월간 대출량 예측 — 0~1 확률이 아님**). weighted 점수 · 순위 칸은 쓰지 않음
- 표는 L6 그대로이고 **넣는 값만 바뀜** (결정기록 L8 ⑤ ⑥):
  - `genre` = 장르 버튼 ID (책의 `major_genre_ids_json`, 도서 마스터 major_1~3). 한 책이 버튼 2개면 두 줄, **두 줄의 점수는 같음**
  - `demand_percentile_within_genre`: **이름은 percentile이지만 값은 월간 대출량 예측(0 이상 실수)**
  - **점수가 없는 책은 줄이 없음 (0으로 채우지 않음)** → 추천에서 빠짐. HIGH 책도 넣지 않음
- 백엔드는 책마다 이 점수 **하나**를 "수요"로 씀 (장르와 상관없이, 장르 평균 없음). 실데이터 LOW 3,854권: 중앙값 0 · 상위 25% 0.18 · 최대 1.53 → 최종 점수가 1을 조금 넘을 수 있음(최대 약 1.11, 화면엔 안 보임)
- 명령 · 순서 · SHA 는 `backend/README.md` "L8 데이터 적재 안내" (도서 마스터 먼저 → 수요)

### 4-4-옛. L6 실데이터: 장르별 수요 CSV (`genre_demand_scores`) — L8 부터 쓰지 않음 (기록용)

위 4-1~4-3은 L4 · [샘플]용 단일 점수 파일입니다. **실데이터 수요는 PM v3 모양**(책 · 장르마다 한 줄)이고 표 · 로더가 따로 있습니다 (`docs/DB구조.md` 10장, 결정기록 L6 ⑥⑧⑫).

```csv
isbn13,genre,demand_percentile_within_genre,genre_candidate_count,demand_model_version,ranking_population_id,dataset_version,normalization_version,as_of_date,prediction_period,score_status
9791155400968,SF,1,47,all_observed__M2_prior_genre_knn,retro-2026-01-10-other-prior0to3-c54c9f3e7444,nlp-master-sha256-5eba60ce8f49,method-A-midrank-v1,2025-12-31,2026-01_to_2026-10,VERIFIED_RETROSPECTIVE
```
- `demand_percentile_within_genre`: 같은 장르 안 상대 수요 위치 **0~1 (확률 아님)** — 최종 점수의 "수요"로 씀
- 한 파일 = 한 판: 버전 칸 6개(`demand_model_version` · `ranking_population_id` · `dataset_version` · `normalization_version` · `as_of_date` · `prediction_period`)는 모든 줄이 같은 값. `dataset_version`은 책 표와 같아야 함
- 책 표에 없는 책 · LOW가 아닌 책 · **그 책의 장르가 아닌** `genre` 는 **오류**(L4 로더처럼 건너뛰지 않음)
- (L6 당시) 파일: `demand_scores_LOW_by_genre_STAGING_REVIEW_ONLY.csv` 3,886줄 · 3,855권. L8 부터 로더는 이 모양을 "옛(L6) 수요 CSV 형식"으로 알려 주고 멈춤

---

## 5. 최종 점수 · 설정 · 시간 제한

- **최종 점수** = `TASTE_WEIGHT × preference_score + DEMAND_WEIGHT × 수요` (소수 둘째 자리). 정렬은 (최종 ↓, isbn ↑) — L6에서 "취향 ↓" 단계를 뺌 (genre_fill 과 같은 규칙, 결정기록 L6 ⑨)
- 응답의 `score` 칸에 최종 점수 (L5 보완 11/27: **화면에는 점수 숫자를 보이지 않음**. 칸은 그대로 남아 있고 순서 · 검증용), `reason` 칸에 `[샘플] 취향 키워드 'A · B · C'이 책 소개와 겹쳐요 (인기 목록 밖의 소장 도서)` (`matched_keywords`가 없으면 기본 문장). ~~L6: 실데이터 책은 앞머리가 `[샘플]` 대신 **`[시험용]`** (결정기록 L6 ㉑).~~ → **L9.3(12/02): 실데이터 책은 백엔드가 PM 문장 틀로 만들고(근거가 없으면 `""`), `[시험용]` 문장은 없앰** (API명세 2장 "추천 이유 규칙"). 진짜 모델이 붙으면 이 문구는 회의에서 다시 정합니다
- 설정 (`backend/.env`, 바꾸면 `docker compose up -d --force-recreate api`)

| 이름 | 기본 | 규칙 (어기면 서버가 켜지지 않음) |
|---|---|---|
| `RECOMMENDER` | `mock` | `mock` · `ml_mock` · `ai` (L9.2) |
| `IREAD_TASTE_API_URL` | (없음) | `RECOMMENDER=ai` 일 때 필수. http/https 기본 주소 (L9.2) |
| `IREAD_API_KEY` | (없음) | `RECOMMENDER=ai` 일 때 필수. 눈에 보이는 영문 · 숫자 · 기호만 (L9.2) |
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

> **L9.2 상태 (12/01)**: "코드" · "테스트"는 백엔드가 끝냄 — 가짜 AI 서버(`http.server`)로 정상 · 빈 결과 · 401 · 422 · 503 · 시간 초과 · 연결 실패 · 모양 틀림 · 점수 범위 밖 · ISBN 중복 · 로그 · 설정 빠짐 · 장르 0~3개 · 동시 호출 · 점수 섞기 (`tests/test_ai_taste.py` · `tests/test_ai_recommender.py`). **"실제로"는 진짜 AI 를 띄운 뒤** (VM 순서: `backend/README.md` "VM 배포 때 할 일")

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

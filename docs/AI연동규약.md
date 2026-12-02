# AI 추천 모델 연동 규약 (초안)

> **11/26 노션 초안 이름으로 변경 (L5)**: 취향 모델 요청 · 응답 이름을 PM 노션 7번 "API 입출력 명세(협의용 초안)"에 맞춤 (10-2), 설문은 세부 장르 14개(1~3개, 순위) · 분위기 · 주제 3묶음, 언어권 · 형식 kdc 규칙은 삭제 (9장의 해당 줄은 L3 기록으로 남김).
> 11/25 팀 회의 공유용 · 작성 2026-11-22
> **"규약"은 AI팀과 백엔드가 서로 지킬 약속입니다.** 이 약속만 맞으면 양쪽이 따로 작업해도 나중에 바로 연결됩니다.
> 지금 백엔드는 **Mock 추천기**(가짜 점수로 추천하는 임시 추천기)로 동작합니다. AI 모델이 오면 그 자리를 바꿔 끼웁니다.
> 표시가 **(회의에서 결정)**인 항목은 아직 정해지지 않았습니다.

## 1. 전체 흐름

```
[화면] 사용자가 문장 입력 (+ 추가 질문 답) 또는 취향 설문 선택 (L3부터 장르 칸은 없음, 9장)
   │  POST /api/recommend
   ▼
[백엔드] ① AI 모델에 질문 전달 ──▶ [AI 모델] 후보 책 + 점수 반환
         ② 우리 규칙으로 다시 거르기 (소장 중 / 인기 제외 / 장르 / 도서관)
         ③ 제목·소장 도서관 정보 붙이기 (DB)
   │
   ▼
[화면] 추천 카드 Top 5
```

**AI 모델이 할 일은 하나입니다.** "이 문장에 어울리는 책 번호(isbn13)와 점수"만 주면 됩니다.
- 제목, 도서관, 홈페이지, 응답 모양은 백엔드가 채웁니다.
- 그래서 화면과 API 응답 모양(`docs/API명세.md`)은 **바뀌지 않습니다.**

---

## 2. 입력 (백엔드 → AI)

| 칸 | 형식 | 필수 | 뜻 |
|---|---|---|---|
| `query` | 글자 | **필수** | 사용자가 쓴 문장. 예: "바다가 나오는 모험 이야기" |
| `genre` | 글자 또는 없음 | 선택 | KDC 앞자리 숫자. 예: `"8"` (문학) |
| `lib_codes` | 글자 목록 또는 없음 | 선택 | 이 도서관들 책만 원함 |
| `top_k` | 정수 | **필수** | 후보를 몇 권 줄지 (아래 주의 참고) |

```json
{ "query": "바다가 나오는 모험 이야기", "genre": "8", "lib_codes": null, "top_k": 50 }
```

- AI가 `genre`와 `lib_codes`를 **무시해도 됩니다.** 백엔드가 다시 거르기 때문입니다. 반영하면 결과가 더 좋아집니다.
- ⚠️ **`top_k`는 화면에 보여줄 수(5)보다 넉넉하게 요청할 예정입니다.**
  - AI가 5권을 줘도 백엔드가 인기 책이나 미소장 책을 빼면 5권보다 적게 남을 수 있습니다.
  - 그래서 예를 들어 50권을 받아서 거른 뒤 5권만 보여줍니다.
  - 몇 배로 받을지는 회의에서 결정합니다.

## 3. 출력 (AI → 백엔드)

```json
[
  { "isbn13": "9790000000001", "score": 0.87, "reason": "바다와 모험이 함께 나오는 이야기예요" },
  { "isbn13": "9790000000003", "score": 0.74 }
]
```

| 칸 | 형식 | 필수 | 뜻 |
|---|---|---|---|
| `isbn13` | 글자 13자리 | **필수** | 책 번호. 우리 DB `books.isbn13`과 같은 형식 (하이픈 없음) |
| `score` | 소수 | **필수** | 클수록 더 추천. 범위는 회의에서 결정 (제안: 0~1) |
| `reason` | 글자 | 선택 | 추천 이유 한 문장. 없으면 백엔드가 기본 문장을 붙임 |

약속
- **점수 높은 순**으로 정렬해서 줍니다. 백엔드는 그 순서를 그대로 지킵니다.
- 같은 `isbn13`이 두 번 나오지 않게 합니다.
- 맞는 책이 없으면 빈 목록 `[]`을 줍니다. 오류로 처리하지 않습니다.
- 우리 DB에 없는 `isbn13`이 오면 백엔드가 **조용히 건너뜁니다.** 오류가 나지 않습니다.
- 화면은 점수를 소수 둘째 자리까지 보여줍니다(예: `0.87`). 점수 범위를 정하면 사용자에게 보여줄지도 함께 정합니다.
- `reason`은 화면에 그대로 보입니다. 짧은 한국어 한 문장을 권장하고, 길이 제한은 회의에서 결정합니다.

백엔드 코드에서는 이 출력이 `Recommendation(isbn13, score, reason=None)`이라는 모양입니다(`backend/app/recommender.py`).

---

## 4. 전달 방식 비교 (회의에서 결정)

| | A. 파이썬 코드 폴더 | B. Azure ML 주소 + 키 |
|---|---|---|
| 무엇 | AI팀이 모델 파일 + 파이썬 코드를 주면 **우리 백엔드 안에서** 실행 | AI팀이 Azure ML에 모델을 올리고 **인터넷 주소(엔드포인트)와 키**를 줌. 백엔드가 그 주소로 요청 |
| AI팀이 줄 것 | 코드 폴더, 모델 파일, 필요한 패키지 목록(`requirements.txt`, 버전 포함), 사용 예시 | 엔드포인트 주소, 키, 요청·응답 예시 |
| 응답 속도 | 빠름 (네트워크를 안 거침) | 네트워크 시간이 더해짐 |
| 서버 부담 | 우리 VM의 메모리·CPU를 씀. 모델이 크면 VM을 키워야 함 | 우리 VM은 가벼움 |
| 비용 | VM 비용만 | Azure ML 사용료 별도 (켜져 있는 동안 계속 나갈 수 있음) |
| 모델 업데이트 | 새 폴더를 받아 백엔드 다시 빌드 | AI팀이 Azure에서 바꾸면 끝 (우리 작업 없음) |
| 비밀값 | 없음 | 키를 백엔드 `.env`에만 보관 (git·문서·화면에 절대 노출 금지) |
| 실패 위험 | 패키지 버전 충돌 | Azure 장애, 키 만료, 네트워크 문제 |
| 시작 준비 | 서버가 켜질 때 모델을 **한 번만** 불러옴 (요청마다 X) | 없음 |

**A를 고르면 AI팀에 요청할 것**
- 함수 하나로 부를 수 있게 해 주세요.
  - 예: `recommend(query, genre, lib_codes, top_k) -> [ {isbn13, score, reason?} ]`
- 모델 불러오기(느린 일)와 추천(빠른 일)을 나눠 주세요. 서버 시작 때 한 번만 불러올 수 있게 하기 위해서입니다.
- 파이썬 버전은 백엔드와 같은 3.13에서 동작해야 합니다. 맞지 않으면 회의에서 조정합니다.
- 필요 메모리와 1회 추천 시간을 알려 주세요.

**B를 고르면 AI팀에 요청할 것**
- 요청·응답 JSON을 위 2·3번 모양으로 맞춰 주세요. 다르면 백엔드가 변환합니다.
- 키 전달은 메신저 평문 말고 안전한 방법으로 해 주세요. 방법은 회의에서 결정합니다.
- 테스트용과 시연용 엔드포인트를 분리할지 정해야 합니다.

어느 방식이든 백엔드 쪽 작업은 같습니다.
1. 추천기 클래스 하나를 추가합니다.
2. `RECOMMENDER` 설정 이름 하나를 추가합니다.
3. 화면과 API 응답은 바꾸지 않습니다.

---

## 5. AI 결과를 받은 뒤 백엔드가 하는 일

AI 결과를 그대로 보여주지 않고, **우리 규칙으로 한 번 더 거릅니다**(`filter_candidates`). Mock 추천기도 같은 규칙을 씁니다.

| 순서 | 규칙 | 이유 |
|---|---|---|
| 1 | 우리 도서관에 **소장 중인** 책만 (`lib_codes`가 있으면 그 도서관만) | 빌릴 수 없는 책은 추천해도 소용없음 |
| 2 | **인기 대출 목록**에 있는 책은 제외 | 서비스 목적 = 숨은 책 추천 |
| 3 | 장르를 골랐으면 `books.kdc` 앞자리가 맞는 책만 | 사용자가 고른 장르를 지킴 |
| 4 | AI가 준 **순서(점수 순)는 그대로** 유지 | 순위는 AI가 결정 |
| 5 | 앞에서부터 `top_k`권(기본 5)만 | 화면에 보여줄 수 |
| 6 | 제목·소장 도서관·홈페이지를 DB에서 붙여 응답 | AI는 번호와 점수만 주면 됨 |

- 그래서 AI가 인기 책을 추천해도 화면에는 안 나옵니다. **AI가 미리 빼 주면** 후보를 덜 낭비해서 더 좋습니다.
- 거른 뒤 0권이면 화면에 "결과 없음" 안내가 나옵니다. 오류가 아닙니다.

---

## 6. 실패하거나 느릴 때 (회의에서 결정)

**시간 제한**
- 프론트는 **10초** 안에 응답이 없으면 "시간이 너무 오래 걸렸어요" 화면(다시 시도)을 보여줍니다 (L3부터. 그전에는 "서버에 연결할 수 없어요"). 5초가 지나면 "조금 더 시간이 걸리고 있어요" 안내가 먼저 나옵니다.
- 따라서 백엔드가 AI를 기다리는 시간은 그보다 짧아야 합니다. 제안: **5초**.
  - DB 조회 시간과 여유 시간을 남겨야 하기 때문입니다.
- AI 1회 추천에 실제로 걸리는 시간을 알려 주세요. 목표 응답 시간은 회의에서 결정합니다.

**AI가 실패하거나 시간을 넘겼을 때** (둘 중 하나를 고름)

| | ① Mock으로 대체 | ② 503 오류 |
|---|---|---|
| 무엇 | AI 대신 규칙 기반 추천(지금의 Mock)으로 결과를 줌 | "지금 추천을 할 수 없음"(503 Service Unavailable) 응답 |
| 사용자 화면 | 추천 카드가 나옴 (품질은 낮음) | "일시적인 오류가 생겼어요" + 다시 시도 버튼 |
| 장점 | 시연이 멈추지 않음 | 가짜 결과를 진짜처럼 보여주지 않음 (정직함) |
| 단점 | 사용자가 AI 결과로 오해할 수 있음 → `reason`에 "임시 추천" 표시 필요 | 시연 중 실패하면 결과를 못 보여줌 |

- 어느 쪽이든 실패 이유는 **서버 로그에만** 남깁니다. 화면에는 자세한 오류를 보여주지 않습니다.
- 연속 실패 시 잠깐 AI 호출을 멈출지(회로 차단)는 나중에 결정합니다.
- 참고: 이 처리는 아직 구현되지 않았습니다. 지금은 Mock만 있어서 이 상황이 생기지 않습니다. 방식이 정해지면 구현합니다.

---

## 7. `RECOMMENDER` 설정으로 바꾸기

백엔드 `.env` 파일의 한 줄로 어떤 추천기를 쓸지 고릅니다. `.env` 예시는 `backend/.env.example`에 있습니다.

```
RECOMMENDER=mock        # 지금 사용 가능한 값은 mock 하나
```

- 나중에 추가할 이름의 예는 아래와 같습니다. 정확한 이름은 회의 후 정합니다.
  - `RECOMMENDER=ai_local` (A. 코드 폴더)
  - `RECOMMENDER=azure_ml` (B. Azure ML)
  - B 방식이면 엔드포인트 주소와 키도 `.env`에 둡니다. 칸 이름은 그때 정합니다.
- 설정은 **서버가 켜질 때 한 번** 읽습니다. 바꾼 뒤에는 다시 시작해야 합니다.
  ```powershell
  cd C:\dev\readable\backend
  docker compose up -d --force-recreate api    # .env만 바꿨을 때 (DB 데이터 유지)
  docker compose up -d --build                 # 코드도 바꿨을 때 (DB 데이터 유지)
  ```
- 오타 같은 모르는 이름을 넣으면 서버가 **아예 켜지지 않습니다.** 잘못된 설정을 바로 알아채게 하기 위해서입니다.
- 시연 중 AI에 문제가 생기면 `RECOMMENDER=mock`으로 바꾸고 다시 시작해서 되돌릴 수 있습니다.
- 백엔드가 아예 멈추면 프론트 `.env`를 `VITE_API_MODE=mock`으로 바꿔 화면만 가짜 데이터로 시연할 수 있습니다.

---

## 8. 11/25 회의에서 정할 것

| # | 정할 것 | 선택지 / 제안 | 왜 중요한가 |
|---|---|---|---|
| 1 | **전달 방식** | A. 파이썬 코드 폴더 / B. Azure ML 주소·키 | 백엔드 작업, VM 크기, 비용이 달라짐 |
| 2 | **점수 범위** | 제안: 0~1, 높을수록 추천 / 화면에 보여줄지 | 화면 표시, 여러 모델 비교 |
| 3 | **응답 시간** | 목표 1회 추천 시간, 백엔드 대기 제한 (제안 5초) | 프론트 10초 제한 안에 끝나야 함 |
| 4 | **실패 처리** | ① Mock으로 대체 / ② 503 오류 | 시연 안정성 vs 정직한 결과 |
| 5 | **CSV 칸 이름** | 제안: DB 칸 이름 그대로 (`docs/DB구조.md`) + 전달 날짜·방법 | 실제 데이터를 넣는 스크립트를 만들려면 필요 |
| 6 | **장르 규칙** | KDC 앞 1자리(지금) / 2자리 이상 세분화 / AI가 장르를 따로 판단 | 장르 선택지와 필터 결과 |
| 7 | **인기 제외 기간** | 전체 기간(지금) / 최근 N개월 / 범위(전국·지역·도서관) | "숨은 책"의 정의 |
| 8 | **DB 위치** | Azure VM 안 Docker(지금 계획) / Azure Database for PostgreSQL | 비용, 백업, AI팀 접근 방법 |
| + | 후보 수 | AI에게 `top_k`를 몇 배로 요청할지 (제안: 50권) | 거른 뒤에도 5권이 남게 |
| + | `reason` | AI가 줄지, 길이 제한 | 화면 카드에 그대로 표시 |
| + | 테스트용 데이터 | AI팀과 백엔드가 같이 쓸 작은 샘플 질문·정답 목록 | 연결 후 결과가 맞는지 확인 |

---

## 9. 추가 질문 · 취향 설문 (L3, 11/25 회의 · 데이터·ML팀 답변 반영)

> 근거: `docs/추가질문_로딩_작업지시.md` 3장 · 7장. 아래 9-1의 ML 규격은 **11/25 답변이고 바뀔 수 있습니다.**
> L3에서는 **Recommender 약속(`recommend(db, query, genre, lib_codes, top_k)`)을 바꾸지 않습니다.** 새 규격에 맞춘 Mock은 L4에서 만듭니다.

### 9-1. ML팀 답변 (11/25) 정리
- **취향 모델 요청**: 문장 + 언어권 + 형식 + 분위기·소재 + 추가 질문 답
- **취향 모델 응답**: 후보 **최대 50권**, 책마다 취향 점수(0~1)와 일치 키워드 → 백엔드가 검증(소장·인기 제외·언어권·형식)해서 5권
- **수요 예측 CSV** (UTF-8): `isbn13, predicted_demand, demand_score(0~1), model_version, generated_at, prediction_start, prediction_end`. 예측값이 없는 책은 추천에서 뺌
- **최종 점수** (L4): 취향 점수 × 0.8 + 수요 점수 × 0.2 (비율은 `.env` 설정값으로)
- 배포 방식: Azure ML Online Endpoint (어려우면 FastAPI 추천 서버). 키는 `backend/.env`에만. 엔드포인트는 켜져 있는 동안 비용이 나가므로 시연 기간만
- 응답 시간 목표 P95 5초, 화면 제한 10초 그대로
- 데이터팀: books 표에 `literature_region` · `genre` 칸이 생기면 9-4의 kdc 임시 규칙을 그 칸으로 교체. 동화는 사용자가 고를 때만 추천(기본 제외, L4)

### 9-2. Clarifier 약속 (추가 질문 판단기)
`backend/app/clarifier.py` — Recommender와 같은 구조

```python
class Clarifier(Protocol):
    def next_question(self, query: str, answers: list[ClarifyAnswer]) -> ClarifyQuestionDef | None: ...
```
- 다음에 물을 질문 하나(`backend/app/preferences.py`의 `CLARIFY_QUESTIONS` 중 하나), 더 물을 것이 없으면 `None`
- 고르기: `.env`의 `CLARIFIER` (지금은 `mock`만, 없으면 mock, 모르는 이름이면 서버 시작 실패)
- "답 2개면 그만"은 router가 먼저 지키므로 판단기는 신경 쓰지 않아도 됩니다
- 질문 id·선택지를 바꾸려면 `preferences.py`와 화면 상수를 같이 바꿔야 합니다 (입력 검사가 이 목록을 씀)

### 9-3. 취향 항목 목록
- **L8(11/30): PM 취향 버튼 30개** — `genres` 장르 7(`GB01`~) · `moods` 스토리 11(`SB01`~) · `topics` 소재 12(`MB01`~), 모두 버튼 ID 로 주고받음 (칸 이름 그대로). 추가 질문 mood = 스토리 버튼, theme = 소재 버튼. 버튼마다 표준 태그(`backend/app/standard_tags.py`, 200개). 목록 · 예시는 `docs/API명세.md` 10장, AI 쪽 요청은 `docs/AI팀_연동가이드.md` 2-1
- 서버: `backend/app/preferences.py` 한 곳 (`PREFERENCE_GROUPS` **L5부터 3묶음**(L5 genres 14 · moods 8 · topics 6 → L6 14 · 9 · 16 → **L8 7 · 11 · 12**), `GENRE_MAX=3`, `CLARIFY_QUESTIONS` 2개). 목록은 `docs/API명세.md` 10-3
- 화면: `frontend/src/constants/preferences.ts` (3단계에서 만듦, "백엔드와 같아야 함" 주석)

### 9-4. 추천기에 넘기는 것 (임시, L3)
> L5(11/26): 아래 "언어권·형식" 줄은 **삭제된 규칙**입니다 (`literature_rules.py` 삭제, 설문은 거르지 않음). 9-5의 언어권·형식 · 후보 수 줄도 같음 — 후보 수는 `taste_model.MAX_CANDIDATES`(50)
- **합친 문장**: 원문 + 건너뛰지 않은 답마다 ` / {질문 이름}: {고른 값들}{, 직접 입력}` (`routers/recommend.py`의 `build_recommender_query`). 답이 없으면 원문 그대로
- **설문**: 화면이 `"취향 선택: " + 고른 값들`을 `query`로 만들어 보내고, 고른 값은 `preferences`에 따로 담김
- **언어권·형식**: 고르면 router가 추천기에 `top_k=50`으로 후보를 받아 `backend/app/literature_rules.py`(kdc 임시 규칙)로 거른 뒤 앞에서 `top_k`권
- 이야기 유형·분위기·주제는 지금은 거르지 않고 문장에만 들어감
- 기본 추천 이유는 원문 `query`로

### 9-5. AI팀·데이터팀 연결 때 바꿀 곳
| 바꿀 것 | 파일 | 무엇을 |
|---|---|---|
| 추가 질문 판단 | `backend/app/clarifier.py` | Clarifier 약속을 지키는 클래스 + `build_clarifier`에 이름 추가 |
| 추천 입력 | `backend/app/recommender.py`, `routers/recommend.py` | L4에서 Recommender 약속을 9-1 규격(언어권·형식·분위기·답을 칸으로)으로 바꾸고, 합친 문장 대신 칸으로 넘김 |
| 언어권·형식 | `backend/app/literature_rules.py` | kdc 규칙 → books의 `literature_region`·`genre` 칸 |
| 후보 수 | `literature_rules.CANDIDATE_LIMIT` | 지금 50 (ML 계획과 같음) |

---

## 10. 추천 구조 · ML 규격 Mock (L4, `docs/추천구조_ML규격_작업지시.md`)

> L4 완료(11/26, 5단계까지). **AI팀이 진짜 모델을 붙일 때는 [`docs/AI팀_연동가이드.md`](AI팀_연동가이드.md) 한 파일만 보면 됩니다.** 이 장은 결정 배경과 자세한 규칙입니다.

### 10-1. 수요 예측 CSV 불러오기 (L4 2단계)
- 받을 파일: ML팀 수요 예측 CSV (9-1). 우리 DB 표 `demand_scores`에 그대로 담음 (`docs/DB구조.md` 9장)
- 명령: `python -m scripts.load_demand_csv <파일> [--dry-run]` (Docker: `docker compose exec api …`)
- **CSV 규칙 (ML팀께 부탁)**
  - UTF-8 (BOM 괜찮음), 첫 줄은 정확히 이 7칸: `isbn13, predicted_demand, demand_score, model_version, generated_at, prediction_start, prediction_end` (순서는 상관없음)
  - `isbn13`은 13자리 숫자 **글자** (엑셀이 `9.79E+12`로 바꾸면 오류로 알려 줌)
  - `demand_score` 0~1, `predicted_demand` 0 이상, `model_version` 1~50자
  - `generated_at`은 ISO 시각(`2026-11-25T09:00:00+09:00`, 시간대가 없으면 UTC로 봄), `prediction_start`·`prediction_end`는 `YYYY-MM-DD`이고 시작 ≤ 끝
  - 한 파일에 같은 책은 한 줄만
- **불러오는 규칙 (결정기록 11/26 L4 1단계)**
  - 한 줄이라도 오류면 **아무것도 쓰지 않음**. 줄 번호와 이유만 출력(값은 출력하지 않음)
  - 우리 DB에 없는 책은 건너뛰고 개수만 출력
  - 통과하면 **표 전체를 새 파일로 교체** (같은 isbn만 바꾸지 않음 → 서로 다른 `model_version`이 섞이지 않음). 한 거래 안에서 하므로 중간에 실패하면 예전 표 그대로
  - **쓸 줄(우리 DB에 있는 책)이 0개면 아무것도 쓰지 않고 멈춤** (전체 교체로 표가 실수로 비는 것 방지)
  - ⚠️ 그래서 ML팀 파일을 한 번 불러오면, 시연용 가짜 수요 점수(L4 5단계 문학 샘플의 `sample-fake-0.1`)도 함께 사라짐
- 참고: 작업지시서 3-3에는 "같은 isbn은 교체"라고 적혀 있지만, 1단계 질문에서 **표 전체 교체**로 정했습니다 (작업지시서 원문은 그대로 둠)

### 10-2. 취향 모델 약속 `TasteModel` (L4 3단계 → **L5 3단계 노션 7번 이름**, `backend/app/taste_model.py`)
PM 노션 "API 입출력 명세(협의용 초안)" 이름 그대로입니다. 진짜 모델을 붙일 때는 **이 약속을 지키는 클래스 하나**를 만들면 됩니다. JSON 예시와 칸별 규칙은 [`docs/AI팀_연동가이드.md`](AI팀_연동가이드.md) 2장.

```python
TasteRequest(query, genres, moods, topics, exclude_isbns=[], top_k=50)   # .to_json() 이 보내는 JSON (L9.2: keywords → topics, exclude_genres → exclude_isbns)
  # build_taste_request(원문, 답, 설문)이 만든다:
  #   query = 원문 + 직접 입력 글(띄어쓰기로), genres = 설문 순위 그대로,
  #   moods = 설문 moods + mood 답, topics = 설문 topics + theme 답 (중복 제거 · 순서 유지), exclude_isbns 항상 []
  #   genre(KDC) · 도서관은 보내지 않음 (추천기가 받은 뒤 거름)
class TasteModel(Protocol):
    def candidates(self, db, request: TasteRequest) -> dict: ...   # 모델이 준 JSON 그대로
check_taste_output(raw) -> TasteResponse(status, model_version, dataset_version, candidate_count,
                                         candidates=[TasteCandidate(isbn13, preference_score, rank, matched_keywords)])
  # 하나라도 어기면 TasteOutputError (메시지는 검사 이름만) → /api/recommend 503
```

**응답 검사 `check_taste_output` (백엔드 안전장치, L5부터 전체 거절)**
| 경우 | 처리 |
|---|---|
| 객체가 아님 · `status` ≠ `"success"` · `model_version` / `dataset_version`이 비었거나 없음 | 전체 거절 |
| `candidates`가 목록이 아님 · 50개 넘음 · `candidate_count`(정수)가 실제 개수와 다름 | 전체 거절 |
| `isbn13`이 13자리 숫자 글자가 아님 (숫자형 `9790000000001`, `9.79E+12`, 공백 포함 등) · 같은 isbn13 두 번 | 전체 거절 |
| `preference_score`가 숫자가 아님 · 0~1 밖 · nan · inf · true/false | 전체 거절 |
| `rank`가 1부터 빠짐없이 1씩 증가하는 정수가 아님 · 일부 후보에만 있음 | 전체 거절. **모두 없으면 받은 순서가 순위 (임시, AI팀 확인 대기)** |
| `matched_keywords` (선택 칸, 노션에 없음 — 우리가 제안) | 없거나 `null`이면 `[]`, 글자 목록이 아니면 전체 거절. 빈 글자 · 20자 넘는 것은 빼고 앞 5개 |
| 모르는 칸 | 무시 |
- 로그에는 **거절한 검사 이름만** (`ml_mock` 추천기가 남김). isbn · 점수 · 키워드 값은 남기지 않음
- 걸린 시간(`inference_ms`)은 받지 않고 백엔드가 직접 잼

**가짜 취향 모델 `MockTasteModel` (지금 쓰는 것, `model_version="mock-taste-0.1"`, `dataset_version="mock"`)**
- 노션 7번 JSON 모양으로 돌려줌 → 진짜 모델과 같은 검사를 거침
- 후보: 소장 + 인기 제외만 (`filter_candidates`; genre · 도서관은 요청에 없으므로 추천기가 거름)
- 물어본 단어: `query`(원문 + 직접 입력) + `genres` · `moods` · `keywords`에 들어 있는 **키워드 사전(`MOCK_KEYWORDS` 25개)** 단어 (부분 글자, 예: "따뜻하고 잔잔한" → 따뜻·잔잔, "판타지·무협" → 판타지)
- 책의 `matched_keywords`: 물어본 단어 중 책 제목 + 소개에 있는 것 (사전 순서, 최대 5개)
- `preference_score`: `0.30 + SHA-256("taste|query|isbn13") 첫 바이트/255 × 0.40` + 키워드 하나당 0.15, 최대 1.0, 소수 둘째 자리 → 같은 입력이면 항상 같음
- 점수 높은 순(같으면 isbn 순), 최대 50개, `rank` 1부터

### 10-3. 추천기 `ml_mock` (L4 4단계, `backend/app/ml_mock_recommender.py`)
켜는 법: `backend/.env`에 `RECOMMENDER=ml_mock` → `docker compose up -d --force-recreate api`. 없거나 `mock`이면 **지금과 완전히 같음**.

```
router (/api/recommend)
  └ recommender.recommend(db, 합친 문장, genre, lib_codes, top_k, context=RecommendContext(원문, 답, 설문))
       MlMockRecommender
         0) build_taste_request(원문, 답, 설문) → 노션 6칸 (L5)
         1) TasteModel.candidates(TasteRequest) → JSON   ← 지금은 MockTasteModel
         2) check_taste_output (하나라도 틀리면 전체 거절 → router 503, L5)
         3) filter_candidates (소장 · 인기 제외 · 장르 · 도서관) — 모델에 안 보낸 조건 + 진짜 모델 대비 한 번 더
         4) demand_scores 와 합치기 (한 번에 조회) → 수요 점수 없는 책은 뺌
         5) 최종 = TASTE_WEIGHT × preference_score + DEMAND_WEIGHT × 수요 (소수 둘째 자리)
         6) (최종 ↓, 취향 ↓, isbn ↑) → top_k (적으면 채우지 않음)
  (L5: router 의 언어권·형식 50권 거르기는 삭제 — 항상 한 번 호출)
```

- **추천기 약속 확장 (선택 인자)**: `recommend(db, query, genre, lib_codes, top_k, *, context=None)`. `RecommendContext(query=원문, answers=[{question_id, choices, text, skipped}], preferences={genres, moods, topics} 또는 None)` (L5: 3묶음). `MockRecommender`는 받기만 하고 쓰지 않음
- **설정** (`backend/.env`, 모두 선택. 어기면 서버 시작 실패 — `RECOMMENDER`와 상관없이 항상 검사)
  | 이름 | 기본 | 규칙 |
  |---|---|---|
  | `RECOMMENDER` | `mock` | `mock` · `ml_mock` |
  | `TASTE_WEIGHT` | `0.8` | 0~1 숫자 |
  | `DEMAND_WEIGHT` | `0.2` | 0~1 숫자, 두 값의 합 = 1 (±0.001) |
  | `GENRE_FILL` (L5) | `split` | `split` · `sequential` — 세부 장르 순위 채우기 방식 (`app/genre_fill.py`, 아직 추천 흐름에 연결 안 함) |
- **추천 이유**: `matched_keywords`가 있으면 `[샘플] 취향 키워드 '성장 · 가족'이 책 소개와 겹쳐요 (인기 목록 밖의 소장 도서)` (최대 3개, " · "로). 숫자 · 퍼센트가 들어간 키워드는 이유에 넣지 않음(PM 6.2). 키워드가 없으면 router의 기본 문장
- **로그**: `ml_mock 추천: 모델 <버전>, 데이터 <버전>, 모델 후보 n권, 규칙 통과 n권, 수요 있음 n권, 모델 n ms, 전체 n ms` / 거절이면 `ml_mock 추천: 취향 모델 응답 거절 (<검사 이름>)` — 검색 문장 · 답 · 설문 · 키워드 값은 남기지 않음 (L5)
- 응답 모양(`/api/recommend`)은 그대로. `score`·`reason`의 뜻만 달라짐 (`docs/API명세.md`)

**ML팀이 바꿀 곳 (12월)**
| 바꿀 것 | 파일 | 무엇을 |
|---|---|---|
| 진짜 취향 모델 | 새 파일 (예: `app/azure_taste_model.py`) | `TasteModel` 약속(`candidates(db, request) -> dict`, L5)을 지키는 클래스. Endpoint 주소 · 키는 `backend/.env`에만, 10초 제한 안에서 |
| 추천기 이름 | `app/recommender.py`의 `build_recommender` | 예: `"azure_ml"` → `MlMockRecommender(AzureTasteModel(...), 가중치)` 한 줄. 검사 · 거르기 · 수요 합치기 · 이유는 그대로 재사용 |
| 수요 점수 | `scripts/load_demand_csv.py` | ML팀 CSV를 불러오기 (10-1) |

### 10-4. 시연용 문학 샘플 (L4 5단계, `backend/scripts/seed_literature_sample.py`)
- **따로 실행할 때만** 들어갑니다 (`seed_sample`에는 없음): `python -m scripts.seed_literature_sample` / `--remove`
- [샘플] 문학책 15권 `9790000000201`~`215` (한국 소설 4 · 시 2 · 수필 2 · 동화 1 · 일본 소설 2 · 영미 소설 2 · 기타 외국 소설 2), 소개 글에 키워드 사전 25개가 모두 들어 있음, SAMPLE001 · 002에 나눠 소장, 인기 목록 아님
- 가짜 수요: 이 15권 + 기존 샘플 5권 = 20줄 (`model_version="sample-fake-0.1"`, SHA-256 고정값). 이미 있는 줄(예: ML팀 CSV)은 덮어쓰지 않음
- `--remove`: `sample-fake-0.1` 수요 줄 + 201~215번의 소장 · 책만. 내 책장에 담긴 책은 책을 남기고 소장만 지움 → 기본 추천 결과는 원래대로 (테스트로 확인)
- ⚠️ 들어 있으면 기본 추천기(`mock`) 결과도 바뀝니다 → **시연 전 넣기 / ui-check 전 `--remove`**
- 시연 예: "가족 이야기가 있는 따뜻한 성장 소설" → 5권, 이유 `[샘플] 취향 키워드 '…'` / 설문 세부 장르 "성장·가족" + 분위기 "따뜻하고 잔잔한" → 키워드 이유가 붙은 여러 권 (L5: 언어권 · 형식 설문 예시는 삭제)

## 11. 진짜 취향 AI 연결 (L9.2, `docs/AI연결_L9.2_작업지시.md`)

> 실제 요청 · 응답 JSON 과 칸 규칙은 [`docs/AI팀_연동가이드.md`](AI팀_연동가이드.md) **0-1** 한 곳에 둡니다. 여기에는 규약(약속)만 적습니다.

| 약속 | 내용 | 근거 |
|---|---|---|
| 추천기 | `RECOMMENDER=ai` → `AiRecommender` (`ml_mock` 흐름 그대로, 취향만 진짜 AI). `mock` · `ml_mock` 은 그대로 남음 | 작업지시서 1 |
| 주소 · 키 | `.env` 의 `IREAD_TASTE_API_URL` · `IREAD_API_KEY` 만 사용 (요청에서 주소를 받지 않음). 하나라도 비거나 틀리면 서버가 켜지지 않음 | 결정기록 L9.2 ② |
| 호출 | ~~장르 버튼마다 한 번씩 **동시에**~~ → **L9.5(12/02)**: 장르를 골랐고 문장 · 스토리 · 소재 중 하나라도 있으면 **1번**(`genres=[]` · `top_k=100`) + 몫보다 적은 장르만 **보충**(`genres=[그 장르]` · `top_k=50`, 순위 순 · 차례로 · 최대 2번 · 보충마다 다시 셈 · 남은 시간 1.5초 미만이면 보충 안 함). **장르만 있으면** 예전처럼 장르마다 동시에(50권). 장르 0개 · 문장 검색은 1번(50권). `genres` 는 `[]` 또는 1개. 한 번 7초 · 전체 8초 · 응답 64KB 상한 · 리다이렉트 · 프록시 안 씀 | 결정기록 L9.2 ③ · ⑦ → L9.5 ① · ② · ⑤ |
| 실패 | 401 · 422 · 503 · 그 밖의 상태 · 시간 초과 · 연결 실패 · 응답 검사 실패 → **전체 503**, 하나만 실패해도 503(L9.5: 보충 호출도 같음). 가짜(`ml_mock`)로 바꾸지 않음 | 결정기록 L9.2 ④ · L9.5 ③ |
| 응답 검사 | 모양 · ISBN 13자리 글자 · 점수 0~1 · 중복 없음 · 최대 = 요청한 `top_k`(L9.5: 100 까지). 하나라도 틀리면 전체 거절 (L5 와 같은 방식) | 결정기록 L9.2 ④ · L9.5 ③ |
| 점수 | 취향은 **응답(요청)마다** 0~1, 같은 책은 먼저 부른(첫 호출) 쪽 값, 수요는 합친 후보 안에서 0~1 → 0.8 : 0.2 (소수 넷째 자리) | 결정기록 L9.2 ① · ⑨ · L9.5 ③ |
| 장르 | AI 가 다른 장르 책을 보내도 장르 채우기 규칙대로 (고른 장르가 없는 책은 넣지 않음, 모자라면 5권 미만) | 결정기록 L9.2 ⑧ |
| moods · topics | AI 에는 앞 3개만 (설문 → 추가 질문 답 순서) | 결정기록 L9.2 ⑤ |
| 이유 | ~~R09 임시 문장 (L9.3 전까지, PM 규칙상 관련성 확인 시에만 쓰는 문장이라 임시)~~ → **L9.3(12/02): 백엔드가 PM 문장 틀로 만듦. R09 는 `ai` + 검색 문장 + 다른 근거 없음일 때만** (API명세 2장 "추천 이유 규칙") | 결정기록 L9.2 ⑥ → L9.3 ④ |
| 로그 | 호출 수 · 권수 · 걸린 시간 · 오류 종류만(L9.5: 보충은 "n순위 장르"만). 검색 문장 · 고른 버튼 · 키 · AI 응답 내용 없음 | 작업지시서 1 · 결정기록 L9.5 ⑤ |
| 테스트 | 진짜 AI · 인터넷 접속 없이 가짜 AI 서버(`http.server`)로 | 작업지시서 2 |

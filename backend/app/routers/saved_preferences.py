"""저장한 취향 API (L11.4): 내 취향 조회 · 저장(덮어쓰기) · 지우기

- 회원 전용: 로그인 안 하면 401 "로그인이 필요해요" (내 서재 · 반응 API 와 같은 require_user)
- 주소 · 본문에 회원 번호를 받지 않는다 → 쿠키의 회원 것만 보고 바꾼다 (남의 취향은 볼 수도 바꿀 수도 없음)
- PUT · DELETE 는 요청 출처 검사(app/origin_check.py)를 먼저 통과해야 한다
- 422 는 새 API 끼리 같은 모양 {"detail": "입력한 내용을 확인해 주세요"}
- 저장만 한다. 추천 순위 · 점수에는 쓰지 않고, 자동으로 적용하지도 않는다 (화면의 "불러오기" 버튼만 씀)
- 저장한 값은 로그에 남기지 않는다
"""
import json

from fastapi import APIRouter, Depends, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import auth_crud
from app.clock import as_utc
from app.db import get_db
from app.models import SAVED_PREFERENCES_SCHEMA_VERSION, SavedPreferences, User
from app.preferences import PREFERENCE_GROUPS
from app.routers.auth import _INVALID_INPUT_RESPONSE, HideInputValidationRoute
from app.routers.bookshelf import _LOGIN_REQUIRED_RESPONSE, require_user
from app.schemas import SavedPreferencesPutRequest, SavedPreferencesResponse, SavedPreferencesValue

router = APIRouter(prefix="/api/saved-preferences", route_class=HideInputValidationRoute)

_EMPTY = SavedPreferencesResponse(preferences=None, updated_at=None, removed_count=0)


def read_saved(item: SavedPreferences | None) -> SavedPreferencesResponse:
    """DB 줄 → 응답. 지금 버튼 목록에 맞게 거른다 (결정기록 L11.4 ⑤)

    - 줄이 없거나 · 모르는 판(schema_version) · 글자가 깨져 읽을 수 없으면 → "저장한 것 없음"
    - 묶음마다: 지금 그 묶음 목록에 있는 ID 만, 순서 그대로, 중복은 한 번만, 최대 개수까지
      → 뺀 개수는 removed_count 로 알려 준다 (나중에 버튼이 바뀐 경우)
    - DB 는 고치지 않는다 (조회는 읽기만. 다음에 저장하면 그때 덮어씀)
    """
    if item is None or item.schema_version != SAVED_PREFERENCES_SCHEMA_VERSION:
        return _EMPTY
    try:
        data = json.loads(item.preferences_json)
    except (TypeError, ValueError):
        return _EMPTY
    if not isinstance(data, dict):
        return _EMPTY

    kept: dict[str, list[str]] = {}
    removed = 0
    for key, group in PREFERENCE_GROUPS.items():
        raw = data.get(key, [])
        if not isinstance(raw, list):
            raw = []
        values: list[str] = []
        for value in raw:
            if isinstance(value, str) and value in group.options and value not in values and len(values) < group.max_count:
                values.append(value)
            else:
                removed += 1
        kept[key] = values
    return SavedPreferencesResponse(
        preferences=SavedPreferencesValue(**kept),
        updated_at=as_utc(item.updated_at),  # SQLite 에서도 시간대(UTC)가 붙어 나가게
        removed_count=removed,
    )


@router.get("", response_model=SavedPreferencesResponse, responses={401: _LOGIN_REQUIRED_RESPONSE})
def get_my_saved_preferences(user: User = Depends(require_user), db: Session = Depends(get_db)):
    """내가 저장한 취향 (저장한 것이 없으면 preferences 가 null)"""
    return read_saved(auth_crud.get_saved_preferences(db, user.id))


@router.put(
    "",
    response_model=SavedPreferencesResponse,
    responses={401: _LOGIN_REQUIRED_RESPONSE, 422: _INVALID_INPUT_RESPONSE},
)
def put_my_saved_preferences(
    req: SavedPreferencesPutRequest,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """취향 저장 · 덮어쓰기 (둘 다 200). 같은 요청을 두 번 보내도 결과가 같다 (멱등)"""
    user_id = user.id  # rollback 뒤에도 쓰려고 미리 꺼내 둠
    try:
        item = auth_crud.save_saved_preferences(db, user_id, req.genres, req.moods, req.topics)
        db.commit()
    except IntegrityError:
        # 거의 동시에 두 번 처음 저장해 다른 요청이 먼저 줄을 만든 경우:
        # 되감고 다시 저장하면 이번엔 그 줄을 찾아 덮어쓴다 → 회원 번호가 키라서 줄은 하나뿐
        db.rollback()
        item = auth_crud.save_saved_preferences(db, user_id, req.genres, req.moods, req.topics)
        db.commit()
    return read_saved(item)


@router.delete("", status_code=204, responses={401: _LOGIN_REQUIRED_RESPONSE})
def delete_my_saved_preferences(user: User = Depends(require_user), db: Session = Depends(get_db)):
    """저장한 취향 지우기. 저장한 것이 없어도 204 (내 서재 빼기 · 반응 취소와 같음)"""
    auth_crud.delete_saved_preferences(db, user.id)
    db.commit()
    return Response(status_code=204)

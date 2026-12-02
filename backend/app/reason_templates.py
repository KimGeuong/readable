"""추천 이유 문장 틀 19종 + 태그 표현 200개 (L9.3 2단계 PM 템플릿 v1.1 18종 + L9.4 R12)

PM 자료(C:\\dev\\v6\\, 저장소 밖)를 코드 상수로 옮겼다. 원본 CSV 는 저장소에 넣지 않는다.
  - recommendation_reason_templates_200_v1_1.csv → REASON_TEMPLATES (notes 칸은 설명이라 옮기지 않음, 규칙은 reasons.py)
  - keyword_expression_mapping_200_v1.csv → TAG_EXPRESSIONS (앞 12칸은 L8 태그 사전 standard_tags.py 와 같아서 표현 6칸만)
  - tests/test_reason_templates.py 가 이 상수와 원본이 같은지 확인한다 (원본이 없으면 그 묶음만 건너뜀, L8 방식)

⚠️ 이유 문장에는 **이 파일의 글자만** 들어간다 (DB 글자는 넣지 않음 — 화면 글자 그대로 표시와 함께 XSS 방지)

L9.4(12/02): PM 12/02 채팅으로 바뀐 틀 (CSV v1.2 는 오지 않음 → 이 상수와 결정기록 L9.4 가 출처)
  - R01 · R04 · R05 · R07 (A/B 모두, 두 줄 글자 같음): 장르 자리 = 고른 장르 버튼 글자 {genre_label} ("선택하신 ___ 장르")
  - R12 추가: ai 추천 + 고른 버튼 1개 이상 + 다른 근거 없음 → "선택하신 취향을 고려하여 추천한 작품이에요."
  - 나머지 틀(R02 · R03 · R06 · R08 · R09 · R10 · R11)은 원본 v1.1 그대로
"""
from dataclasses import dataclass

# 표현 200줄 모두 같은 근거 정책: 책 단위로 확인된(confirmed) 것만 단정, 겉보기 일치 · 비슷함만으로는 단정하지 않음
EVIDENCE_POLICY = "verify_book_level_context; do_not_assert_from_surface_hit_or_similarity_alone"


@dataclass(frozen=True)
class TagExpression:
    """태그 하나의 이유 표현 (원본 CSV 칸 이름 그대로)

    reason_type: genre / story / material
    reason_modifier: 스토리 · 소재 표현 (예: "인물의 성장 과정을 다루는"), 장르는 빈 글자
    genre_noun · genre_object: 장르 표현 (예: "SF 작품" · "SF 작품을"), 스토리 · 소재는 빈 글자
    display_dedup_group: 같은 뜻 묶음. 같은 묶음 표현은 이유에 한 번만 (예: S015 · M001 = romance_general)
    """
    tag_id: str
    reason_type: str
    reason_modifier: str
    genre_noun: str
    genre_object: str
    display_dedup_group: str


@dataclass(frozen=True)
class ReasonTemplate:
    """문장 틀 하나 (원본 CSV 칸 이름 그대로, notes 제외)

    required_slots: 채울 빈칸 이름 (원본은 "|" 로 이은 글자)
    reason_short: 카드 1문장 / reason_detail: 상세 1~2문장
    ui_action: show(보임) / hide(이유 칸 숨김, R10)
    """
    template_id: str
    match_type: str
    variant: str
    required_slots: tuple[str, ...]
    reason_short: str
    reason_detail: str
    apply_condition: str
    ui_action: str


TAG_EXPRESSIONS: tuple[TagExpression, ...] = (
    # GB01 로맨스
    TagExpression('G001', 'genre', '', '로맨스 판타지 작품', '로맨스 판타지 작품을', 'G001'),
    TagExpression('G002', 'genre', '', '로맨틱 코미디 작품', '로맨틱 코미디 작품을', 'G002'),
    # GB02 추리·스릴러
    TagExpression('G003', 'genre', '', '미스터리 작품', '미스터리 작품을', 'G003'),
    TagExpression('G004', 'genre', '', '본격 추리 작품', '본격 추리 작품을', 'G004'),
    TagExpression('G005', 'genre', '', '사회파 추리 작품', '사회파 추리 작품을', 'G005'),
    TagExpression('G006', 'genre', '', '심리 스릴러 작품', '심리 스릴러 작품을', 'G006'),
    TagExpression('G007', 'genre', '', '범죄 스릴러 작품', '범죄 스릴러 작품을', 'G007'),
    # GB03 판타지·SF
    TagExpression('G008', 'genre', '', '현대 판타지 작품', '현대 판타지 작품을', 'G008'),
    TagExpression('G009', 'genre', '', '무협 작품', '무협 작품을', 'G009'),
    TagExpression('G010', 'genre', '', 'SF 작품', 'SF 작품을', 'G010'),
    TagExpression('G011', 'genre', '', '마술적 사실주의 작품', '마술적 사실주의 작품을', 'G011'),
    # GB04 역사·시대물
    TagExpression('G012', 'genre', '', '역사소설', '역사소설을', 'G012'),
    TagExpression('G013', 'genre', '', '궁중물', '궁중물을', 'G013'),
    TagExpression('G014', 'genre', '', '대체역사 작품', '대체역사 작품을', 'G014'),
    # GB05 일반 문학
    TagExpression('G015', 'genre', '', '고전소설', '고전소설을', 'G015'),
    TagExpression('G016', 'genre', '', '단편소설', '단편소설을', 'G016'),
    TagExpression('G017', 'genre', '', '세계 명작', '세계 명작을', 'G017'),
    TagExpression('G018', 'genre', '', '퀴어 문학 작품', '퀴어 문학 작품을', 'G018'),
    TagExpression('G019', 'genre', '', '블랙 코미디 작품', '블랙 코미디 작품을', 'G019'),
    # GB06 에세이
    TagExpression('G020', 'genre', '', '여행 에세이', '여행 에세이를', 'G020'),
    TagExpression('G021', 'genre', '', '감성 에세이', '감성 에세이를', 'G021'),
    # GB07 기타 문학 형식
    TagExpression('G022', 'genre', '', '시집', '시집을', 'G022'),
    TagExpression('G023', 'genre', '', '그래픽노블', '그래픽노블을', 'G023'),
    TagExpression('G024', 'genre', '', '그림책', '그림책을', 'G024'),
    # SB01 성장·인생
    TagExpression('S001', 'story', '인물의 성장 과정을 다루는', '', '', 'S001'),
    TagExpression('S002', 'story', '자신을 알아가는 과정을 다루는', '', '', 'S002'),
    TagExpression('S003', 'story', '마음의 치유를 다루는', '', '', 'comfort_recovery'),
    TagExpression('S004', 'story', '방황하는 인물의 이야기를 담은', '', '', 'S004'),
    TagExpression('S005', 'story', '새로운 도전을 다루는', '', '', 'S005'),
    TagExpression('S006', 'story', '실패의 경험을 다루는', '', '', 'S006'),
    TagExpression('S007', 'story', '삶을 돌아보는', '', '', 'S007'),
    TagExpression('S008', 'story', '독립을 향한 과정을 다루는', '', '', 'S008'),
    TagExpression('S009', 'story', '애도의 과정을 다루는', '', '', 'S009'),
    # SB02 사랑·연애
    TagExpression('S010', 'story', '첫사랑의 이야기를 담은', '', '', 'S010'),
    TagExpression('S011', 'story', '짝사랑을 다루는', '', '', 'S011'),
    TagExpression('S012', 'story', '다시 만나는 인물들의 이야기를 담은', '', '', 'S012'),
    TagExpression('S013', 'story', '이별의 이야기를 담은', '', '', 'S013'),
    TagExpression('S014', 'story', '삼각관계를 다루는', '', '', 'S014'),
    TagExpression('S015', 'story', '연애 이야기를 담은', '', '', 'romance_general'),
    TagExpression('S016', 'story', '결혼에 관한 이야기를 담은', '', '', 'S016'),
    TagExpression('S017', 'story', '이혼을 다루는', '', '', 'S017'),
    TagExpression('S018', 'story', '불륜을 다루는', '', '', 'S018'),
    TagExpression('S019', 'story', '운명적인 사랑을 다루는', '', '', 'S019'),
    TagExpression('S020', 'story', '직장 내 연애를 다루는', '', '', 'S020'),
    TagExpression('S021', 'story', '인물 사이의 오해를 다루는', '', '', 'S021'),
    TagExpression('S022', 'story', '고백에 얽힌 이야기를 담은', '', '', 'S022'),
    # SB03 관계·갈등
    TagExpression('S023', 'story', '용서의 의미를 다루는', '', '', 'S023'),
    TagExpression('S024', 'story', '화해의 과정을 다루는', '', '', 'S024'),
    TagExpression('S025', 'story', '배신에 얽힌 이야기를 담은', '', '', 'S025'),
    # SB04 사건·범죄
    TagExpression('S026', 'story', '반전 요소가 있는', '', '', 'S026'),
    TagExpression('S027', 'story', '복수에 얽힌 이야기를 담은', '', '', 'S027'),
    TagExpression('S028', 'story', '살인 사건을 다루는', '', '', 'S028'),
    TagExpression('S029', 'story', '연쇄살인 사건을 다루는', '', '', 'S029'),
    TagExpression('S030', 'story', '실종 사건을 다루는', '', '', 'S030'),
    TagExpression('S031', 'story', '납치 사건을 다루는', '', '', 'S031'),
    TagExpression('S032', 'story', '감금 상황을 다루는', '', '', 'S032'),
    TagExpression('S033', 'story', '사건을 수사하는 과정을 담은', '', '', 'S033'),
    TagExpression('S034', 'story', '첩보 활동을 다루는', '', '', 'S034'),
    TagExpression('S035', 'story', '음모에 얽힌 이야기를 담은', '', '', 'S035'),
    TagExpression('S036', 'story', '추적의 과정을 다루는', '', '', 'S036'),
    TagExpression('S037', 'story', '생존을 둘러싼 이야기를 담은', '', '', 'S037'),
    TagExpression('S038', 'story', '선과 악의 대립과 권선징악을 다루는', '', '', 'S038'),
    # SB05 판타지·모험
    TagExpression('S039', 'story', '시간여행을 다루는', '', '', 'S039'),
    TagExpression('S040', 'story', '과거로 돌아가는 회귀 설정을 담은', '', '', 'S040'),
    TagExpression('S041', 'story', '환생을 다루는', '', '', 'S041'),
    TagExpression('S042', 'story', '우주여행을 다루는', '', '', 'S042'),
    TagExpression('S043', 'story', '모험 이야기를 담은', '', '', 'S043'),
    # SB06 경험·실화
    TagExpression('S044', 'story', '여행의 경험을 다루는', '', '', 'S044'),
    TagExpression('S045', 'story', '실제 이야기를 바탕으로 한', '', '', 'S045'),
    # SB07 따뜻하고 편안한 분위기
    TagExpression('S046', 'story', '위로와 회복의 정서를 담은', '', '', 'comfort_recovery'),
    TagExpression('S047', 'story', '위로의 정서를 담은', '', '', 'comfort_recovery'),
    TagExpression('S048', 'story', '따뜻한 분위기의', '', '', 'warm_mood'),
    TagExpression('S049', 'story', '감동적인 정서를 담은', '', '', 'S049'),
    TagExpression('S050', 'story', '공감할 만한 경험이나 감정을 다루는', '', '', 'S050'),
    TagExpression('S051', 'story', '잔잔한 분위기의', '', '', 'S051'),
    # SB08 즐겁고 설레는 분위기
    TagExpression('S052', 'story', '유쾌한 분위기의', '', '', 'S052'),
    TagExpression('S053', 'story', '유머 요소를 담은', '', '', 'S053'),
    TagExpression('S054', 'story', '설렘의 정서를 담은', '', '', 'S054'),
    TagExpression('S055', 'story', '애틋한 정서를 담은', '', '', 'S055'),
    # SB09 슬프고 감성적인 분위기
    TagExpression('S056', 'story', '여운을 남기는 분위기의', '', '', 'S056'),
    TagExpression('S057', 'story', '슬픔의 정서를 담은', '', '', 'S057'),
    TagExpression('S058', 'story', '먹먹한 정서를 담은', '', '', 'S058'),
    TagExpression('S059', 'story', '서정적인 분위기의', '', '', 'S059'),
    # SB10 긴장감 있고 어두운 분위기
    TagExpression('S060', 'story', '긴장감 있는 분위기의', '', '', 'suspense'),
    TagExpression('S061', 'story', '몰입감을 주는 전개가 특징인', '', '', 'S061'),
    TagExpression('S062', 'story', '공포 요소가 있는', '', '', 'S062'),
    TagExpression('S063', 'story', '기괴한 분위기의', '', '', 'S063'),
    TagExpression('S064', 'story', '몽환적인 분위기의', '', '', 'S064'),
    TagExpression('S065', 'story', '서스펜스 요소가 있는', '', '', 'suspense'),
    # SB11 비판적 이야기
    TagExpression('S066', 'story', '풍자적 요소를 담은', '', '', 'S066'),
    # MB01 사랑·연애
    TagExpression('M001', 'material', '사랑에 관한 이야기를 담은', '', '', 'romance_general'),
    TagExpression('M002', 'material', '소꿉친구가 등장하는', '', '', 'M002'),
    TagExpression('M003', 'material', '헌신을 다루는', '', '', 'M003'),
    TagExpression('M004', 'material', '집착을 다루는', '', '', 'M004'),
    TagExpression('M005', 'material', '순정의 정서를 담은', '', '', 'M005'),
    TagExpression('M006', 'material', '질투를 다루는', '', '', 'M006'),
    # MB02 가족·인간관계
    TagExpression('M007', 'material', '우정에 관한 이야기를 담은', '', '', 'M007'),
    TagExpression('M008', 'material', '가족 관계를 다루는', '', '', 'family_general'),
    TagExpression('M009', 'material', '가족 간의 애정을 다루는', '', '', 'family_general'),
    TagExpression('M010', 'material', '부모와 자녀의 관계를 다루는', '', '', 'M010'),
    TagExpression('M011', 'material', '형제자매의 관계를 다루는', '', '', 'M011'),
    TagExpression('M012', 'material', '어머니와 딸의 관계를 다루는', '', '', 'M012'),
    TagExpression('M013', 'material', '세대 간 갈등을 다루는', '', '', 'M013'),
    TagExpression('M014', 'material', '한부모가족의 이야기를 담은', '', '', 'M014'),
    TagExpression('M015', 'material', '입양을 다루는', '', '', 'M015'),
    TagExpression('M016', 'material', '육아를 다루는', '', '', 'M016'),
    TagExpression('M017', 'material', '가정폭력 문제를 다루는', '', '', 'M017'),
    TagExpression('M018', 'material', '학교폭력 문제를 다루는', '', '', 'M018'),
    TagExpression('M019', 'material', '따돌림을 다루는', '', '', 'M019'),
    TagExpression('M020', 'material', '사람 사이의 관계를 다루는', '', '', 'M020'),
    TagExpression('M021', 'material', '이웃과의 관계를 다루는', '', '', 'M021'),
    TagExpression('M022', 'material', '연대를 다루는', '', '', 'M022'),
    TagExpression('M023', 'material', '신뢰를 다루는', '', '', 'M023'),
    # MB03 자아·심리
    TagExpression('M024', 'material', '정체성에 관한 고민을 다루는', '', '', 'M024'),
    TagExpression('M025', 'material', '자존감을 다루는', '', '', 'M025'),
    TagExpression('M026', 'material', '청춘의 이야기를 담은', '', '', 'M026'),
    TagExpression('M027', 'material', '꿈에 관한 이야기를 담은', '', '', 'M027'),
    TagExpression('M028', 'material', '죽음을 다루는', '', '', 'M028'),
    TagExpression('M029', 'material', '용기를 주제로 다루는', '', '', 'M029'),
    TagExpression('M030', 'material', '희망을 주제로 다루는', '', '', 'M030'),
    TagExpression('M031', 'material', '고독을 다루는', '', '', 'M031'),
    TagExpression('M032', 'material', '불안의 감정을 다루는', '', '', 'M032'),
    TagExpression('M033', 'material', '우울의 감정을 다루는', '', '', 'M033'),
    TagExpression('M034', 'material', '번아웃을 다루는', '', '', 'M034'),
    TagExpression('M035', 'material', '트라우마를 다루는', '', '', 'M035'),
    TagExpression('M036', 'material', '상실의 경험을 다루는', '', '', 'M036'),
    # MB04 일상·취미·생활
    TagExpression('M037', 'material', '일상의 모습을 담은', '', '', 'M037'),
    TagExpression('M038', 'material', '일상 속 소소한 행복을 다루는', '', '', 'M038'),
    TagExpression('M039', 'material', '행복을 주제로 다루는', '', '', 'M039'),
    TagExpression('M040', 'material', '취업에 관한 이야기를 담은', '', '', 'M040'),
    TagExpression('M041', 'material', '직장 생활을 다루는', '', '', 'M041'),
    TagExpression('M042', 'material', '퇴사를 다루는', '', '', 'M042'),
    TagExpression('M043', 'material', '책방을 소재로 하는', '', '', 'M043'),
    TagExpression('M044', 'material', '도서관을 소재로 하는', '', '', 'M044'),
    TagExpression('M045', 'material', '독서를 소재로 하는', '', '', 'M045'),
    TagExpression('M046', 'material', '글쓰기를 소재로 하는', '', '', 'M046'),
    TagExpression('M047', 'material', '요리를 소재로 하는', '', '', 'M047'),
    TagExpression('M048', 'material', '커피를 소재로 하는', '', '', 'M048'),
    TagExpression('M049', 'material', '반려동물을 소재로 하는', '', '', 'M049'),
    TagExpression('M050', 'material', '고양이가 등장하는', '', '', 'M050'),
    TagExpression('M051', 'material', '강아지가 등장하는', '', '', 'M051'),
    TagExpression('M052', 'material', '자연을 소재로 하는', '', '', 'M052'),
    TagExpression('M053', 'material', '시골에서의 생활을 다루는', '', '', 'M053'),
    # MB05 추리·범죄 소재
    TagExpression('M054', 'material', '비밀에 얽힌 이야기를 담은', '', '', 'M054'),
    TagExpression('M055', 'material', '밀실을 소재로 하는', '', '', 'M055'),
    TagExpression('M056', 'material', '탐정이 등장하는', '', '', 'M056'),
    TagExpression('M057', 'material', '형사가 등장하는', '', '', 'M057'),
    TagExpression('M058', 'material', '범죄를 다루는', '', '', 'M058'),
    TagExpression('M059', 'material', '사이코패스라는 인물 설정을 다루는', '', '', 'M059'),
    # MB06 판타지·초자연적 존재
    TagExpression('M060', 'material', '마법을 소재로 하는', '', '', 'M060'),
    TagExpression('M061', 'material', '초능력을 소재로 하는', '', '', 'M061'),
    TagExpression('M062', 'material', '마법사가 등장하는', '', '', 'M062'),
    TagExpression('M063', 'material', '헌터라는 인물 설정을 담은', '', '', 'M063'),
    TagExpression('M064', 'material', '흡혈귀가 등장하는', '', '', 'M064'),
    TagExpression('M065', 'material', '오컬트 요소를 담은', '', '', 'M065'),
    TagExpression('M066', 'material', '마왕이 등장하는', '', '', 'M066'),
    TagExpression('M067', 'material', '드래곤이 등장하는', '', '', 'M067'),
    TagExpression('M068', 'material', '요괴가 등장하는', '', '', 'M068'),
    TagExpression('M069', 'material', '귀신이 등장하는', '', '', 'M069'),
    TagExpression('M070', 'material', '좀비가 등장하는', '', '', 'M070'),
    # MB07 과학·미래사회
    TagExpression('M071', 'material', '외계 생명체가 등장하는', '', '', 'M071'),
    TagExpression('M072', 'material', '인공지능을 소재로 하는', '', '', 'M072'),
    TagExpression('M073', 'material', '로봇을 소재로 하는', '', '', 'M073'),
    TagExpression('M074', 'material', '디스토피아적 세계를 다루는', '', '', 'M074'),
    TagExpression('M075', 'material', '세계의 종말 또는 그 이후를 소재로 하는', '', '', 'M075'),
    TagExpression('M076', 'material', '가상현실을 소재로 하는', '', '', 'M076'),
    # MB08 사회문제·가치관
    TagExpression('M077', 'material', '사회에 대한 비판적 시각을 담은', '', '', 'M077'),
    TagExpression('M078', 'material', '페미니즘을 다루는', '', '', 'M078'),
    TagExpression('M079', 'material', '여성의 경험과 이야기를 다루는', '', '', 'M079'),
    TagExpression('M080', 'material', '차별 문제를 다루는', '', '', 'M080'),
    TagExpression('M081', 'material', '불평등을 다루는', '', '', 'inequality'),
    TagExpression('M082', 'material', '빈곤 문제를 다루는', '', '', 'M082'),
    TagExpression('M083', 'material', '노동에 관한 이야기를 담은', '', '', 'M083'),
    TagExpression('M084', 'material', '빈부 격차를 다루는', '', '', 'inequality'),
    TagExpression('M085', 'material', '인권을 다루는', '', '', 'M085'),
    TagExpression('M086', 'material', '장애와 관련된 이야기를 담은', '', '', 'M086'),
    TagExpression('M087', 'material', '이주 경험을 다루는', '', '', 'M087'),
    TagExpression('M088', 'material', '난민의 이야기를 담은', '', '', 'M088'),
    TagExpression('M089', 'material', '환경문제를 다루는', '', '', 'M089'),
    TagExpression('M090', 'material', '기후위기를 다루는', '', '', 'M090'),
    # MB09 역사·시대적 배경
    TagExpression('M091', 'material', '전쟁을 소재로 하는', '', '', 'M091'),
    TagExpression('M092', 'material', '일제강점기와 관련된 이야기를 담은', '', '', 'M092'),
    TagExpression('M093', 'material', '한국전쟁을 소재로 하는', '', '', 'M093'),
    TagExpression('M094', 'material', '분단을 다루는', '', '', 'M094'),
    TagExpression('M095', 'material', '혁명을 소재로 하는', '', '', 'M095'),
    TagExpression('M096', 'material', '조선 시대와 관련된 이야기를 담은', '', '', 'M096'),
    # MB10 공간·생활 배경
    TagExpression('M097', 'material', '도시를 소재로 하는', '', '', 'M097'),
    TagExpression('M098', 'material', '학교 생활을 다루는', '', '', 'M098'),
    TagExpression('M099', 'material', '무인도를 소재로 하는', '', '', 'M099'),
    TagExpression('M100', 'material', '고향에 관한 이야기를 담은', '', '', 'M100'),
    # MB11 인물·직업
    TagExpression('M101', 'material', '대학생이 등장하는', '', '', 'M101'),
    TagExpression('M102', 'material', '직장인이 등장하는', '', '', 'M102'),
    TagExpression('M103', 'material', '재벌을 소재로 하는', '', '', 'M103'),
    TagExpression('M104', 'material', '아이돌을 소재로 하는', '', '', 'M104'),
    TagExpression('M105', 'material', '영웅이 등장하는', '', '', 'M105'),
    TagExpression('M106', 'material', '악당이 등장하는', '', '', 'M106'),
    # MB12 기타 관심 소재
    TagExpression('M107', 'material', '스포츠를 소재로 하는', '', '', 'M107'),
    TagExpression('M108', 'material', '게임을 소재로 하는', '', '', 'M108'),
    TagExpression('M109', 'material', '신화를 소재로 하는', '', '', 'M109'),
    TagExpression('M110', 'material', '전설을 소재로 하는', '', '', 'M110'),
)

REASON_TEMPLATES: tuple[ReasonTemplate, ...] = (
    # R01 · R04 · R05 · R07: PM 12/02 새 문장 (A/B 같음)
    ReasonTemplate('R01A', 'G', 'A', ('genre_label',),
                   '선택하신 {genre_label} 장르를 반영하여 추천했어요.',
                   '선택하신 {genre_label} 장르를 반영하여 추천했어요.',
                   'verified_positive_match', 'show'),
    ReasonTemplate('R01B', 'G', 'B', ('genre_label',),
                   '선택하신 {genre_label} 장르를 반영하여 추천했어요.',
                   '선택하신 {genre_label} 장르를 반영하여 추천했어요.',
                   'verified_positive_match', 'show'),
    ReasonTemplate('R02A', 'S', 'A', ('story_modifier',),
                   '{story_modifier} 작품이라 추천했어요.',
                   '{story_modifier} 작품이라 추천했어요.',
                   'verified_positive_match', 'show'),
    ReasonTemplate('R02B', 'S', 'B', ('story_modifier',),
                   '찾으시는 취향에 맞춰 {story_modifier} 작품을 골랐어요.',
                   '찾으시는 취향에 맞춰 {story_modifier} 작품을 골랐어요.',
                   'verified_positive_match', 'show'),
    ReasonTemplate('R03A', 'M', 'A', ('material_modifier',),
                   '{material_modifier} 작품이라 추천했어요.',
                   '{material_modifier} 작품이라 추천했어요.',
                   'verified_positive_match', 'show'),
    ReasonTemplate('R03B', 'M', 'B', ('material_modifier',),
                   '관심 있는 소재에 맞춰 {material_modifier} 작품을 골랐어요.',
                   '관심 있는 소재에 맞춰 {material_modifier} 작품을 골랐어요.',
                   'verified_positive_match', 'show'),
    ReasonTemplate('R04A', 'GS', 'A', ('genre_label', 'story_modifier'),
                   '선택하신 {genre_label} 장르에서 {story_modifier} 책을 골랐어요.',
                   '선택하신 {genre_label} 장르에서 {story_modifier} 책을 골랐어요.',
                   'verified_positive_match', 'show'),
    ReasonTemplate('R04B', 'GS', 'B', ('genre_label', 'story_modifier'),
                   '선택하신 {genre_label} 장르에서 {story_modifier} 책을 골랐어요.',
                   '선택하신 {genre_label} 장르에서 {story_modifier} 책을 골랐어요.',
                   'verified_positive_match', 'show'),
    ReasonTemplate('R05A', 'GM', 'A', ('genre_label', 'material_modifier'),
                   '선택하신 {genre_label} 장르에서 {material_modifier} 책을 골랐어요.',
                   '선택하신 {genre_label} 장르에서 {material_modifier} 책을 골랐어요.',
                   'verified_positive_match', 'show'),
    ReasonTemplate('R05B', 'GM', 'B', ('genre_label', 'material_modifier'),
                   '선택하신 {genre_label} 장르에서 {material_modifier} 책을 골랐어요.',
                   '선택하신 {genre_label} 장르에서 {material_modifier} 책을 골랐어요.',
                   'verified_positive_match', 'show'),
    ReasonTemplate('R06A', 'SM', 'A', ('material_modifier', 'story_modifier'),
                   '{story_modifier} 작품이라 추천했어요.',
                   '{story_modifier} 작품이에요. {material_modifier} 책이기도 해요.',
                   'verified_positive_match', 'show'),
    ReasonTemplate('R06B', 'SM', 'B', ('material_modifier', 'story_modifier'),
                   '{material_modifier} 작품이라 추천했어요.',
                   '{material_modifier} 작품이에요. {story_modifier} 책이기도 해요.',
                   'verified_positive_match', 'show'),
    # R07: 카드 = R04 새 문장 / 상세 = R04 새 문장 + 소재 한 문장
    ReasonTemplate('R07A', 'GSM', 'A', ('genre_label', 'material_modifier', 'story_modifier'),
                   '선택하신 {genre_label} 장르에서 {story_modifier} 책을 골랐어요.',
                   '선택하신 {genre_label} 장르에서 {story_modifier} 책을 골랐어요. {material_modifier} 책이기도 해요.',
                   'verified_positive_match', 'show'),
    ReasonTemplate('R07B', 'GSM', 'B', ('genre_label', 'material_modifier', 'story_modifier'),
                   '선택하신 {genre_label} 장르에서 {story_modifier} 책을 골랐어요.',
                   '선택하신 {genre_label} 장르에서 {story_modifier} 책을 골랐어요. {material_modifier} 책이기도 해요.',
                   'verified_positive_match', 'show'),
    ReasonTemplate('R08', 'PARTIAL', 'A', ('verified_modifier',),
                   '요청하신 취향 중 일부에 맞는 작품이에요.',
                   '요청하신 취향 중 일부에 맞는 작품이에요. {verified_modifier} 작품이라 추천했어요.',
                   'partial_match_with_verified_feature', 'show'),
    ReasonTemplate('R09', 'SEMANTIC', 'A', (),
                   '입력하신 내용과 책 소개가 관련 있는 작품으로 찾았어요.',
                   '입력하신 내용과 책 소개가 관련 있는 작품으로 찾았어요.',
                   'semantic_match_with_accepted_relevance_no_verified_feature', 'show'),
    ReasonTemplate('R10', 'NONE', 'A', (),
                   '',
                   '',
                   'no_verified_feature_or_valid_semantic_basis', 'hide'),
    ReasonTemplate('R11', 'SIMILAR', 'A', ('selected_button_label',),
                   '선택하신 ‘{selected_button_label}’ 취향과 관련이 있을 것으로 보이는 작품이에요.',
                   '선택하신 ‘{selected_button_label}’ 취향과 관련이 있을 것으로 보이는 작품이에요.',
                   'explicit_selected_button_tag_overlap_with_book_similar_and_no_verified_story_or_material_match', 'show'),
    # PM 12/02 새 틀: 진짜 AI 가 고른 취향으로 찾은 책인데 태그 근거가 없을 때 (책 내용은 단정하지 않음)
    ReasonTemplate('R12', 'TASTE', 'A', (),
                   '선택하신 취향을 고려하여 추천한 작품이에요.',
                   '선택하신 취향을 고려하여 추천한 작품이에요.',
                   'ai_recommendation_with_selected_buttons_and_no_tag_evidence', 'show'),
)

# PM 12/02 채팅으로 원본 CSV v1.1 과 달라진 틀 (원본 대조 테스트가 이 목록만 빼고 한 글자 대조, R12 는 원본에 없음)
PM_1202_CHANGED = frozenset({"R01A", "R01B", "R04A", "R04B", "R05A", "R05B", "R07A", "R07B"})
PM_1202_ADDED = frozenset({"R12"})

# 찾기용
EXPRESSIONS_BY_TAG: dict[str, TagExpression] = {e.tag_id: e for e in TAG_EXPRESSIONS}
TEMPLATES_BY_ID: dict[str, ReasonTemplate] = {t.template_id: t for t in REASON_TEMPLATES}

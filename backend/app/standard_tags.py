"""표준 태그 200개 (L8 2단계, 작업지시서 0-4)

PM 태그 사전 v4(C:\\dev\\v4\\읽어볼래_표준태그_200.csv, 11/30 13:50)를 코드 상수로 옮겼다.
  - 원본 CSV 는 저장소에 넣지 않는다. tests/test_survey_v4.py 가 이 상수와 원본이 같은지 확인한다
    (원본이 없으면 그 테스트만 건너뜀)
  - 이번 쓰임: 화면에 보이지 않음. **Mock 취향 모델의 단어 사전**으로만 쓴다
    (버튼을 고르면 그 버튼의 태그 단어로 책 제목 · 소개 · 키워드를 찾음. L6 cue_terms 자리)
  - 진짜 AI 는 같은 button_id 를 받고, 태그를 어떻게 쓸지는 AI 쪽이 정한다
  - 책마다 붙은 실제 태그(book_standard_tags)와 해시태그 표시는 L9

칸 (원본 CSV 칸 → 여기)
  tag_id → id / button_id → button_id / canonical_tag → canonical
  query_aliases_pipe → query_aliases ("|"로 나눈 목록) / book_aliases_pipe → book_aliases
  display_hashtag 는 모든 줄이 "#" + canonical_tag 라서 따로 두지 않고 hashtag 로 만든다 (테스트로 확인)
순서 = 원본 CSV 줄 순서 (= 버튼 순서, 버튼 안에서는 버튼의 tag_ids 순서)
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class StandardTag:
    """표준 태그 하나

    canonical: 대표 이름 / query_aliases: 사용자가 쓸 법한 다른 말 / book_aliases: 책 소개에 나올 법한 다른 말
    """
    id: str
    button_id: str
    canonical: str
    query_aliases: tuple[str, ...]
    book_aliases: tuple[str, ...]

    @property
    def hashtag(self) -> str:
        """화면용 해시태그 (L9에서 씀). 원본 display_hashtag 와 같다"""
        return f"#{self.canonical}"

    def words(self) -> tuple[str, ...]:
        """이 태그로 찾을 단어: 대표 이름 + 다른 말들 (중복 제거, 순서 유지)"""
        return tuple(dict.fromkeys((self.canonical, *self.query_aliases, *self.book_aliases)))


STANDARD_TAGS: tuple[StandardTag, ...] = (
    # GB01 로맨스
    StandardTag('G001', 'GB01', '로맨스 판타지', ('로판', '로맨스판타지'), ('로맨스판타지',)),
    StandardTag('G002', 'GB01', '로맨틱 코미디', ('로코', '로맨틱코미디'), ('로맨틱코미디',)),
    # GB02 추리·스릴러
    StandardTag('G003', 'GB02', '미스터리', ('미스테리', 'mystery'), ('미스테리',)),
    StandardTag('G004', 'GB02', '본격 추리', ('본격미스터리', '본격 추리소설'), ()),
    StandardTag('G005', 'GB02', '사회파 추리', ('사회파 미스터리', '사회파 추리소설'), ()),
    StandardTag('G006', 'GB02', '심리 스릴러', ('심리스릴러',), ()),
    StandardTag('G007', 'GB02', '범죄 스릴러', ('범죄스릴러',), ()),
    # GB03 판타지·SF
    StandardTag('G008', 'GB03', '현대 판타지', ('현판', '현대판타지'), ()),
    StandardTag('G009', 'GB03', '무협', ('무협물', '무협소설'), ()),
    StandardTag('G010', 'GB03', 'SF', ('공상과학', '사이언스 픽션', 'science fiction'), ('공상과학', '사이언스 픽션', 'science fiction')),
    StandardTag('G011', 'GB03', '마술적 사실주의', ('마술적 리얼리즘', '매직 리얼리즘'), ('마술적 리얼리즘',)),
    # GB04 역사·시대물
    StandardTag('G012', 'GB04', '역사소설', ('역사물', '역사 소설'), ()),
    StandardTag('G013', 'GB04', '궁중물', ('궁정물', '궁중 로맨스'), ()),
    StandardTag('G014', 'GB04', '대체역사', ('가상 역사', '대체 역사'), ('가상 역사',)),
    # GB05 일반 문학
    StandardTag('G015', 'GB05', '고전소설', ('고전 소설',), ()),
    StandardTag('G016', 'GB05', '단편소설', ('단편 소설', '단편집'), ()),
    StandardTag('G017', 'GB05', '세계 명작', ('세계명작',), ()),
    StandardTag('G018', 'GB05', '퀴어 문학', ('퀴어문학', '성소수자 문학'), ()),
    StandardTag('G019', 'GB05', '블랙 코미디', ('블랙코미디', '블랙유머'), ()),
    # GB06 에세이
    StandardTag('G020', 'GB06', '여행 에세이', ('여행에세이', '여행 수필'), ('여행 수필',)),
    StandardTag('G021', 'GB06', '감성 에세이', ('감성에세이',), ()),
    # GB07 기타 문학 형식
    StandardTag('G022', 'GB07', '시집', ('시 모음', '시선집'), ()),
    StandardTag('G023', 'GB07', '그래픽노블', ('그래픽 노블',), ()),
    StandardTag('G024', 'GB07', '그림책', ('그림 책',), ()),
    # SB01 성장·인생
    StandardTag('S001', 'SB01', '성장', ('성장물', '성장하는', '성장 이야기'), ()),
    StandardTag('S002', 'SB01', '자아 탐색', ('자아탐색', '나를 찾아가는'), ('자아탐색',)),
    StandardTag('S003', 'SB01', '치유', ('상처를 치유', '마음의 치유', '회복하는'), ()),
    StandardTag('S004', 'SB01', '방황', ('방황하는',), ()),
    StandardTag('S005', 'SB01', '도전', ('도전하는',), ()),
    StandardTag('S006', 'SB01', '실패', ('실패한',), ()),
    StandardTag('S007', 'SB01', '삶의 성찰', ('삶을 돌아보', '인생을 돌아보'), ('삶을 돌아보', '인생을 돌아보')),
    StandardTag('S008', 'SB01', '독립', ('홀로서기',), ()),
    StandardTag('S009', 'SB01', '애도', ('애도하는',), ()),
    # SB02 사랑·연애
    StandardTag('S010', 'SB02', '첫사랑', ('첫 사랑',), ()),
    StandardTag('S011', 'SB02', '짝사랑', ('짝 사랑', '짝사랑하는'), ()),
    StandardTag('S012', 'SB02', '재회', ('다시 만나는',), ()),
    StandardTag('S013', 'SB02', '이별', ('헤어짐', '헤어지는'), ()),
    StandardTag('S014', 'SB02', '삼각관계', ('삼각 관계',), ()),
    StandardTag('S015', 'SB02', '연애', ('연애물',), ()),
    StandardTag('S016', 'SB02', '결혼', ('결혼생활',), ()),
    StandardTag('S017', 'SB02', '이혼', ('이혼한',), ()),
    StandardTag('S018', 'SB02', '불륜', ('외도',), ()),
    StandardTag('S019', 'SB02', '운명적 사랑', ('운명적인 사랑',), ()),
    StandardTag('S020', 'SB02', '사내연애', ('사내 연애', '직장 로맨스'), ()),
    StandardTag('S021', 'SB02', '오해', ('오해하는',), ()),
    StandardTag('S022', 'SB02', '고백', ('고백하는',), ()),
    # SB03 관계·갈등
    StandardTag('S023', 'SB03', '용서', ('용서하는',), ()),
    StandardTag('S024', 'SB03', '화해', ('화해하는',), ()),
    StandardTag('S025', 'SB03', '배신', ('배신당한',), ()),
    # SB04 사건·범죄
    StandardTag('S026', 'SB04', '반전', ('대반전', '반전 결말', '예상 못한 결말', '예상치 못한 결말'), ('대반전',)),
    StandardTag('S027', 'SB04', '복수', ('복수물', '복수극'), ('복수극', '복수물')),
    StandardTag('S028', 'SB04', '살인사건', ('살인 사건',), ('살인 사건',)),
    StandardTag('S029', 'SB04', '연쇄살인', ('연쇄 살인',), ('연쇄 살인',)),
    StandardTag('S030', 'SB04', '실종', ('실종사건',), ()),
    StandardTag('S031', 'SB04', '납치', ('납치사건',), ()),
    StandardTag('S032', 'SB04', '감금', ('갇혀 있는',), ()),
    StandardTag('S033', 'SB04', '수사', ('수사물', '수사하는'), ()),
    StandardTag('S034', 'SB04', '첩보', ('첩보물', '스파이물'), ()),
    StandardTag('S035', 'SB04', '음모', ('음모론',), ()),
    StandardTag('S036', 'SB04', '추적', ('추적하는',), ()),
    StandardTag('S037', 'SB04', '생존', ('생존물', '서바이벌'), ('생존물', '서바이벌')),
    StandardTag('S038', 'SB04', '권선징악', ('선이 악을 이기는',), ()),
    # SB05 판타지·모험
    StandardTag('S039', 'SB05', '시간여행', ('시간 여행', '타임슬립', '타임머신'), ('시간 여행', '타임머신', '타임슬립')),
    StandardTag('S040', 'SB05', '회귀', ('회귀물', '과거로 돌아가 다시'), ('회귀물',)),
    StandardTag('S041', 'SB05', '환생', ('환생물', '다시 태어나는'), ('환생물',)),
    StandardTag('S042', 'SB05', '우주여행', ('우주 여행', '우주 탐험'), ('우주 여행', '우주 탐험')),
    StandardTag('S043', 'SB05', '모험', ('모험물', '모험담'), ()),
    # SB06 경험·실화
    StandardTag('S044', 'SB06', '여행', ('여행기',), ()),
    StandardTag('S045', 'SB06', '실화', ('실화소설', '실화를 바탕', '실제 사건을 바탕'), ('실화소설', '실화를 바탕')),
    # SB07 따뜻하고 편안한 분위기
    StandardTag('S046', 'SB07', '힐링', ('힐링물', '마음이 편안해지는'), ('힐링물',)),
    StandardTag('S047', 'SB07', '위로', ('위로받', '위로를 받고', '위로해'), ()),
    StandardTag('S048', 'SB07', '따뜻함', ('따뜻한', '따뜻하다', '따스한'), ('따뜻한', '따뜻하게', '따스한')),
    StandardTag('S049', 'SB07', '감동', ('감동적인', '감동을 주는', '가슴 뭉클'), ('감동적인', '가슴 뭉클')),
    StandardTag('S050', 'SB07', '공감', ('공감되는', '공감할'), ()),
    StandardTag('S051', 'SB07', '잔잔함', ('잔잔한', '잔잔하다'), ('잔잔한',)),
    # SB08 즐겁고 설레는 분위기
    StandardTag('S052', 'SB08', '유쾌함', ('유쾌한', '유쾌하다'), ('유쾌한',)),
    StandardTag('S053', 'SB08', '유머', ('유머러스', '웃기는'), ()),
    StandardTag('S054', 'SB08', '설렘', ('설레는', '설레다'), ('설레는',)),
    StandardTag('S055', 'SB08', '애틋함', ('애틋한', '애틋하다'), ('애틋한',)),
    # SB09 슬프고 감성적인 분위기
    StandardTag('S056', 'SB09', '여운', ('여운이 남는', '여운이 긴'), ()),
    StandardTag('S057', 'SB09', '슬픔', ('슬픈', '슬프다'), ('슬픈',)),
    StandardTag('S058', 'SB09', '먹먹함', ('먹먹한', '먹먹하다'), ('먹먹한',)),
    StandardTag('S059', 'SB09', '서정성', ('서정적', '서정적인'), ('서정적',)),
    # SB10 긴장감 있고 어두운 분위기
    StandardTag('S060', 'SB10', '긴장감', ('긴장되는', '손에 땀을 쥐', '긴장감 넘치는'), ('긴장감 넘치는',)),
    StandardTag('S061', 'SB10', '몰입감', ('몰입되는', '몰입도 높은'), ()),
    StandardTag('S062', 'SB10', '공포', ('호러', 'horror', '무서운', '오싹한'), ('호러', '오싹한')),
    StandardTag('S063', 'SB10', '기괴함', ('기괴한', '기괴하다'), ('기괴한',)),
    StandardTag('S064', 'SB10', '몽환', ('몽환적', '몽환적인'), ('몽환적',)),
    StandardTag('S065', 'SB10', '서스펜스', ('suspense',), ()),
    # SB11 비판적 이야기
    StandardTag('S066', 'SB11', '풍자', ('풍자적', '풍자하는'), ()),
    # MB01 사랑·연애
    StandardTag('M001', 'MB01', '사랑', ('사랑하는',), ()),
    StandardTag('M002', 'MB01', '소꿉친구', ('소꿉 친구',), ()),
    StandardTag('M003', 'MB01', '헌신', ('헌신적인',), ()),
    StandardTag('M004', 'MB01', '집착', ('집착하는',), ()),
    StandardTag('M005', 'MB01', '순정', ('순정물',), ()),
    StandardTag('M006', 'MB01', '질투', ('질투하는',), ()),
    # MB02 가족·인간관계
    StandardTag('M007', 'MB02', '우정', ('친구와의 우정', '친구 사이의 우정'), ()),
    StandardTag('M008', 'MB02', '가족', ('가족 이야기',), ()),
    StandardTag('M009', 'MB02', '가족애', ('가족 사랑', '가족 간의 사랑'), ()),
    StandardTag('M010', 'MB02', '부모 자식', ('부모와 자식', '부모와 자녀'), ()),
    StandardTag('M011', 'MB02', '형제자매', ('형제 자매', '형제와 자매'), ()),
    StandardTag('M012', 'MB02', '모녀관계', ('모녀 관계', '엄마와 딸'), ()),
    StandardTag('M013', 'MB02', '세대갈등', ('세대 갈등',), ()),
    StandardTag('M014', 'MB02', '한부모가족', ('한부모 가족', '한부모 가정'), ()),
    StandardTag('M015', 'MB02', '입양', ('입양아',), ()),
    StandardTag('M016', 'MB02', '육아', ('아이 키우기',), ()),
    StandardTag('M017', 'MB02', '가정폭력', ('가정 폭력',), ()),
    StandardTag('M018', 'MB02', '학교폭력', ('학교 폭력', '학폭'), ('학교 폭력',)),
    StandardTag('M019', 'MB02', '따돌림', ('왕따', '집단 따돌림'), ('왕따',)),
    StandardTag('M020', 'MB02', '인간관계', ('인간 관계',), ()),
    StandardTag('M021', 'MB02', '이웃', ('이웃사람',), ()),
    StandardTag('M022', 'MB02', '연대', ('연대하는',), ()),
    StandardTag('M023', 'MB02', '신뢰', ('신뢰하는',), ()),
    # MB03 자아·심리
    StandardTag('M024', 'MB03', '정체성', ('자기 정체성',), ()),
    StandardTag('M025', 'MB03', '자존감', ('자기 존중',), ('자기 존중',)),
    StandardTag('M026', 'MB03', '청춘', ('청춘물',), ()),
    StandardTag('M027', 'MB03', '꿈', ('꿈을 꾸는',), ()),
    StandardTag('M028', 'MB03', '죽음', ('죽음을 맞이',), ()),
    StandardTag('M029', 'MB03', '용기', ('용기를 내는',), ()),
    StandardTag('M030', 'MB03', '희망', ('희망적인',), ()),
    StandardTag('M031', 'MB03', '고독', ('외로움', '외로운'), ('외로움',)),
    StandardTag('M032', 'MB03', '불안', ('불안한',), ()),
    StandardTag('M033', 'MB03', '우울', ('우울한', '우울감'), ()),
    StandardTag('M034', 'MB03', '번아웃', ('번 아웃', 'burnout', '소진 증후군'), ('번 아웃', 'burnout')),
    StandardTag('M035', 'MB03', '트라우마', ('외상 후 스트레스', 'trauma'), ()),
    StandardTag('M036', 'MB03', '상실', ('상실감',), ()),
    # MB04 일상·취미·생활
    StandardTag('M037', 'MB04', '일상', ('일상물',), ()),
    StandardTag('M038', 'MB04', '소확행', ('소소하지만 확실한 행복',), ()),
    StandardTag('M039', 'MB04', '행복', ('행복한',), ()),
    StandardTag('M040', 'MB04', '취업', ('취업준비', '취준'), ()),
    StandardTag('M041', 'MB04', '직장생활', ('직장 생활', '회사 생활', '회사생활'), ('직장 생활', '회사 생활')),
    StandardTag('M042', 'MB04', '퇴사', ('회사를 그만두',), ()),
    StandardTag('M043', 'MB04', '책방', ('서점',), ('서점',)),
    StandardTag('M044', 'MB04', '도서관', ('library',), ()),
    StandardTag('M045', 'MB04', '독서', ('책 읽기',), ()),
    StandardTag('M046', 'MB04', '글쓰기', ('글 쓰기',), ()),
    StandardTag('M047', 'MB04', '요리', ('음식 만들기',), ()),
    StandardTag('M048', 'MB04', '커피', ('coffee',), ()),
    StandardTag('M049', 'MB04', '반려동물', ('반려 동물', '애완동물'), ('반려 동물',)),
    StandardTag('M050', 'MB04', '고양이', ('냥이', '길고양이'), ('길고양이',)),
    StandardTag('M051', 'MB04', '강아지', ('반려견',), ('반려견',)),
    StandardTag('M052', 'MB04', '자연', ('자연 속',), ()),
    StandardTag('M053', 'MB04', '시골생활', ('시골 생활', '귀촌'), ()),
    # MB05 추리·범죄 소재
    StandardTag('M054', 'MB05', '비밀', ('숨겨진 비밀',), ()),
    StandardTag('M055', 'MB05', '밀실', ('밀실 사건',), ()),
    StandardTag('M056', 'MB05', '탐정', ('탐정물',), ()),
    StandardTag('M057', 'MB05', '형사', ('형사물',), ()),
    StandardTag('M058', 'MB05', '범죄', ('범죄물',), ()),
    StandardTag('M059', 'MB05', '사이코패스', ('싸이코패스', 'psychopath'), ()),
    # MB06 판타지·초자연적 존재
    StandardTag('M060', 'MB06', '마법', ('마법물',), ()),
    StandardTag('M061', 'MB06', '초능력', ('이능력', '초능력자'), ()),
    StandardTag('M062', 'MB06', '마법사', ('마술사',), ()),
    StandardTag('M063', 'MB06', '헌터', ('헌터물',), ()),
    StandardTag('M064', 'MB06', '흡혈귀', ('뱀파이어', 'vampire'), ('뱀파이어',)),
    StandardTag('M065', 'MB06', '오컬트', ('occult',), ()),
    StandardTag('M066', 'MB06', '마왕', ('마왕물',), ()),
    StandardTag('M067', 'MB06', '드래곤', ('dragon',), ()),
    StandardTag('M068', 'MB06', '요괴', ('요괴물',), ()),
    StandardTag('M069', 'MB06', '귀신', ('유령',), ('유령',)),
    StandardTag('M070', 'MB06', '좀비', ('zombie', '좀비물'), ()),
    # MB07 과학·미래사회
    StandardTag('M071', 'MB07', '외계인', ('외계 생명체',), ()),
    StandardTag('M072', 'MB07', '인공지능', ('AI', 'artificial intelligence'), ('AI', 'artificial intelligence')),
    StandardTag('M073', 'MB07', '로봇', ('robot',), ()),
    StandardTag('M074', 'MB07', '디스토피아', ('dystopia', '암울한 미래'), ()),
    StandardTag('M075', 'MB07', '아포칼립스', ('apocalypse', '포스트 아포칼립스'), ()),
    StandardTag('M076', 'MB07', '가상현실', ('가상 현실', 'VR'), ('가상 현실',)),
    # MB08 사회문제·가치관
    StandardTag('M077', 'MB08', '사회비판', ('사회 비판', '사회적 비판'), ()),
    StandardTag('M078', 'MB08', '페미니즘', ('feminism',), ()),
    StandardTag('M079', 'MB08', '여성 서사', ('여성서사',), ()),
    StandardTag('M080', 'MB08', '차별', ('차별받는',), ()),
    StandardTag('M081', 'MB08', '불평등', ('사회적 불평등',), ()),
    StandardTag('M082', 'MB08', '빈곤', ('가난',), ()),
    StandardTag('M083', 'MB08', '노동', ('노동자',), ()),
    StandardTag('M084', 'MB08', '빈부격차', ('빈부 격차',), ()),
    StandardTag('M085', 'MB08', '인권', ('인간의 권리',), ()),
    StandardTag('M086', 'MB08', '장애', ('장애인',), ()),
    StandardTag('M087', 'MB08', '이주', ('이주민',), ()),
    StandardTag('M088', 'MB08', '난민', ('난민 이야기',), ()),
    StandardTag('M089', 'MB08', '환경문제', ('환경 문제', '환경오염'), ('환경 문제', '환경오염')),
    StandardTag('M090', 'MB08', '기후위기', ('기후 위기', '기후변화', '기후 변화', '기후 재난'), ('기후 위기', '기후변화', '기후 변화', '기후 재난')),
    # MB09 역사·시대적 배경
    StandardTag('M091', 'MB09', '전쟁', ('전쟁물',), ()),
    StandardTag('M092', 'MB09', '일제강점기', ('일제 강점기', '일제시대'), ()),
    StandardTag('M093', 'MB09', '한국전쟁', ('한국 전쟁', '6·25 전쟁', '6.25 전쟁', '육이오'), ('한국 전쟁', '6·25전쟁', '6.25 전쟁')),
    StandardTag('M094', 'MB09', '분단', ('남북 분단',), ()),
    StandardTag('M095', 'MB09', '혁명', ('혁명기',), ()),
    StandardTag('M096', 'MB09', '조선시대', ('조선 시대',), ()),
    # MB10 공간·생활 배경
    StandardTag('M097', 'MB10', '도시', ('도시 생활',), ()),
    StandardTag('M098', 'MB10', '학교생활', ('학교 생활', '학원물'), ()),
    StandardTag('M099', 'MB10', '무인도', ('무인도 생활',), ()),
    StandardTag('M100', 'MB10', '고향', ('고향 마을',), ()),
    # MB11 인물·직업
    StandardTag('M101', 'MB11', '대학생', ('대학 생활', '캠퍼스물'), ()),
    StandardTag('M102', 'MB11', '직장인', ('회사원',), ()),
    StandardTag('M103', 'MB11', '재벌', ('재벌물',), ()),
    StandardTag('M104', 'MB11', '아이돌', ('아이돌물',), ()),
    StandardTag('M105', 'MB11', '영웅', ('히어로',), ()),
    StandardTag('M106', 'MB11', '악당', ('빌런',), ()),
    # MB12 기타 관심 소재
    StandardTag('M107', 'MB12', '스포츠', ('스포츠물',), ()),
    StandardTag('M108', 'MB12', '게임', ('게임물',), ()),
    StandardTag('M109', 'MB12', '신화', ('신화 이야기',), ()),
    StandardTag('M110', 'MB12', '전설', ('전설 이야기',), ()),
)

# 태그 ID → 태그
TAGS_BY_ID: dict[str, StandardTag] = {t.id: t for t in STANDARD_TAGS}

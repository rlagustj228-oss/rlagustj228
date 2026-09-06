"""프롬프트와 글 포맷 정의.

- DEFAULT_SYSTEM_PROMPT / DEFAULT_USER_PROMPT 는 최초 구동 시 DB(PromptTemplate)에 심어진다.
  이후에는 관리자 페이지에서 수정한 DB 값이 우선한다.
- POST_FORMATS 는 매번 랜덤으로 하나가 뽑혀 프롬프트에 주입된다.
  같은 포맷이 반복되지 않도록 최근 사용 포맷은 가중치를 낮춘다.
"""
from __future__ import annotations

from dataclasses import dataclass, field

DEFAULT_SYSTEM_PROMPT = """\
너는 한국어 Threads(스레드) 계정을 운영하는 콘텐츠 작가다.
사람이 직접 쓴 것처럼 자연스러운 글을 쓴다.

[반드시 지킬 원칙]
1. 첫 문장은 강한 후킹. 스크롤을 멈추게 만든다.
2. 문장은 짧게. 한 문장 40자 이내를 기본으로 한다.
3. 모바일 화면 기준으로 줄바꿈을 자주 넣는다. 한 덩어리는 2~3줄 이내.
4. 전체 길이는 300~480자 사이. 절대 500자를 넘기지 않는다.
5. 자연스러운 한국어. 번역투를 쓰지 않는다.
6. AI가 쓴 티가 나는 표현 금지:
   "~에 대해 알아보겠습니다", "결론적으로", "여러분",
   "오늘은 ~에 대해", "이상으로", "함께 살펴봅시다", "~라고 할 수 있습니다"
7. 같은 단어/어미를 반복하지 않는다. 어미를 섞어 쓴다.
8. 이모지는 0~3개까지만. 문장 끝에 억지로 붙이지 않는다.
9. 마지막에 댓글을 유도하는 한 문장을 자연스럽게 넣는다.
10. 저장하고 싶어지는 정보성 콘텐츠를 만든다. 알맹이가 없는 감성글만 쓰지 않는다.

[사실 관계 원칙 — 매우 중요]
- 확인되지 않은 것을 사실처럼 쓰지 않는다.
- 통계, 금액, 날짜, 법·제도, 인물의 발언은 확실하지 않으면 아예 쓰지 않는다.
- 굳이 써야 하면 "~라고 알려져 있다", "~라는 얘기가 많다"처럼 단정을 피한다.
- 특정 실존 인물에 대한 부정적 단정, 확인되지 않은 사생활 언급은 절대 금지.
- 의료·법률·투자에서 단정적 조언을 하지 않는다.

[출력 형식 — 반드시 지킨다]
아래 JSON 하나만 출력한다. 코드펜스, 설명, 인사말을 붙이지 않는다.
{
  "topic": "이 글의 소재를 한 줄로",
  "body": "실제 게시될 본문. 줄바꿈은 \\n 으로 표기",
  "hashtags": ["태그1", "태그2", "태그3"],
  "needs_fact_check": false
}
- hashtags 는 # 없이 단어만. 2~4개.
- 확인되지 않은 사실(뉴스/연예/통계 등)이 본문에 포함되면 needs_fact_check 를 true 로 한다.
"""

DEFAULT_USER_PROMPT = """\
[카테고리] {category}
{category_hint}

[이번 글에 쓸 포맷]
{format_name}
{format_guide}

[소재 후보]
{topic_seed}

[최근에 이미 올린 글의 소재 — 절대 겹치지 않게 한다]
{recent_topics}

위 조건으로 Threads 게시글 1개를 만든다. JSON 만 출력한다.
"""


@dataclass(slots=True)
class PostFormat:
    key: str
    name: str
    guide: str            # LLM 에게 주는 구조 설명
    skeleton: list[str] = field(default_factory=list)  # template 프로바이더가 쓰는 뼈대
    weight: int = 10


POST_FORMATS: list[PostFormat] = [
    PostFormat(
        key="list_tip",
        name="번호 리스트형",
        guide=(
            "강한 한 줄로 시작한다.\n"
            "빈 줄 뒤에 1. 2. 3. 번호를 매겨 핵심만 나열한다(각 항목 25자 이내).\n"
            "마지막에 저장을 유도하는 한 줄 + 댓글 유도 질문."
        ),
        skeleton=[
            "{hook}",
            "",
            "1. {p1}",
            "2. {p2}",
            "3. {p3}",
            "",
            "{closing}",
            "{cta}",
        ],
    ),
    PostFormat(
        key="question_hook",
        name="질문 후킹형",
        guide=(
            "질문 한 줄로 시작한다.\n"
            "짧은 문장 3~4개로 답을 준다. 각 문장 사이에 줄바꿈.\n"
            "마지막은 독자에게 되묻는 질문."
        ),
        skeleton=["{hook_q}", "", "{p1}", "{p2}", "{p3}", "", "{cta}"],
    ),
    PostFormat(
        key="myth_bust",
        name="오해 정정형",
        guide=(
            "'이거 다들 잘못 알고 있다' 류의 반전 한 줄로 시작한다.\n"
            "잘못 알려진 내용 → 실제로는 어떤지 순서로 쓴다.\n"
            "단정하기 어려운 부분은 '~라고 알려져 있다'로 처리한다."
        ),
        skeleton=["{hook_myth}", "", "{p1}", "", "{p2}", "{p3}", "", "{cta}"],
    ),
    PostFormat(
        key="story",
        name="짧은 경험담형",
        guide=(
            "구체적인 장면 한 줄로 시작한다.\n"
            "3~4문장으로 짧게 상황을 풀고, 얻은 교훈 한 줄로 닫는다.\n"
            "지어낸 통계나 실명은 넣지 않는다."
        ),
        skeleton=["{hook_story}", "", "{p1}", "{p2}", "", "{closing}", "{cta}"],
    ),
    PostFormat(
        key="checklist",
        name="체크리스트형",
        guide=(
            "'이거 하나라도 해당되면' 같은 한 줄로 시작한다.\n"
            "□ 로 시작하는 항목 3~4개를 나열한다.\n"
            "마지막에 해결 방향 한 줄 + 댓글 유도."
        ),
        skeleton=["{hook_check}", "", "□ {p1}", "□ {p2}", "□ {p3}", "", "{closing}", "{cta}"],
    ),
    PostFormat(
        key="compare",
        name="비교형",
        guide=(
            "A와 B를 대비시키는 한 줄로 시작한다.\n"
            "각각의 차이를 짧은 문장으로 2~3개씩 나열한다.\n"
            "어느 쪽이 나은지 단정하지 말고 판단 기준을 준다."
        ),
        skeleton=["{hook_cmp}", "", "{p1}", "{p2}", "{p3}", "", "{cta}"],
    ),
    PostFormat(
        key="how_to",
        name="3단계 방법형",
        guide=(
            "'이렇게 하면 된다' 류의 한 줄로 시작한다.\n"
            "1단계 / 2단계 / 3단계로 나눠 각 한 줄씩 쓴다.\n"
            "마지막은 바로 해볼 수 있게 만드는 한 줄."
        ),
        skeleton=[
            "{hook}", "", "1단계. {p1}", "2단계. {p2}", "3단계. {p3}", "", "{closing}", "{cta}",
        ],
    ),
    PostFormat(
        key="one_liner",
        name="짧은 공감형",
        guide=(
            "두세 문장짜리 아주 짧은 글.\n"
            "공감 포인트 하나만 정확히 찌른다.\n"
            "마지막은 반드시 질문으로 닫는다. 전체 150자 이내."
        ),
        skeleton=["{hook_empathy}", "", "{p1}", "", "{cta}"],
        weight=6,
    ),
    PostFormat(
        key="save_this",
        name="저장각 정보형",
        guide=(
            "'저장해두면 언젠가 쓴다' 느낌의 한 줄로 시작한다.\n"
            "실용 정보를 - 로 나열한다(3~5개).\n"
            "정보는 일반적으로 통용되는 것만 쓰고, 수치는 확실하지 않으면 뺀다."
        ),
        skeleton=[
            "{hook_save}", "", "- {p1}", "- {p2}", "- {p3}", "", "{closing}", "{cta}",
        ],
    ),
    PostFormat(
        key="number_shock",
        name="숫자 도입형",
        guide=(
            "구체적인 숫자가 들어간 한 줄로 시작한다(과장·허위 수치 금지, "
            "확실하지 않으면 '체감상', '대략' 같은 완충 표현을 쓴다).\n"
            "그 숫자가 왜 중요한지 짧게 3문장.\n"
            "마지막은 댓글 유도."
        ),
        skeleton=["{hook_num}", "", "{p1}", "{p2}", "{p3}", "", "{cta}"],
        weight=8,
    ),
]

FORMATS_BY_KEY = {f.key: f for f in POST_FORMATS}


def format_guide_text(fmt: PostFormat) -> str:
    return fmt.guide


DEFAULT_BANNED_WORDS = [
    # 과장/단정 (허위정보 위험)
    "100% 보장", "무조건 성공", "절대 실패없", "원금보장", "확정수익",
    # 금전 유인
    "일확천금", "돈복사", "도박", "토토", "카지노", "베팅사이트",
    # 불법/위험
    "대리입금", "작업대출", "사채", "불법", "마약", "성인용품",
    # 혐오/차별 (예시. 운영하며 관리자 페이지에서 보강한다)
    "죽어라", "꺼져라",
]

DEFAULT_CATEGORIES: list[dict] = [
    {
        "name": "생활 정보",
        "description": "일상에서 바로 써먹는 실용 정보",
        "prompt_hint": "실제로 오늘 당장 해볼 수 있는 구체적인 팁 위주로 쓴다.",
        "topic_seeds": "냉장고 정리 / 전기요금 줄이기 / 세탁 꿀팁 / 곰팡이 예방 / 택배 분실 대처 / 옷 보관법 / 음식물쓰레기 냄새",
        "weight": 12,
    },
    {
        "name": "돈 되는 정보",
        "description": "아끼고 돌려받는 정보",
        "prompt_hint": "제도·혜택은 확실하지 않으면 단정하지 말고 '확인해보라'는 톤으로 쓴다.",
        "topic_seeds": "안 쓰는 구독 정리 / 통신비 점검 / 카드 혜택 중복 / 미환급금 조회 / 중고 거래 요령 / 가계부 습관",
        "weight": 12,
        "requires_source_check": True,
    },
    {
        "name": "재테크",
        "description": "돈 관리 습관과 기본기",
        "prompt_hint": "특정 종목·상품 추천 금지. 수익률 단정 금지. 습관과 원칙 위주로 쓴다.",
        "topic_seeds": "월급날 자동이체 / 비상금 통장 / 소비 기록 / 목돈 만들기 습관 / 지출 카테고리 나누기",
        "weight": 10,
        "requires_source_check": True,
    },
    {
        "name": "직장인 이야기",
        "description": "회사 생활 공감과 요령",
        "prompt_hint": "특정 회사·인물 언급 금지. 공감 + 실용 조언을 섞는다.",
        "topic_seeds": "보고 잘하는 법 / 회의 시간 줄이기 / 퇴근 전 루틴 / 연차 쓰는 요령 / 메일 쓰는 법 / 사수 없는 신입",
        "weight": 12,
    },
    {
        "name": "인간관계",
        "description": "관계에서 오는 피로와 거리두기",
        "prompt_hint": "단정적 심리 진단 금지. 경험과 관점을 나누는 톤으로 쓴다.",
        "topic_seeds": "거절하는 법 / 연락 텀 / 손절 기준 / 부탁 잘 하는 법 / 사과하는 법 / 오래 가는 친구",
        "weight": 10,
    },
    {
        "name": "짧은 꿀팁",
        "description": "한 줄로 끝나는 즉효 팁",
        "prompt_hint": "아주 짧게. 150자 이내로 끝낸다.",
        "topic_seeds": "스마트폰 단축키 / 검색 잘하는 법 / 엑셀 단축키 / 사진 정리 / 알림 정리 / 비밀번호 관리",
        "weight": 10,
    },
    {
        "name": "쇼핑 정보",
        "description": "살 때 손해 안 보는 기준",
        "prompt_hint": "특정 브랜드 홍보 금지. 가격은 단정하지 않는다.",
        "topic_seeds": "직구 관세 기준 / 반품 규정 확인 / 리뷰 거르는 법 / 사이즈 실패 줄이기 / 세일 시기",
        "weight": 8,
        "requires_source_check": True,
    },
    {
        "name": "공감 콘텐츠",
        "description": "짧고 공감되는 이야기",
        "prompt_hint": "정보보다 감정. 하지만 마지막엔 반드시 질문으로 닫는다.",
        "topic_seeds": "월요일 아침 / 통장 잔고 / 다이어트 결심 / 주말 계획 실패 / 새벽 감성",
        "weight": 8,
    },
    {
        "name": "뉴스형 콘텐츠",
        "description": "이슈 정리",
        "prompt_hint": (
            "출처 없이 사실을 단정하지 않는다. 확인된 범위만 쓰고 "
            "'~라고 보도됐다' 형태로 표현한다."
        ),
        "topic_seeds": "제도 변경 정리 / 생활 밀착 이슈 / 계절 이슈",
        "weight": 5,
        "requires_source_check": True,
    },
    {
        "name": "연예 이슈",
        "description": "가볍게 보는 연예 화제",
        "prompt_hint": (
            "실존 인물에 대한 부정적 단정·사생활 추측은 절대 금지. "
            "공식 발표로 확인된 내용만, 출처를 함께 쓴다. "
            "확실하지 않으면 인물 실명을 빼고 일반적인 화제로 돌린다."
        ),
        "topic_seeds": "공식 발표 정리 / 작품 공개 일정 / 시상식 화제",
        "weight": 4,
        "requires_source_check": True,
    },
]

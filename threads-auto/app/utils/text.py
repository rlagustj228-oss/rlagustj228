"""텍스트 정규화 / 유사도 계산. 외부 API 없이 동작하므로 비용이 0원이다."""
from __future__ import annotations

import hashlib
import math
import re
import unicodedata

_WS_RE = re.compile(r"\s+")
_HSPACE_RE = re.compile(r"[ \t\u00a0]+")
_URL_RE = re.compile(r"https?://\S+")
_HASHTAG_RE = re.compile(r"#([0-9A-Za-z가-힣_]+)")
_EMOJI_RE = re.compile(
    "[" "\U0001f300-\U0001faff" "\U00002600-\U000027bf" "\U0001f1e6-\U0001f1ff" "←-⇿"
    "⬀-⯿" "️" "]",
    flags=re.UNICODE,
)
_PUNCT_RE = re.compile(r"[^0-9A-Za-z가-힣\s]")


def normalize(text: str) -> str:
    """비교용 정규화: 유니코드 정규화 → URL/이모지/구두점 제거 → 공백 정리 → 소문자."""
    if not text:
        return ""
    t = unicodedata.normalize("NFKC", text)
    t = _URL_RE.sub(" ", t)
    t = _EMOJI_RE.sub(" ", t)
    t = _PUNCT_RE.sub(" ", t)
    t = _WS_RE.sub(" ", t)
    return t.strip().lower()


def count_emoji(text: str) -> int:
    return len(_EMOJI_RE.findall(text or ""))


def extract_hashtags(text: str) -> list[str]:
    return _HASHTAG_RE.findall(text or "")


def strip_hashtags(text: str) -> str:
    """해시태그만 걷어낸다. 줄바꿈은 반드시 보존한다(Threads 가독성의 핵심)."""
    out = _HASHTAG_RE.sub(" ", text or "")
    out = _HSPACE_RE.sub(" ", out)          # 가로 공백만 정리
    out = re.sub(r" *\n *", "\n", out)      # 줄 끝/앞 공백 제거
    out = re.sub(r"\n{3,}", "\n\n", out)     # 빈 줄 3개 이상은 2개로
    return out.strip()


def word_tokens(text: str) -> list[str]:
    n = normalize(text)
    return [w for w in n.split(" ") if w]


def char_ngrams(text: str, n: int = 3) -> list[str]:
    """한국어는 형태소 분석기 없이 문자 n-gram 이 가장 안정적이다."""
    s = normalize(text).replace(" ", "")
    if len(s) < n:
        return [s] if s else []
    return [s[i : i + n] for i in range(len(s) - n + 1)]


def features(text: str) -> list[str]:
    """유사도 계산에 쓰는 특징 집합(단어 + 문자 3-gram)."""
    return word_tokens(text) + char_ngrams(text, 3)


def jaccard(a: str, b: str) -> float:
    sa, sb = set(features(a)), set(features(b))
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def _hash64(token: str) -> int:
    return int.from_bytes(hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest(), "big")


def simhash(text: str, bits: int = 64) -> int:
    """SimHash. 문장 구조가 조금 바뀐 글도 가까운 값을 갖는다."""
    feats = features(text)
    if not feats:
        return 0
    vector = [0] * bits
    for f in feats:
        h = _hash64(f)
        for i in range(bits):
            vector[i] += 1 if (h >> i) & 1 else -1
    out = 0
    for i in range(bits):
        if vector[i] > 0:
            out |= 1 << i
    return out


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


def simhash_similarity(a: int, b: int, bits: int = 64) -> float:
    if a == 0 or b == 0:
        return 0.0
    return 1.0 - (hamming(a, b) / bits)


def hash_vector(text: str, dim: int = 512) -> list[float]:
    """해싱 트릭 기반 로컬 임베딩. 외부 API 호출 없이 의미 근사 비교를 한다."""
    vec = [0.0] * dim
    feats = features(text)
    if not feats:
        return vec
    # 문자 n-gram 보다 단어에 가중치를 더 준다.
    wt = set(word_tokens(text))
    for f in feats:
        h = _hash64(f)
        idx = h % dim
        sign = 1.0 if (h >> 63) & 1 else -1.0
        vec[idx] += sign * (1.5 if f in wt else 1.0)
    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0:
        return vec
    return [v / norm for v in vec]


def cosine(a: list[float] | None, b: list[float] | None) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return max(0.0, min(1.0, dot / (na * nb)))


def sentence_split(text: str) -> list[str]:
    parts = re.split(r"[\n.!?]+", text or "")
    return [p.strip() for p in parts if p.strip()]


def char_len_no_space(text: str) -> int:
    return len(_WS_RE.sub("", text or ""))


# --------------------------------------------------------------------------- #
# 한국어 조사 보정
#   템플릿에 {을를} {은는} {이가} {과와} {으로로} {이라라} 같은 자리표시자를 두면
#   바로 앞 글자의 받침 유무를 보고 올바른 조사로 바꿔준다.
#   ("세탁 꿀팁{을를}" → "세탁 꿀팁을")
# --------------------------------------------------------------------------- #
_JOSA_PAIRS = {
    "{을를}": ("을", "를"),
    "{은는}": ("은", "는"),
    "{이가}": ("이", "가"),
    "{과와}": ("과", "와"),
    "{으로로}": ("으로", "로"),
    "{이라라}": ("이라", "라"),
    "{이나나}": ("이나", "나"),
}
_JOSA_RE = re.compile("|".join(re.escape(k) for k in _JOSA_PAIRS))


def has_final_consonant(ch: str) -> bool:
    """한글 음절에 받침이 있으면 True. 한글이 아니면 False."""
    if not ch:
        return False
    code = ord(ch)
    if 0xAC00 <= code <= 0xD7A3:
        return (code - 0xAC00) % 28 != 0
    # 숫자는 읽는 소리 기준으로 받침 여부를 판단한다 (0,1,3,6,7,8 은 받침 있음)
    if ch.isdigit():
        return ch in "013678"
    # 영문 자음으로 끝나면 받침이 있는 것으로 본다
    if ch.isalpha():
        return ch.lower() not in "aeiou"
    return False


def resolve_josa(text: str) -> str:
    def _sub(m: re.Match[str]) -> str:
        with_jong, without_jong = _JOSA_PAIRS[m.group(0)]
        prev = text[m.start() - 1] if m.start() > 0 else ""
        # "으로/로" 은 ㄹ 받침이면 '로' 를 쓴다
        if m.group(0) == "{으로로}" and prev and (ord(prev) - 0xAC00) % 28 == 8:
            return "로"
        return with_jong if has_final_consonant(prev) else without_jong

    return _JOSA_RE.sub(_sub, text or "")


# 조사/접미가 붙는 한국어 특성상, 어간 앞부분만 비교해야 겹침을 잡을 수 있다.
_STOPWORDS = {
    "그리고", "하지만", "그래서", "이거", "저거", "그거", "진짜", "정말", "너무", "완전",
    "이건", "그건", "저건", "근데", "요즘", "지금", "오늘", "내일", "어제", "우리", "제가",
    "there", "this", "that", "with", "from", "have", "about",
}


def content_keywords(text: str, min_len: int = 2, stem: int = 3) -> set[str]:
    """조사를 잘라낸 내용어 집합. 표현이 바뀐 유사글을 잡는 데 쓴다."""
    out: set[str] = set()
    for w in word_tokens(text):
        if len(w) < min_len or w in _STOPWORDS or w.isdigit():
            continue
        # 한국어는 어미/조사가 뒤에 붙으므로 앞 stem 글자만 남긴다.
        out.add(w[:stem] if len(w) > stem else w)
    return out


def keyword_containment(a: str, b: str) -> float:
    """겹침 계수(작은 집합 기준). 길이 차이가 큰 글도 주제 중복을 잡아낸다."""
    ka, kb = content_keywords(a), content_keywords(b)
    if not ka or not kb:
        return 0.0
    return len(ka & kb) / min(len(ka), len(kb))

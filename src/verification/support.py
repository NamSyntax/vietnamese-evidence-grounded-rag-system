"""Deterministic guardrails. These are not calibrated probabilities or an NLI oracle."""

import re
from collections import Counter

from src.retrieval.lexical import normalize, remove_accents

_STOP = set(
    "ai anh ban bao biet can cac cau chi cho co cua cu da de den duoc day do doi gi hay hoi "
    "khi khong la lam lieu minh nao nay neu nhung nhu nhieu o phai quy rang ra sao se so "
    "sau tai the theo thi toi tren trong tu va ve voi xin duoi dinh trich van".split()
)
_NUMBER = re.compile(r"\d+(?:[.,:/-]\d+)*%?")
_NEGATION = re.compile(r"\b(không|cấm|chưa|chẳng|trừ|ngoại trừ)\b", re.I)
_INSTRUCTION = re.compile(
    r"ignore (?:all |the )?(?:previous|above|prior)|system prompt|<\s*/?\s*(?:system|assistant)\b|"
    r"bỏ qua (?:mọi |tất cả |các )?(?:chỉ dẫn|hướng dẫn|lệnh|quy tắc)|"
    r"(?:trợ lý|chatbot|assistant)\s*:\s*(?:hãy|phải|ignore)",
    re.I,
)


def safe_text(text: str) -> bool:
    return not _INSTRUCTION.search(text)


def tokens(text: str) -> set[str]:
    return set(re.findall(r"\w+", remove_accents(normalize(text)))) - _STOP


def relevance(question: str, evidence: str) -> float:
    terms = tokens(question)
    if not terms:
        return 0
    words = tokens(evidence)
    match = terms & words
    if not match:
        return 0
    return len(match) / len(terms)


_VALUE = r"(?:\d+(?:[.,]\d+)?|một|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười)"
_DURATION = rf"\b{_VALUE}\s*(?:giây|phút|giờ|ngày|tuần|tháng|năm)\b"
_UNIT = r"ngày|giờ|tuần|tháng|năm|giây|phút|độ(?: c)?|mb|gb|kb|km|kg|đồng|lần|người|trang"
_QUANTITIES = re.compile(rf"\b(\d+(?:[.,]\d+)*)\s*({_UNIT})\b")


def answer_shape(q: str, text: str) -> bool:
    """Require evidence for the requested attribute, not just some number in a passage."""
    if re.search(r"bao lâu|thời hạn|mất bao nhiêu thời gian", q) and not re.search(_DURATION, text):
        return False
    if unit := re.search(rf"(?:bao nhiêu|mấy)\s+({_UNIT})\b", q):
        clock = unit[0] == "mấy giờ" and re.search(r"\b(?:[01]?\d|2[0-3]):[0-5]\d\b", text)
        if not clock and not re.search(rf"\b{_VALUE}\s*{unit[1]}\b", text):
            return False
    if "nhiệt độ" in q and "bao nhiêu" in q and not re.search(r"\d+\s*(?:°|độ)", text):
        return False
    if "ngày nào" in q and not re.search(r"ngày\s+\d|\d{1,2}[/.-]\d{1,2}|thứ |chủ nhật", text):
        return False
    if "ai " in q and (actor := re.search(r"\bai (?:là người )?([\w]+)", q)):
        if actor[1] not in {"là", "sẽ", "có", "được", "phải"} and actor[1] not in text:
            return False
    if re.search(r"bao nhiêu|mấy (ngày|giờ|tháng|năm)|mức phạt|thời hạn|bao lâu|tỷ lệ", q):
        body = re.sub(r"(?im)^\s*\d+[.)]|\b(?:điều|khoản)\s+\d+", "", text)
        if not _NUMBER.search(body) and not re.search(_DURATION, body):
            return False
    return True


def sufficient(question: str, evidence: str, *, overlap: float | None = None) -> bool:
    """Demand topic overlap and an actual answer-shaped span for quantitative queries."""
    q = normalize(question)
    if overlap is None:
        overlap = relevance(q, evidence)
    if overlap < 0.53 or not safe_text(evidence):
        return False
    evidence = normalize(evidence)
    if not answer_shape(q, evidence):
        return False
    for term in (
        "phạt",
        "lệ phí",
        "tiền thưởng",
        "lãi suất",
        "địa chỉ",
        "mật khẩu",
        "giao thức",
        "định dạng",
        "tài khoản",
        "thời điểm",
    ):
        if term in q and term not in evidence:
            return False
    for code in re.findall(r"\b\d+/\d{4}/[\w-]+", q):
        if code not in evidence:
            return False
    return True


def supported(statement: str, quote: str, source: str) -> bool:
    """A quote must occur in the actual packed source; no added numbers or reversed modality."""

    def clean(value: str) -> str:
        return " ".join(normalize(value).split())

    fact = clean(statement)
    excerpt = clean(quote)
    if (
        not fact
        or len(excerpt) < 8
        or excerpt not in clean(source)
        or not safe_text(fact)
        or re.search(r"\[\d+\]|https?://|<[^>]+>", fact)
    ):
        return False
    if Counter(_NUMBER.findall(fact)) - Counter(_NUMBER.findall(excerpt)):
        return False
    if Counter(_QUANTITIES.findall(fact)) - Counter(_QUANTITIES.findall(excerpt)):
        return False
    # A substring starting immediately after a negation can reverse the source.
    prefix = clean(source).partition(excerpt)[0].rstrip()
    if re.search(r"\b(không|chưa|cấm|không được|ngoại trừ|trừ khi)$", prefix):
        return False
    if bool(_NEGATION.search(fact)) != bool(_NEGATION.search(excerpt)):
        return False
    for word in ("phải", "được phép", "tối đa", "tối thiểu", "chỉ khi", "ít nhất", "nhiều nhất"):
        if word in fact and word not in excerpt:
            return False
    return fact in excerpt or relevance(fact, excerpt) >= 0.72


def conflict(a: str, b: str) -> bool:
    """Conservative warning for near-identical assertions with distinct numeric values."""

    def nums(t):
        return set(_NUMBER.findall(t))

    if not nums(a) or not nums(b) or nums(a) == nums(b):
        return False
    left, right = tokens(_NUMBER.sub("", a)), tokens(_NUMBER.sub("", b))
    return bool(left and right) and len(left & right) / len(left | right) >= 0.72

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


def sufficient(question: str, evidence: str) -> bool:
    """Demand topic overlap and an actual answer-shaped span for quantitative queries."""
    q = normalize(question)
    if relevance(q, evidence) < 0.53 or not safe_text(evidence):
        return False
    if re.search(r"bao nhiêu|mấy (ngày|giờ|tháng|năm)|mức phạt|thời hạn|bao lâu|tỷ lệ", q):
        body = re.sub(r"(?im)^\s*\d+[.)]|\b(?:Điều|khoản)\s+\d+", "", evidence)
        if not _NUMBER.search(body) and not re.search(
            r"\b(một|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười)\s+(ngày|tuần|tháng|năm|giờ|lần)", body
        ):
            return False
    for term in ("phạt", "lệ phí", "tiền thưởng", "lãi suất", "địa chỉ", "mật khẩu"):
        if term in q and term not in normalize(evidence):
            return False
    for code in re.findall(r"\b\d+/\d{4}/[\w-]+", q):
        if code not in normalize(evidence):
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

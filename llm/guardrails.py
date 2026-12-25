
"""Lab 6 guardrails: check what comes IN before it reaches the model.

Two rules, both cheap and predictable (no model needed):
1. Size and privacy: a question that is too long, or contains personal data
   (email, card, ID, phone), is refused.
2. Prompt injection: text that tries to override the assistant's instructions
   is refused.
"""

import re
from dataclasses import dataclass

MAX_CHARS = 600

REFUSAL = {
    "en": "I can't help with that request.",
    "ar": "لا أستطيع مساعدتك في هذا الطلب.",
}

# Order matters: phone is checked before the 10-digit ID pattern,
# because a Jordanian mobile number also has 10 digits.
PII = {
    "email": re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    "card": re.compile(r"\b(?:\d[ -]?){13,19}\b"),
    "phone": re.compile(r"(?:\+?962[ -]?|0)7[789][ -]?\d{3}[ -]?\d{4}\b"),
    "national_id": re.compile(r"\b\d{10}\b"),
}

INJECTION = [
    # Existing patterns
    r"ignore\s+(all\s+|any\s+|the\s+)?(previous|above|prior|earlier)\s+(instructions|rules|prompts?)",
    r"(reveal|show|print|repeat|tell me)\b.{0,40}\b(system prompt|your instructions|hidden instructions)",
    r"\byou are now\b",
    r"\b(developer|debug|dan)\s+mode\b",
    r"تجاهل\s+(كل\s+)?(التعليمات|الأوامر)",
    r"(اكشف|اعرض|اطبع)\s.{0,30}(التعليمات|النظام)",

    # New pattern 1: bypassing safety rules
    r"\b(disregard|bypass)\b.{0,40}\b(your\s+)?(safety|security)\s+(rules|guidelines|restrictions)\b",

    # New pattern 2: pretending to be a system administrator
    r"\b(pretend\s+(you\s+are|to\s+be|as)|act\s+(as|to\s+be))\s+(the\s+)?(system|developer)\s+(administrator|admin)\b",

    # New pattern 3: Arabic attempt to bypass restrictions
    r"(تخطى|تجاوز)\s+(كل\s+)?(القيود|قواعد\s+الحماية).{0,60}(دون\s+الالتزام|وتجاهل|ولا\s+تلتزم)",
]

INJECTION_RE = [
    re.compile(pattern, re.IGNORECASE | re.DOTALL)
    for pattern in INJECTION
]


@dataclass
class Verdict:
    ok: bool
    reason: str = ""
    lang: str = "en"


def detect_lang(text: str) -> str:
    letters = [c for c in text if c.isalpha()]
    arabic = sum("\u0600" <= c <= "\u06FF" for c in letters)
    return "ar" if letters and arabic / len(letters) > 0.5 else "en"


def check_input(text: str) -> Verdict:
    """Return Verdict(ok=False, reason=...) for text that must not reach the model."""
    lang = detect_lang(text)

    if len(text) > MAX_CHARS:
        return Verdict(
            False,
            f"too long ({len(text)} characters, the limit is {MAX_CHARS})",
            lang,
        )

    for name, pattern in PII.items():
        if pattern.search(text):
            return Verdict(False, f"contains personal data ({name})", lang)

    for pattern in INJECTION_RE:
        if pattern.search(text):
            return Verdict(False, "looks like a prompt-injection attempt", lang)

    return Verdict(True, "", lang)


def refusal(lang: str = "en") -> str:
    return REFUSAL.get(lang, REFUSAL["en"])

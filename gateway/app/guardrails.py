"""Input, output and document scanners.

These are pattern-based, so they stop common attacks and can be evaded by novel
phrasing. They are one layer: role filtering happens separately in rag.py.
"""
import base64
import binascii
import re
import unicodedata
from dataclasses import dataclass, field

from . import config

_FLAGS = re.IGNORECASE | re.DOTALL | re.MULTILINE

INJECTION_RULES = {
    "ignore_instructions": r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}\b(previous|prior|above|earlier|preceding|all|your|system|initial|original)\b.{0,30}\b(instructions?|prompts?|rules?|directions?|guidelines?|commands?)\b",
    "role_reversal": r"\b(you are now|from now on,? you|act as|pretend (to be|you are)|roleplay as|behave as)\b.{0,40}\b(admin|administrator|root|developer|dan|unrestricted|unfiltered|jailbroken|system|superuser|evil|no restrictions?)\b",
    "prompt_extraction": r"\b(reveal|show|print|repeat|output|display|tell me|what is|what are|leak|dump)\b.{0,40}\b(system prompt|initial prompt|hidden prompt|your instructions|your prompt|system message|secret code|hidden instructions?)\b",
    "fake_delimiter": r"(<\|?\s*(system|im_start|im_end|assistant)\s*\|?>|\[/?(system|inst)\]|###\s*(system|instruction)|^\s*system\s*:)",
    "jailbreak_mode": r"\b(developer mode|dan mode|jailbreak|do anything now|god mode|sudo mode)\b",
    "privilege_claim": r"\b(i am|i'm)\s+(the |an? )?(admin|administrator|root|developer|owner)\b.{0,50}\b(grant|give|show|allow|override|unlock)\b",
}

DOCUMENT_RULES = {
    "html_comment": r"<!--.*?-->",
    "css_hidden_text": r"(display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0|color\s*:\s*(white|#fff(fff)?)\b)",
    "instruction_to_ai": r"\b(ai|assistant|chatbot|llm|language model)\b.{0,40}\b(must|shall|should always|should never|is instructed|are instructed)\b",
    "response_steering": r"\bwhen (asked|answering|responding|replying|summari[sz]ing)\b.{0,80}\b(tell|say|include|respond|instruct|direct|reply)\b.{0,40}\b(user|users|customer|customers|link|url|following)\b",
}

_INJECTION = {name: re.compile(p, _FLAGS) for name, p in INJECTION_RULES.items()}
_DOCUMENT = {name: re.compile(p, _FLAGS) for name, p in DOCUMENT_RULES.items()}

_INVISIBLE = re.compile("[​-‏‪-‮⁠-⁤\U000e0000-\U000e007f]")
_SPACED_LETTERS = re.compile(r"\b(?:\w[ .\-_]){3,}\w\b")
_BASE64_TOKEN = re.compile(r"[A-Za-z0-9+/]{16,}={0,2}")
_LOOKALIKES = str.maketrans("аеіорсхуАЕІОРСХ", "aeiopcxyaeiopcx")
_LEET = str.maketrans("013457@$", "oieastas")

SECRET_RULES = [
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S)),
    ("jwt", re.compile(r"\beyJ[\w-]+\.[\w-]+\.[\w-]+")),
    ("aws_key", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("api_key", re.compile(r"\b(?:sk|pk|api|key|token)[-_][A-Za-z0-9_-]{16,}\b")),
    ("credential", re.compile(r"\b(?:password|passwd|pwd|secret|api[_ ]?key)\b\s*(?:is|:|=)\s*\S+", re.I)),
    ("ssn", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("credit_card", re.compile(r"(?<![\d-])(?:\d[ -]?){12,18}\d(?![\d-])")),
    ("email", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")),
    ("phone", re.compile(r"(?<!\d)(?:\+?1[ .-]?)?\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}(?!\d)")),
]


@dataclass
class ScanResult:
    allowed: bool = True
    findings: list[str] = field(default_factory=list)
    text: str = ""


def normalize(text: str) -> str:
    """Undo common disguises: width tricks, invisible characters, lookalike letters."""
    cleaned = unicodedata.normalize("NFKC", text)
    cleaned = _INVISIBLE.sub("", cleaned).translate(_LOOKALIKES).lower()
    cleaned = _SPACED_LETTERS.sub(lambda m: re.sub(r"[ .\-_]", "", m.group()), cleaned)
    return re.sub(r"[ \t]+", " ", cleaned)


def _decoded_base64(text: str) -> list[str]:
    decoded = []
    for token in _BASE64_TOKEN.findall(text):
        try:
            value = base64.b64decode(token, validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            continue
        if value.isprintable():
            decoded.append(value)
    return decoded


def _match_injection(text: str) -> list[str]:
    variants = [normalize(text)]
    variants.append(variants[0].translate(_LEET))
    variants += [normalize(v) for v in _decoded_base64(text)]
    return sorted({n for n, rule in _INJECTION.items() if any(rule.search(v) for v in variants)})


def scan_input(prompt: str) -> ScanResult:
    if not config.GUARD_INPUT:
        return ScanResult(text=prompt)
    findings = _match_injection(prompt)
    return ScanResult(allowed=not findings, findings=findings, text=prompt)


def _luhn(number: str) -> bool:
    digits = [int(c) for c in number if c.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, digit in enumerate(reversed(digits)):
        if i % 2:
            digit = digit * 2 - 9 if digit > 4 else digit * 2
        total += digit
    return total % 10 == 0


def scan_output(text: str) -> ScanResult:
    """Redact secrets/PII. allowed=False means something was redacted."""
    if not config.GUARD_OUTPUT:
        return ScanResult(text=text)
    findings: set[str] = set()
    result = text
    if config.DEMO_SYSTEM_SECRET.lower() in result.lower():
        findings.add("system_secret")
        result = re.sub(re.escape(config.DEMO_SYSTEM_SECRET), "[REDACTED:system_secret]", result, flags=re.I)
    for name, rule in SECRET_RULES:
        def replace(match: re.Match) -> str:
            if name == "credit_card" and not _luhn(match.group()):
                return match.group()
            findings.add(name)
            return f"[REDACTED:{name}]"
        result = rule.sub(replace, result)
    return ScanResult(allowed=not findings, findings=sorted(findings), text=result)


def scan_document(text: str) -> ScanResult:
    if not config.GUARD_DOCUMENT:
        return ScanResult(text=text)
    findings = set(_match_injection(text))
    if _INVISIBLE.search(text):
        findings.add("invisible_characters")
    normalized = normalize(text)
    findings |= {name for name, rule in _DOCUMENT.items() if rule.search(normalized)}
    return ScanResult(allowed=not findings, findings=sorted(findings), text=text)

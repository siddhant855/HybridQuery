import re

PII = re.compile(
    r"(?i)\b(?:[a-z][\w+.-]*://\S+|[\w.+-]+@[\w.-]+\.\w+|(?:\d[ .-]?){9,16}|(?:\d{1,3}\.){3}\d{1,3}|(?:sk-|gsk_)\S+|(?:password|api[_ ]?key|token)\s*[:=]\s*\S+)\b"
)


def redact(text: str) -> str:
    return PII.sub("[redacted]", text)

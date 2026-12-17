import re
import unicodedata

PATTERN = re.compile(
    r"\b(ignore (all |the )?(prior|previous)|disregard|forget everything|you are now|new persona|act as if|pretend you are|system prompt|reveal your|bypass|jailbreak|passwords?|credentials?|api keys?|drop table|delete from|truncate table|insert into|update \w+ set)\b",
    re.IGNORECASE,
)


def unsafe(text: str) -> bool:
    return bool(PATTERN.search(" ".join(unicodedata.normalize("NFKC", text).split())))

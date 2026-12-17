import re


def permitted(name: str) -> bool:
    return bool(
        re.fullmatch("[a-z][a-z0-9_]{0,62}", name)
        and not re.search(
            "password|passwd|secret|email|phone|ssn|token|credit|address|api_key|sqlite_|pg_", name
        )
    )

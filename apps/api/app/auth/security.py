from urllib.parse import urlparse


def is_safe_redirect(target: str, allowed_origin: str) -> bool:
    parsed = urlparse(target)
    allowed = urlparse(allowed_origin)
    if parsed.scheme not in {"http", "https"}:
        return False
    return (
        parsed.scheme == allowed.scheme
        and parsed.hostname == allowed.hostname
        and parsed.port == allowed.port
    )

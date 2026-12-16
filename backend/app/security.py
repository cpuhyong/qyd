from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from collections import defaultdict, deque
from urllib.parse import urlparse

PAIRING_CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def hmac_digest(secret: str, value: str) -> str:
    return hmac.new(
        secret.encode("utf-8"),
        value.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def constant_time_equals(left: str, right: str) -> bool:
    return hmac.compare_digest(left.encode("utf-8"), right.encode("utf-8"))


def generate_session_token() -> str:
    return secrets.token_urlsafe(32)


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(24)


def generate_claim_secret() -> str:
    return secrets.token_urlsafe(32)


def generate_pairing_code(length: int = 6) -> str:
    return "".join(secrets.choice(PAIRING_CODE_ALPHABET) for _ in range(length))


def normalize_pairing_code(raw: str) -> str:
    return "".join(raw.upper().split())


def sanitize_csv_cell(value: object) -> str:
    if value is None:
        return ""
    text = str(value)
    stripped = text.lstrip(" ")
    if stripped and stripped[0] in CSV_FORMULA_PREFIXES:
        return "'" + text
    if text and text[0] in CSV_FORMULA_PREFIXES:
        return "'" + text
    return text


def extract_origin(url: str) -> str | None:
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None
    return f"{parsed.scheme}://{parsed.netloc}".lower()


def validate_same_origin(
    origin_header: str | None,
    referer_header: str | None,
    allowed_origins: list[str],
    request_origin: str | None = None,
) -> bool:
    normalized_allowed = {o.strip().rstrip("/").lower() for o in allowed_origins if o.strip()}
    if request_origin:
        normalized_allowed.add(request_origin.strip().rstrip("/").lower())

    candidate: str | None = None
    if origin_header:
        candidate = extract_origin(origin_header)
    elif referer_header:
        candidate = extract_origin(referer_header)

    if not candidate:
        return False
    return candidate in normalized_allowed


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check_and_record(self, key: str, limit: int, window_seconds: int = 60) -> bool:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                return False
            bucket.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

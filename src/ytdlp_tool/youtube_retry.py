"""Bounded retry for ordinary public YouTube requests; never change credentials or clients."""
from __future__ import annotations

import random
import re
import time
from urllib.parse import urlsplit

from yt_dlp.utils import DownloadError


def is_youtube_url(url: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    return host == "youtu.be" or host == "youtube.com" or host.endswith(".youtube.com") or host == "youtube-nocookie.com" or host.endswith(".youtube-nocookie.com")


def classify_youtube_error(error: Exception | str) -> str:
    detail = str(error).lower()
    if any(term in detail for term in ("private video", "members-only", "members only", "age-restricted",
                                        "confirm your age", "not available in your country", "geo-restricted",
                                        "video unavailable", "has been removed", "copyright", "http error 404")):
        return "unavailable"
    if any(term in detail for term in ("confirm you're not a bot", "confirm you’re not a bot", "confirm you are not a bot")):
        return "challenge"
    if any(term in detail for term in ("authentication", "sign in", "login required", "cookies-from-browser", "http error 401", "http 401")):
        return "authentication"
    if re.search(r"\b429\b", detail) or "too many requests" in detail or "rate-limit" in detail:
        return "rate_limit"
    if re.search(r"\b(?:500|502|503|504)\b", detail) and ("http" in detail or "server" in detail):
        return "network"
    if any(term in detail for term in ("timed out", "timeout", "temporary failure", "connection reset",
                                        "connection refused", "remote end closed", "network is unreachable",
                                        "temporary name resolution", "service unavailable")):
        return "network"
    if re.search(r"\b403\b", detail) or "forbidden" in detail:
        return "denied"
    return "unknown"


def extract_with_retry(factory, options, url, *, download):
    """Retry transient extraction failures only, at most three attempts per stage."""
    for attempt in range(3):
        try:
            with factory(options) as ydl:
                return ydl.extract_info(url, download=download)
        except DownloadError as exc:
            kind = classify_youtube_error(exc)
            # One ordinary reattempt for an ambiguous temporary challenge;
            # never change identity, authentication, cookies or access method.
            limit = 2 if kind == "challenge" else 3 if kind in {"network", "rate_limit"} else 1
            if not is_youtube_url(url) or attempt + 1 >= limit:
                raise
            delay = (15 if kind in {"rate_limit", "challenge"} else 4) * 2 ** attempt
            time.sleep(delay + random.uniform(0, delay * 0.25))

"""Shared request pacing for the TeamoRouter key."""

import threading
import time

_lock = threading.Lock()
_next = 0.0


def send_paced(post, url, **kwargs):
    global _next
    for attempt in range(4):
        with _lock:
            now = time.monotonic()
            time.sleep(max(0, _next - now))
            _next = time.monotonic() + 0.34
        response = post(url, **kwargs)
        if response.status_code != 429:
            return response
        with _lock:
            retry = response.headers.get("retry-after", "")
            delay = min(120, int(retry)) if retry.isdigit() else 20
            _next = max(_next, time.monotonic() + max(10, delay))
    return response

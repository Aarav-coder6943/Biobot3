"""Server-sent events, by hand.

SSE is a few framing rules and no dependency: `event:` names it, `data:` carries it,
a blank line ends it. The two that bite are here rather than scattered through the
routes -- a payload containing a newline has to be sent as several `data:` lines or the
browser sees the event end early, and a proxy that buffers will hold the whole stream
until the answer is finished, which is exactly what streaming was for.
"""
from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from typing import Any

HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",          # tell an nginx in front of us not to buffer
}
MEDIA_TYPE = "text/event-stream"

def event(name: str, payload: Any) -> str:
    """One SSE event. The payload is JSON, so a newline inside it is already escaped --
    but the framing is still done line by line, because a JSON string is not the only
    thing that ever gets sent."""
    body = json.dumps(payload, ensure_ascii=False, default=str)
    lines = "\n".join(f"data: {piece}" for piece in body.split("\n"))
    return f"event: {name}\n{lines}\n\n"

def stream(events: Iterable[tuple[str, Any]]) -> Iterator[str]:
    for name, payload in events:
        yield event(name, payload)

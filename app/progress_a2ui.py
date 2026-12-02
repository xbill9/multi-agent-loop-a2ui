"""Turns orchestrator events into A2UI: a progress surface, and the course.

The progress surface is built here in code from the events the orchestrator
streams: which agent is working, the judge's verdict and feedback, and the
round of the research loop. Every number on it is counted from events; none
comes from a model.

The course surface comes from the content builder, which sends it over A2A as
A2UI DataParts. The orchestrator hands each DataPart on as an inline blob
(`<a2a_datapart_json>{...}</a2a_datapart_json>`, mime type text/plain), and
drops the part's metadata when it runs on Vertex AI, so a blob is taken as
A2UI when its JSON is a 1.0 message.
"""

from __future__ import annotations

import base64
import binascii
import json
from dataclasses import dataclass, field
from typing import Any

from a2ui.utils import validate_payload
from course_a2ui import CATALOG_ID, CATALOGS, VERSION

# The orchestrator's research_loop is a LoopAgent with max_iterations=3.
MAX_ROUNDS = 3
SURFACE_ID = "progress"

_START = b"<a2a_datapart_json>"
_END = b"</a2a_datapart_json>"
_A2UI_KEYS = {
    "createSurface",
    "updateComponents",
    "updateDataModel",
    "deleteSurface",
    "callRendererFunction",
}

_LABELS = {"waiting": "Waiting", "running": "Working", "done": "Done"}


@dataclass
class Progress:
    """What the run has done so far, counted from orchestrator events."""

    round: int = 1
    researcher: str = "running"
    judge: str = "waiting"
    builder: str = "waiting"
    verdicts: list[tuple[int, str, str]] = field(default_factory=list)

    def on_final(self, author: str, text: str) -> bool:
        """Applies one agent's final reply. Returns True if anything changed."""
        if author == "researcher":
            self.researcher, self.judge = "done", "running"
        elif author == "judge":
            status, feedback = _verdict(text)
            self.verdicts.append((self.round, status, feedback))
            self.judge = "done"
            if status == "pass" or self.round >= MAX_ROUNDS:
                self.builder = "running"
            else:
                self.round += 1
                self.researcher, self.judge = "running", "waiting"
        elif author == "content_builder":
            self.builder = "done"
        else:
            return False
        return True


def _verdict(text: str) -> tuple[str, str]:
    """The judge replies with JSON {status, feedback} (its output_schema)."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return ("pass" if '"status": "pass"' in text else "fail"), text.strip()
    if not isinstance(data, dict):
        return "fail", text.strip()
    status = "pass" if data.get("status") == "pass" else "fail"
    return status, str(data.get("feedback", "")).strip()


def _text(cid: str, text: str, variant: str | None = None) -> dict[str, Any]:
    comp: dict[str, Any] = {"id": cid, "component": "Text", "text": text}
    if variant:
        comp["variant"] = variant
    return comp


def progress_components(p: Progress) -> list[dict[str, Any]]:
    rows = [
        ("researcher", "Researcher", p.researcher),
        ("judge", "Judge", p.judge),
        ("builder", "Content builder", p.builder),
    ]
    comps: list[dict[str, Any]] = [
        {
            "id": "root",
            "component": "Column",
            "children": ["p_title", "p_round", *(f"{k}_row" for k, _, _ in rows), "p_verdicts"],
        },
        _text("p_title", "**Progress**"),
        _text("p_round", f"Research round {p.round} of {MAX_ROUNDS}", "caption"),
    ]
    for key, label, state in rows:
        comps += [
            {"id": f"{key}_row", "component": "Row", "children": [f"{key}_name", f"{key}_state"], "justify": "spaceBetween"},
            _text(f"{key}_name", label),
            _text(f"{key}_state", _LABELS[state], "caption"),
        ]
    verdict_ids = []
    for i, (rnd, status, feedback) in enumerate(p.verdicts, 1):
        mark = "Pass" if status == "pass" else "Fail"
        line = f"**Round {rnd}: {mark}.** {feedback}".strip()
        comps.append(_text(f"v{i}", line))
        verdict_ids.append(f"v{i}")
    comps.append({"id": "p_verdicts", "component": "Column", "children": verdict_ids})
    return comps


def progress_messages(p: Progress, create: bool) -> list[dict[str, Any]]:
    """The progress surface, validated against Basic 1.0 before it is sent."""
    messages: list[dict[str, Any]] = []
    if create:
        messages.append(
            {"version": VERSION, "createSurface": {"surfaceId": SURFACE_ID, "catalogId": CATALOG_ID}}
        )
    messages.append(
        {
            "version": VERSION,
            "updateComponents": {"surfaceId": SURFACE_ID, "components": progress_components(p)},
        }
    )
    validate_payload(CATALOGS, messages)
    return messages


def _blob_bytes(data: Any) -> bytes | None:
    """inline_data.data as /run_sse sends it: base64 (standard or URL-safe)."""
    if isinstance(data, bytes):
        return data
    if not isinstance(data, str):
        return None
    for decode in (base64.b64decode, base64.urlsafe_b64decode):
        try:
            return decode(data + "=" * (-len(data) % 4))
        except (binascii.Error, ValueError):
            continue
    return None


def a2ui_from_part(part: dict[str, Any]) -> dict[str, Any] | None:
    """The A2UI message a part of an orchestrator event carries, if any."""
    inline = part.get("inlineData") or part.get("inline_data")
    if not inline:
        return None
    raw = _blob_bytes(inline.get("data"))
    if not raw or not (raw.startswith(_START) and raw.endswith(_END)):
        return None
    try:
        message = json.loads(raw[len(_START) : -len(_END)])
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    if isinstance(message, dict) and message.get("version") == VERSION and _A2UI_KEYS & message.keys():
        return message
    return None


def final_text(event: dict[str, Any]) -> str:
    """The event's reply text, leaving out in-progress (thought) parts."""
    parts = (event.get("content") or {}).get("parts") or []
    return "".join(p.get("text") or "" for p in parts if not p.get("thought"))

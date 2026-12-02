"""Offline checks: no network, no credentials, no model.

    python3 tests/test_offline.py

1. A sample course in markdown becomes a valid A2UI 1.0 surface with one card
   per ## module, and a broken surface is rejected.
2. The content builder's callback emits that surface as an A2UI tool
   response, and the A2UI part converter turns it into A2A DataParts with
   mimeType application/a2ui+json.
3. The progress surface stays valid through a fail-then-pass run, and through
   a run that fails all three rounds.
4. A2UI messages are read back out of the orchestrator's inline blobs.
"""

import base64
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "shared"))
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "agents" / "content_builder"))
sys.path.insert(0, str(ROOT / "tests"))

from a2ui.utils import validate_payload  # noqa: E402
from course_a2ui import CATALOGS, count_cards, course_messages  # noqa: E402
from progress_a2ui import MAX_ROUNDS, Progress, a2ui_from_part, progress_messages  # noqa: E402
from stub_launch import COURSE  # noqa: E402

failures = 0


def check(name: str, ok: bool, detail: object = "") -> None:
    global failures
    print(("ok   " if ok else "FAIL ") + name, detail)
    failures += not ok


# 1. Course surface
messages = course_messages(COURSE)
counts = count_cards(messages)
md_modules = len(re.findall(r"^##\s", COURSE, re.M))
check("course has a card per ## module", counts["module_cards"] == md_modules == 3, counts)
check("course has a contents card", counts["cards"] == md_modules + 1, counts)

broken = json.loads(json.dumps(messages))
broken[1]["updateComponents"]["components"][0]["children"].append("missing")
try:
    validate_payload(CATALOGS, broken)
    check("dangling reference rejected", False)
except Exception as e:
    check("dangling reference rejected", True, type(e).__name__)

fenced = "# T\n\n## A\n```\n## not a heading\n```\n## ## B\ntext\n"
fc = count_cards(course_messages(fenced))
check("fenced ## and doubled ## handled", fc["module_cards"] == 2, fc)

# 2. Content builder callback and A2A conversion
import agent as content_builder  # noqa: E402

ctx = SimpleNamespace(state={"course_markdown": COURSE})
content = content_builder.emit_course_a2ui(ctx)
texts = [p for p in content.parts if p.text]
responses = [p for p in content.parts if p.function_response]
check("callback repeats markdown and adds one A2UI response", len(texts) == 1 and len(responses) == 1)
check("callback skips empty state", content_builder.emit_course_a2ui(SimpleNamespace(state={})) is None)

convert = content_builder.A2A_EXECUTOR_CONFIG.gen_ai_part_converter
a2a_parts = convert(responses[0])
mimes = []
for part in a2a_parts:
    meta = getattr(part, "metadata", None)
    mimes.append(dict(meta).get("mimeType") if meta else None)
check(
    "converter makes one application/a2ui+json DataPart per message",
    len(a2a_parts) == len(messages) and set(mimes) == {"application/a2ui+json"},
    (len(a2a_parts), set(mimes)),
)

# 3. Progress surface
p = Progress()
progress_messages(p, create=True)
for author, text in [
    ("researcher", "findings"),
    ("judge", '{"status": "fail", "feedback": "More."}'),
    ("researcher", "findings"),
    ("judge", '{"status": "pass", "feedback": "Good."}'),
    ("content_builder", COURSE),
]:
    p.on_final(author, text)
    progress_messages(p, create=False)
check("fail then pass: round 2, builder done", (p.round, p.builder, len(p.verdicts)) == (2, "done", 2), p)

p = Progress()
for _ in range(MAX_ROUNDS):
    p.on_final("researcher", "findings")
    p.on_final("judge", '{"status": "fail", "feedback": "No."}')
progress_messages(p, create=False)
check("three fails: stops at round 3, builder runs", (p.round, p.builder) == (MAX_ROUNDS, "running"), p)
check("escalation_checker ignored", not Progress().on_final("escalation_checker", "x"))

# 4. Reading A2UI back from the orchestrator's inline blobs
blob = b"<a2a_datapart_json>" + json.dumps(messages[0]).encode() + b"</a2a_datapart_json>"
part = {"inlineData": {"mimeType": "text/plain", "data": base64.urlsafe_b64encode(blob).decode()}}
check("inline blob decoded", a2ui_from_part(part) == messages[0])
other = b"<a2a_datapart_json>" + b'{"foo": 1}' + b"</a2a_datapart_json>"
check(
    "non-A2UI data part ignored",
    a2ui_from_part({"inlineData": {"data": base64.b64encode(other).decode()}}) is None,
)

print("test_offline:", "OK" if not failures else f"{failures} failed")
sys.exit(1 if failures else 0)

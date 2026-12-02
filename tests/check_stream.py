"""Sends one prompt to the web app and checks the A2UI it streams back.

    python3 tests/check_stream.py [PROMPT] [--url http://localhost:8000] [--save FILE]

Counts are computed here from the stream: the surfaces, the course's module
cards and headings against the markdown's ## headings, and the progress
surface's rounds and verdicts. Every A2UI payload is validated against the
Basic 1.0 catalog again. Exits 1 if the course surface is missing or invalid.
"""

import argparse
import json
import re
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "shared"))
from a2ui.utils import validate_payload
from course_a2ui import CATALOGS, count_cards

DEFAULT_PROMPT = (
    "Create a short course on how Google's Agent2Agent (A2A) protocol lets AI "
    "agents talk to each other"
)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt", nargs="?", default=DEFAULT_PROMPT)
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--save")
    args = ap.parse_args()

    events = []
    start = time.monotonic()
    with httpx.stream(
        "POST", f"{args.url}/api/chat_stream", json={"message": args.prompt}, timeout=600
    ) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    seconds = time.monotonic() - start
    if args.save:
        Path(args.save).write_text(json.dumps(events, indent=1))

    surfaces: dict[str, list[dict]] = {}
    for e in events:
        if e["type"] != "a2ui":
            continue
        validate_payload(CATALOGS, e["messages"])
        for m in e["messages"]:
            body = next(v for k, v in m.items() if k != "version")
            surfaces.setdefault(body["surfaceId"], []).append(m)

    markdown = next((e["text"] for e in events if e["type"] == "markdown"), "")
    md_modules = len(re.findall(r"^##\s", markdown, re.M))
    course = surfaces.get("course", [])
    counts = count_cards(course)
    last_progress = [m for m in surfaces.get("progress", []) if "updateComponents" in m][-1:]
    progress_texts = [
        c["text"]
        for m in last_progress
        for c in m["updateComponents"]["components"]
        if c.get("component") == "Text"
    ]

    print(f"seconds {seconds:.1f}")
    print("event types", [e["type"] for e in events])
    print("surfaces", {k: len(v) for k, v in surfaces.items()})
    print("course", counts, "markdown ## headings", md_modules)
    print("progress", [t for t in progress_texts if t.startswith(("Research round", "**Round"))])
    for e in events:
        if e["type"] == "error":
            print("error", e["text"][:300])

    ok = bool(course) and counts["module_cards"] == md_modules and md_modules > 0
    print("OK" if ok else "FAIL: no course surface, or its cards don't match the markdown")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

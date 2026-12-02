"""Turns the content builder's markdown course into A2UI 1.0 messages.

The model writes the course as markdown (one `#` title, `##` modules). This
module splits it in code and builds one surface: the title, a table of
contents, and one Card per `##` module. The messages are checked against the
Basic 1.0 catalog with a2ui-agent-sdk before they leave the agent, so a
renderer never receives a payload it would reject.

The markdown stays the reply text, so a client without A2UI still gets the
course.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from a2ui.core.basic_catalog import BasicCatalog
from a2ui.utils import validate_payload

VERSION = "1.0"
CATALOGS = [BasicCatalog(VERSION)]
CATALOG_ID = CATALOGS[0].catalog_id
SURFACE_ID = "course"

_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_TAG = re.compile(r"<[^>]+>")
# The model sometimes writes "## ## Module 1" (see multi-agent-loop NOTES.md).
_HEADING_MARKS = re.compile(r"^(#+\s*)+")


@dataclass
class Module:
    heading: str
    body: str


@dataclass
class Course:
    title: str
    intro: str = ""
    modules: list[Module] = field(default_factory=list)


def _plain(text: str) -> str:
    """Basic Text renders simple markdown only: no HTML, images or links."""
    text = _IMAGE.sub("", text)
    text = _LINK.sub(r"\1", text)
    text = _TAG.sub("", text)
    return text.strip()


def parse_course(markdown: str) -> Course:
    """Splits markdown into a title, the text before the first module, and modules."""
    title = ""
    intro: list[str] = []
    modules: list[Module] = []
    body: list[str] = []
    in_code = False
    for line in markdown.splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code
        if not in_code and re.match(r"^#\s", line) and not title:
            title = _HEADING_MARKS.sub("", line).strip()
            continue
        if not in_code and re.match(r"^##\s", line):
            if modules:
                modules[-1].body = "\n".join(body).strip()
            body = []
            modules.append(Module(heading=_HEADING_MARKS.sub("", line).strip(), body=""))
            continue
        (body if modules else intro).append(line)
    if modules:
        modules[-1].body = "\n".join(body).strip()
    return Course(
        title=_plain(title) or "Course",
        intro=_plain("\n".join(intro)),
        modules=[Module(_plain(m.heading), _plain(m.body)) for m in modules],
    )


def _text(cid: str, text: str, variant: str | None = None) -> dict[str, Any]:
    comp: dict[str, Any] = {"id": cid, "component": "Text", "text": text}
    if variant:
        comp["variant"] = variant
    return comp


def course_components(course: Course) -> list[dict[str, Any]]:
    """The surface's components: root Column > title, intro, contents, module cards."""
    comps: list[dict[str, Any]] = [_text("title", f"# {course.title}")]
    root_children = ["title"]
    if course.intro:
        comps.append(_text("intro", course.intro))
        root_children.append("intro")

    if course.modules:
        toc = "\n".join(f"{i}. {m.heading}" for i, m in enumerate(course.modules, 1))
        comps += [
            {"id": "toc", "component": "Card", "child": "toc_col"},
            {"id": "toc_col", "component": "Column", "children": ["toc_head", "toc_list"]},
            _text("toc_head", "**Contents**"),
            _text("toc_list", toc),
        ]
        root_children.append("toc")

    for i, m in enumerate(course.modules, 1):
        children = [f"m{i}_head"]
        comps.append(_text(f"m{i}_head", f"## {m.heading}"))
        if m.body:
            comps.append(_text(f"m{i}_body", m.body))
            children.append(f"m{i}_body")
        comps += [
            {"id": f"m{i}", "component": "Card", "child": f"m{i}_col"},
            {"id": f"m{i}_col", "component": "Column", "children": children},
        ]
        root_children.append(f"m{i}")

    comps.insert(0, {"id": "root", "component": "Column", "children": root_children})
    return comps


def course_messages(markdown: str, surface_id: str = SURFACE_ID) -> list[dict[str, Any]]:
    """createSurface + updateComponents for the course, validated against Basic 1.0.

    Raises the validator's error if the payload would be rejected.
    """
    course = parse_course(markdown)
    messages = [
        {
            "version": VERSION,
            "createSurface": {"surfaceId": surface_id, "catalogId": CATALOG_ID},
        },
        {
            "version": VERSION,
            "updateComponents": {
                "surfaceId": surface_id,
                "components": course_components(course),
            },
        },
    ]
    validate_payload(CATALOGS, messages)
    return messages


def count_cards(messages: list[dict[str, Any]]) -> dict[str, int]:
    """Counts what a course payload holds, for tests and checks."""
    comps = [
        c
        for m in messages
        for c in m.get("updateComponents", {}).get("components", [])
    ]
    module_heads = [
        c for c in comps
        if c.get("component") == "Text" and re.fullmatch(r"m\d+_head", c["id"])
    ]
    return {
        "components": len(comps),
        "cards": sum(c.get("component") == "Card" for c in comps),
        "module_cards": sum(
            c.get("component") == "Card" and re.fullmatch(r"m\d+", c["id"]) is not None
            for c in comps
        ),
        "module_headings": len(module_heads),
    }

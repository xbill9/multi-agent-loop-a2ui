"""Course creator web app: streams the orchestrator's run as A2UI over SSE.

POST /api/chat_stream answers with Server-Sent Events, one JSON object each:

  {"type": "a2ui", "messages": [...]}   A2UI 1.0 messages for the page to render:
                                        the progress surface (built here from
                                        events) and the course surface (sent by
                                        the content builder)
  {"type": "markdown", "text": "..."}   the course as markdown, for a client
                                        without A2UI or if no course surface came
  {"type": "error", "text": "..."}
  {"type": "done"}
"""

import json
import logging
import os
from collections.abc import AsyncGenerator
from typing import Any

import httpx
from a2ui.utils import validate_payload
from authenticated_httpx import create_authenticated_client
from course_a2ui import CATALOGS
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from httpx_sse import aconnect_sse
from progress_a2ui import Progress, a2ui_from_part, final_text, progress_messages
from pydantic import BaseModel

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _setup_tracing() -> None:
    """Exports traces to Cloud Trace when Google credentials are available."""
    try:
        from opentelemetry import trace
        from opentelemetry.exporter.cloud_trace import CloudTraceSpanExporter
        from opentelemetry.sdk.trace import TracerProvider, export

        provider = TracerProvider()
        provider.add_span_processor(export.BatchSpanProcessor(CloudTraceSpanExporter()))
        trace.set_tracer_provider(provider)
    except Exception as e:  # no credentials: run without tracing
        logger.warning("Cloud Trace export off: %s", type(e).__name__)


_setup_tracing()

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

agent_name = os.getenv("AGENT_NAME")
agent_server_url = (os.getenv("AGENT_SERVER_URL") or "").rstrip("/")
if not agent_server_url:
    raise ValueError("AGENT_SERVER_URL environment variable not set")

_clients: dict[str, httpx.AsyncClient] = {}


def get_client(origin: str) -> httpx.AsyncClient:
    if origin not in _clients:
        _clients[origin] = create_authenticated_client(origin)
    return _clients[origin]


async def list_agents(origin: str) -> list[str]:
    r = await get_client(origin).get(f"{origin}/list-apps")
    r.raise_for_status()
    return r.json() or ["agent"]


async def create_session(origin: str, name: str, user_id: str) -> dict[str, Any]:
    r = await get_client(origin).post(f"{origin}/apps/{name}/users/{user_id}/sessions")
    r.raise_for_status()
    return r.json()


async def run_events(
    origin: str, name: str, user_id: str, session_id: str, message: str
) -> AsyncGenerator[dict[str, Any], None]:
    request = {
        "appName": name,
        "userId": user_id,
        "sessionId": session_id,
        "newMessage": {"role": "user", "parts": [{"text": message}]},
        "streaming": False,
    }
    async with aconnect_sse(
        get_client(origin), "POST", f"{origin}/run_sse", json=request,
        timeout=httpx.Timeout(600.0),
    ) as source:
        if source.response.is_error:
            await source.response.aread()
            yield {"author": "error", "error": source.response.text}
            return
        async for event in source.aiter_sse():
            yield event.json()


class ChatRequest(BaseModel):
    message: str
    user_id: str = "web_user"


def sse(data: dict[str, Any]) -> str:
    return f"data: {json.dumps(data)}\n\n"


@app.post("/api/chat_stream")
async def chat_stream(request: ChatRequest) -> StreamingResponse:
    global agent_name
    if not agent_name:
        agent_name = (await list_agents(agent_server_url))[0]
    session = await create_session(agent_server_url, agent_name, request.user_id)

    async def stream() -> AsyncGenerator[str, None]:
        progress = Progress()
        yield sse({"type": "a2ui", "messages": progress_messages(progress, create=True)})
        course: list[dict[str, Any]] = []
        markdown = ""
        async for event in run_events(
            agent_server_url, agent_name, request.user_id, session["id"], request.message
        ):
            author = event.get("author", "")
            if event.get("error") or event.get("errorMessage"):
                error = event.get("error") or event.get("errorMessage")
                yield sse({"type": "error", "text": str(error)})
                continue
            # A2A sends each remote reply twice: an in-progress update whose
            # parts have thought: true, then the final message. Use the final.
            text = final_text(event)
            if text and progress.on_final(author, text):
                yield sse({"type": "a2ui", "messages": progress_messages(progress, create=False)})
            if author == "content_builder":
                if text:
                    markdown = text
                parts = (event.get("content") or {}).get("parts") or []
                found = [
                    m
                    for m in (a2ui_from_part(p) for p in parts if not p.get("thought"))
                    if m is not None
                ]
                # Keep the last event that carried the whole surface, so a
                # repeat never sends createSurface twice. A createSurface that
                # arrived without its components would render an empty course,
                # so it is skipped and the page falls back to the markdown.
                if any("updateComponents" in m for m in found):
                    course = found
        if course:
            try:
                validate_payload(CATALOGS, course)
                yield sse({"type": "a2ui", "messages": course})
            except Exception as e:  # the markdown below still reaches the page
                logger.warning("Course surface rejected: %s", e)
                course = []
        if markdown:
            yield sse({"type": "markdown", "text": markdown.strip(), "rendered": bool(course)})
        yield sse({"type": "done"})

    return StreamingResponse(stream(), media_type="text/event-stream")


# The Vite build of web/ lands in frontend/.
frontend_path = os.path.join(os.path.dirname(__file__), "frontend")
if os.path.isdir(frontend_path):
    app.mount("/", StaticFiles(directory=frontend_path, html=True), name="frontend")

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8000")))

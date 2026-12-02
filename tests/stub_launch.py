"""Runs an agent server with a scripted model instead of Gemini.

    python3 tests/stub_launch.py adk_app.py --host 127.0.0.1 --port 8003 --a2a .

Every Gemini model name resolves to StubLlm, so the whole stack runs with no
credentials and no model calls: the A2A wiring, the A2UI DataParts, the
orchestrator's loop and the web app's SSE are all real. The agents' code is
untouched. Replies are picked from the agent's instruction:

- researcher: fixed findings
- judge: "fail" on its first call in this process, "pass" after, so the
  loop runs two rounds
- content builder: a fixed course in markdown with three ## modules
"""

import json
import runpy
import sys
from collections.abc import AsyncGenerator

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.models.registry import LLMRegistry
from google.genai import types

FINDINGS = (
    "Agent2Agent (A2A) is an open protocol, started by Google, for agents to "
    "talk to each other. Each agent publishes an Agent Card at "
    "/.well-known/agent-card.json. Clients send messages made of parts (text, "
    "file, data) over JSON-RPC, and long work runs as a task with states."
)

COURSE = """# How Agents Talk with A2A

A short course on Google's Agent2Agent protocol.

## Module 1: Agent Cards
- Every agent publishes a card at `/.well-known/agent-card.json`.
- The card lists its skills and where to reach it.

## Module 2: Messages and Parts
- A message holds **parts**: text, files or structured data.
- Data parts can carry UI, such as A2UI.

## Module 3: Tasks
1. A client sends a message.
2. The agent answers, or opens a task and streams updates.
"""

judge_calls = 0


class StubLlm(BaseLlm):
    @classmethod
    def supported_models(cls) -> list[str]:
        return [r"gemini-.*"]

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse, None]:
        global judge_calls
        instruction = str(llm_request.config.system_instruction or "")
        if "fact-checker" in instruction or "strict editor" in instruction:
            judge_calls += 1
            if judge_calls == 1:
                text = json.dumps({"status": "fail", "feedback": "Add where agents publish their cards."})
            else:
                text = json.dumps({"status": "pass", "feedback": "Complete and accurate."})
        elif "course creator" in instruction:
            text = COURSE
        else:
            text = FINDINGS
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=text)]))


LLMRegistry.new_llm = staticmethod(lambda model: StubLlm(model=model))

if __name__ == "__main__":
    sys.argv = sys.argv[1:]
    runpy.run_path(sys.argv[0], run_name="__main__")

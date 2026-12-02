import logging

from a2ui.adk.a2a import A2uiPartConverter
from a2ui.constants import A2UI_TOOL_NAME, A2UI_VALIDATED_JSON_KEY
from a2ui.processor import A2uiRequestProcessor
from course_a2ui import CATALOGS, course_messages
from google.adk.a2a.executor.config import A2aAgentExecutorConfig
from google.adk.agents import Agent
from google.adk.agents.callback_context import CallbackContext
from google.genai import types

logger = logging.getLogger(__name__)

MODEL = "gemini-3-flash-preview"


def emit_course_a2ui(callback_context: CallbackContext) -> types.Content | None:
    """Sends the finished course as A2UI 1.0 after the markdown reply.

    The course is built from the markdown in code and validated against the
    Basic 1.0 catalog. It goes out as a `send_a2ui_json_to_client` response,
    which the A2A part converter below turns into A2UI DataParts
    (mimeType application/a2ui+json). If the markdown can't be turned into a
    valid surface, only the markdown is sent.
    """
    markdown = callback_context.state.get("course_markdown")
    if not isinstance(markdown, str) or not markdown.strip():
        return None
    try:
        messages = course_messages(markdown)
    except Exception as e:  # any failure falls back to the markdown alone
        logger.warning("Course A2UI not sent: %s: %s", type(e).__name__, e)
        return None
    # The A2A task's final message is this event's parts only, so it repeats
    # the markdown: a client without A2UI still gets the course.
    return types.Content(
        role="model",
        parts=[
            types.Part(text=markdown),
            types.Part(
                function_response=types.FunctionResponse(
                    name=A2UI_TOOL_NAME,
                    response={A2UI_VALIDATED_JSON_KEY: messages},
                )
            )
        ],
    )


# --- Content Builder Agent ---
content_builder = Agent(
    name="content_builder",
    model=MODEL,
    description="Transforms research findings into a structured course.",
    instruction="""
    You are an expert course creator.
    Take the approved 'research_findings' and transform them into a well-structured, engaging course module.

    **Formatting Rules:**
    1. Start with a main title using a single `#` (H1).
    2. Use `##` (H2) for main section headings. These will be used for the Table of Contents.
    3. Use bullet points and clear paragraphs.
    4. Maintain a professional but engaging tone.

    Ensure the content directly addresses the user's original request.
    """,
    output_key="course_markdown",
    after_agent_callback=emit_course_a2ui,
)

root_agent = content_builder

# adk_app.py passes this to A2aAgentExecutor: GenAI parts become A2A parts
# through the A2UI converter, which wraps each validated A2UI message in its
# own DataPart and converts everything else as ADK does.
A2A_EXECUTOR_CONFIG = A2aAgentExecutorConfig(
    gen_ai_part_converter=A2uiPartConverter(
        A2uiRequestProcessor(catalogs=CATALOGS)
    ).convert,
)

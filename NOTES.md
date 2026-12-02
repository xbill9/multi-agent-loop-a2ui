# Notes

## 2026-12-02

Versions: google-adk 2.15.0, a2a-sdk 1.3.1, a2ui-agent-sdk 0.13.0, a2ui-adk 0.4.0, a2ui-a2a 0.5.0, a2ui-core 0.8.0, @a2ui/lit 0.17.0, @a2ui/web_core 0.17.0, Vite 8.4.1, Python 3.14.

- **a2ui-a2a 0.4.0 fails on a2a-sdk 1.x**: `ImportError: cannot import name 'DataPart' from 'a2a.types'`. 0.5.0 supports a2a-sdk below 2 and works with 1.3.1.
- **The content builder's final A2A message carried only the callback event's parts.** With the A2UI response alone in the callback's event, the orchestrator saw the A2UI DataParts but no markdown text. The callback now returns the markdown and the A2UI response together.
- **Each remote reply reaches the orchestrator twice**: an in-progress update whose parts have `thought: true`, then the final message. Seen in the orchestrator's `/run_sse` events for the researcher, the judge and the content builder; the web app reads only the final parts.
- **The orchestrator receives each DataPart as `inline_data`**, mime type `text/plain`, data `<a2a_datapart_json>{json}</a2a_datapart_json>`, and the part's metadata (where `mimeType: application/a2ui+json` was) is dropped under Vertex AI. The web app recognises A2UI by the JSON itself.
- **The content builder sends 2 DataParts per course** (`createSurface`, `updateComponents`), one per A2UI message.
- **Stub run** (`make e2e`, prompt "Create a short course on how Google's Agent2Agent (A2A) protocol lets AI agents talk to each other"): SSE events `a2ui` ×7, `markdown`, `done`. Course surface 19 components, 4 cards, 3 module cards against 3 `##` headings in the markdown. Progress shows round 2 of 3, round 1 fail and round 2 pass. Headless Chrome 158 rendered 2 surfaces, 4 cards, 1 h1, 3 h2, 0 console errors.
- **Live Gemini run not done**: application default credentials on this machine need `gcloud auth application-default login` (`print-access-token` exits 1). Until then, `make run` reaches Vertex AI with no valid credentials.
- **Agent images need credentials to start**: `adk_app.py` stops at the credential lookup in a container with none. Cloud Run supplies them. `import agent` works inside the content builder image.

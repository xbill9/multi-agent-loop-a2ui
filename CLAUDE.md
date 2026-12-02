# CLAUDE.md

A2UI sibling of `~/multi-agent-loop` (`codelab-complete`): the content builder sends the course as A2UI 1.0 over A2A, and a Lit + Vite page renders it.

## Commands

`make check` (lint + offline test, builds the page), `make e2e` (whole stack on scripted models, then the SSE stream and a headless Chrome render; needs ports 8000-8004 free), `make run`, `make install`, `make deploy`, `make clean`.

## Rules

- No virtualenvs, no `uv run`/`uv sync` locally: use `python3` and `pip`. After a dependency change run `uv lock` in each changed `pyproject.toml` dir. `requires-python = ">=3.11"`. Never downgrade.
- Agents need `a2a-sdk[http-server]`. The content builder needs `a2ui-a2a>=0.5.0` (0.4.0 imports a2a-sdk 0.3 types and fails on 1.x), `a2ui-adk[a2a]`, `a2ui-agent-sdk`, `a2ui-core`.
- Build images from a dereferenced tar, as `gcloud run deploy --source` does: `tar -chC agents/<name> --exclude=__pycache__ . | docker build -t <name> -`. The app image builds the page in a Node stage.
- `adk_app.py`, `a2a_utils.py` and `course_a2ui.py` are symlinks into `shared/`; edit the file in `shared/`.
- Lint: our files in full (`OURS` in the Makefile), vendored files for errors only. Don't `ruff format` vendored files.
- `app/frontend/` is build output (gitignored); edit `app/web/`.

## How the course gets to the page

The model writes markdown (instruction unchanged). `emit_course_a2ui` builds the surface in code, validates it, and returns the markdown plus a `send_a2ui_json_to_client` function response. `A2uiPartConverter` turns that into DataParts. The orchestrator's RemoteA2aAgent hands each DataPart on as `inline_data` (`text/plain`, `<a2a_datapart_json>{...}</a2a_datapart_json>`) and drops its metadata under Vertex AI, so `app/progress_a2ui.py:a2ui_from_part` recognises A2UI by its JSON (`version` 1.0 plus a message key). Findings are in `NOTES.md`.

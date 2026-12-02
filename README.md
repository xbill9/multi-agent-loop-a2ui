# multi-agent-loop-a2ui

The course creator from [multi-agent-loop](https://github.com/xbill9/multi-agent-loop) (ADK 2.0 and A2A), with an [A2UI 1.0](https://a2ui.org) front end. A researcher, a judge and a content builder run as separate A2A services, and an orchestrator loops research and judging up to three times, then builds the course. Here the content builder also sends the finished course as A2UI, and the web page renders it with the official Lit renderer.

## What changes from multi-agent-loop

- **Content builder** (`agents/content_builder/agent.py`): the model still writes the course in markdown. An `after_agent_callback` turns that markdown into an A2UI 1.0 surface in code: a title, a table of contents card, and one card per `##` module (`shared/course_a2ui.py`). The surface is validated against the Basic 1.0 catalog before it leaves the agent, then sent over A2A as DataParts with `metadata.mimeType` `application/a2ui+json`, through the A2UI part converter from `a2ui-adk`. The same reply repeats the markdown, so a client without A2UI still gets the course. If the surface fails validation, only the markdown is sent.
- **`shared/adk_app.py`**: an agent module may set `A2A_EXECUTOR_CONFIG`, which is passed to `A2aAgentExecutor`. Only the content builder sets it.
- **Web app** (`app/`): FastAPI streams Server-Sent Events from `POST /api/chat_stream`. It sends two A2UI surfaces:
  - `progress`, built in `app/progress_a2ui.py` from the orchestrator's events: which agent is working, the round of the research loop, and each judge verdict with its feedback. Every number on it is counted from events.
  - `course`, the content builder's surface, read back out of the orchestrator's events and validated again.

  It also sends the markdown, which the page opens when no course surface arrived. In-progress (`thought: true`) parts are skipped.
- **Page** (`app/web/`): Lit + Vite with `@a2ui/lit` 0.17 and `@a2ui/web_core` 0.17. `npm run build` writes it to `app/frontend/`, which FastAPI serves.

Researcher, judge and orchestrator are unchanged: A2A at `/a2a/agent`, google-adk 2.15, a2a-sdk 1.3, `gemini-3-flash-preview` on Vertex AI.

## Run it locally

Needs Python 3.11 or later, Node 20 or later, and gcloud with application default credentials.

```bash
gcloud auth application-default login
gcloud config set project <your-project>
make install
GOOGLE_CLOUD_QUOTA_PROJECT=$(gcloud config get-value project) make run
```

Open http://localhost:8000 and ask for a course, for example: *Create a short course on how Google's Agent2Agent (A2A) protocol lets AI agents talk to each other*.

Ports: researcher 8001, judge 8002, content builder 8003, orchestrator 8004, web app 8000. Agent cards are at `http://localhost:800N/a2a/agent/.well-known/agent-card.json`.

## Run it in Cloud Shell

[Open Cloud Shell](https://shell.cloud.google.com), then:

```bash
git clone https://github.com/xbill9/multi-agent-loop-a2ui
cd multi-agent-loop-a2ui
gcloud config set project <your-project>
gcloud services enable aiplatform.googleapis.com
make install
GOOGLE_CLOUD_QUOTA_PROJECT=$(gcloud config get-value project) make run
```

Cloud Shell has no application default credentials file, so the web app runs without Cloud Trace export, and the quota project setting bills the agents' calls to your project. Click **Web Preview → Preview on port 8000** to open the page.

## Check it without credentials

```bash
make check   # lint, offline A2UI checks, build the page
make e2e     # whole stack on scripted models, then the SSE stream and a headless Chrome render
```

`make e2e` runs every agent through `tests/stub_launch.py`, which answers from fixed text instead of Gemini: the judge fails round 1 and passes round 2. The A2A calls, the A2UI DataParts, the orchestrator loop and the web app are the real code. `tests/check_stream.py` and `tests/check_page.py` also run against a live `make run`.

## Deploy

`make deploy` deploys all five services to Cloud Run with `deploy.sh`. The web app image builds the page in a Node stage.

## Layout

```
agents/
  researcher/ judge/ orchestrator/   unchanged from multi-agent-loop
  content_builder/agent.py           markdown plus the A2UI course surface
shared/
  course_a2ui.py                     markdown -> A2UI 1.0 course, validated
  adk_app.py                         passes A2A_EXECUTOR_CONFIG to the executor
app/
  main.py                            SSE: progress surface, course surface, markdown
  progress_a2ui.py                   progress surface; reads A2UI out of events
  web/                               Lit + Vite page (builds into app/frontend/)
tests/
  test_offline.py                    make test
  stub_launch.py                     scripted models for make e2e
  check_stream.py  check_page.py     check a running stack
```

## License

Apache 2.0. The agents and app are adapted from [GoogleCloudPlatform/devrel-demos](https://github.com/GoogleCloudPlatform/devrel-demos) (`agents/build-with-ai/production-ready-ai/`).

#!/bin/bash
# Starts the three agents (8001-8003), the orchestrator (8004) and the web app
# (8000). STUB=1 runs every agent on a scripted model (tests/stub_launch.py):
# no credentials and no model calls, for checking the A2UI path end to end.

cd "$(dirname "$0")"
ROOT=$(pwd)

echo "Stopping any existing processes on ports 8000-8004..."
fuser -k 8000/tcp 8001/tcp 8002/tcp 8003/tcp 8004/tcp 2>/dev/null

export GOOGLE_CLOUD_PROJECT=${GOOGLE_CLOUD_PROJECT:-$(gcloud config get-value project 2>/dev/null)}
export GOOGLE_CLOUD_LOCATION=${GOOGLE_CLOUD_LOCATION:-global}
export GOOGLE_GENAI_USE_VERTEXAI=${GOOGLE_GENAI_USE_VERTEXAI:-True}

RUN="python3"
if [ "${STUB:-0}" = "1" ]; then
  RUN="python3 $ROOT/tests/stub_launch.py"
  echo "STUB=1: agents answer from tests/stub_launch.py, no model calls."
fi

start_agent() {  # name port [--a2a]
  (cd "agents/$1" && $RUN adk_app.py --host 0.0.0.0 --port "$2" $3 . ) &
  PIDS="$PIDS $!"
}

start_agent researcher 8001 --a2a
start_agent judge 8002 --a2a
start_agent content_builder 8003 --a2a

export RESEARCHER_AGENT_CARD_URL=http://localhost:8001/a2a/agent/.well-known/agent-card.json
export JUDGE_AGENT_CARD_URL=http://localhost:8002/a2a/agent/.well-known/agent-card.json
export CONTENT_BUILDER_AGENT_CARD_URL=http://localhost:8003/a2a/agent/.well-known/agent-card.json
start_agent orchestrator 8004

sleep 5
(cd app && AGENT_SERVER_URL=http://localhost:8004 python3 -m uvicorn main:app --host 0.0.0.0 --port 8000) &
PIDS="$PIDS $!"

echo "Researcher 8001, Judge 8002, Content Builder 8003, Orchestrator 8004"
echo "Web app: http://localhost:8000"
echo "Press Ctrl+C to stop."
trap 'kill $PIDS 2>/dev/null; exit' INT TERM
wait

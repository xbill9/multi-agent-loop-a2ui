# A2UI front end for the multi-agent course creator: the content builder sends
# the course as A2UI 1.0 over A2A, and a Lit + Vite page renders it.

OURS := tests app/main.py app/progress_a2ui.py shared/course_a2ui.py agents/content_builder/agent.py
LOG  ?= $(or $(TMPDIR),/tmp)/multi-agent-loop-a2ui-e2e.log

.PHONY: all help install web lint test e2e check run deploy clean

all: help

help:
	@echo "make install   pip install requirements into python3, npm install and build the page"
	@echo "make lint      ruff: our files in full, the vendored agents for errors only"
	@echo "make test      offline: compile, A2UI course/progress/A2A checks, build the Lit page"
	@echo "make e2e       stub models: start all five services, check the SSE stream and render in Chrome"
	@echo "make check     lint and test"
	@echo "make run       start the five local services with Gemini on Vertex AI (needs gcloud ADC)"
	@echo "make deploy    deploy to Cloud Run (uses the gcloud project)"
	@echo "make clean     remove __pycache__, .ruff_cache, node_modules and the page build"

install:
	python3 -m pip install -r requirements.txt
	cd app/web && npm install --no-audit --no-fund
	$(MAKE) web

web:
	cd app/web && npm run build

# The agents and app are vendored from GoogleCloudPlatform/devrel-demos and carry
# upstream style findings, so they get errors only (E9, F).
lint:
	ruff check $(OURS)
	ruff check --select E9,F --ignore F401,F541 agents app shared
	@echo "lint OK"

test:
	python3 -m compileall -q agents app shared tests
	python3 -W ignore tests/test_offline.py
	cd app/web && { [ -d node_modules ] || npm ci --no-audit --no-fund; } && npm run build
	@test -f app/frontend/index.html
	@echo "test OK"

# Whole stack on scripted models (tests/stub_launch.py): no credentials, no
# model calls. Needs ports 8000-8004 free; Playwright with Chrome for the render.
e2e:
	@STUB=1 ./run_local.sh > $(LOG) 2>&1 & \
	for i in $$(seq 1 60); do curl -sf -o /dev/null http://localhost:8000/ && break; sleep 1; done; \
	python3 tests/check_stream.py && python3 tests/check_page.py; rc=$$?; \
	fuser -k 8000/tcp 8001/tcp 8002/tcp 8003/tcp 8004/tcp >/dev/null 2>&1; exit $$rc

check: lint test

run:
	./run_local.sh

deploy:
	./deploy.sh

clean:
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
	rm -rf .ruff_cache app/web/node_modules app/frontend

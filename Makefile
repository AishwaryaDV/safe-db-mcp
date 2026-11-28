PYTHON ?= python3
VENV := .venv
PY := $(VENV)/bin/python
PIP := $(VENV)/bin/pip
RUFF := $(VENV)/bin/ruff

.PHONY: setup test eval eval-replay-all run lint clean

setup: ## Create the virtualenv, install the package, download Chinook
	@$(PYTHON) -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else "Python 3.11+ is required; run: make setup PYTHON=python3.11")'
	$(PYTHON) -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -e ".[dev]"
	$(PY) scripts/download_data.py --dataset chinook

run: ## Start the MCP server over stdio
	$(VENV)/bin/safedb-mcp --config config.yaml

api: ## Start the FastAPI backend
	$(VENV)/bin/uvicorn safedb.api:app --host 0.0.0.0 --port 8000

test: ## Run the test suite (everything except live_llm)
	$(PY) -m pytest -m "not live_llm"

eval: ## Replay the committed baseline and run the regression gate (no model, no key)
	$(PY) -m eval.run_eval --split tune --mode replay --gate

eval-replay-all: ## Replay every committed run with its own recorded settings (no model, no key)
	@set -e; for dir in eval/results/*/; do \
		run=$$(basename $$dir); \
		case $$run in \
			ambiguity-*) LLM_BACKEND=claude_sdk $(PY) -m eval.run_ambiguity --replay-run $$run ;; \
			*) LLM_BACKEND=claude_sdk $(PY) -m eval.run_eval --replay-run $$run ;; \
		esac; \
	done

lint: ## Ruff lint and format check
	$(RUFF) check .
	$(RUFF) format --check .

clean: ## Remove caches and build artifacts
	rm -rf .pytest_cache .ruff_cache build dist *.egg-info src/*.egg-info
	find . -type d -name __pycache__ -prune -exec rm -rf {} +

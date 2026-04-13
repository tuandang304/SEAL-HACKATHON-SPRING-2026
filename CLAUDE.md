# CLAUDE.md

This file provides guidance to Claude Code (`claude.ai/code`) when working with code in this repository.

## Project

`seal-hackathon` is a Python 3.12+ AI/ML project managed with [uv](https://github.com/astral-sh/uv).

## Commands

```bash
# Install dependencies
uv sync

# Run the main entry point
uv run main.py

# Run the FastAPI server with reload
uv run uvicorn src.api:app --reload --host 127.0.0.1 --port 8000

# Run a specific script or module
uv run python src/your_module.py

# Run tests
uv run pytest tests/

# Run a single test
uv run pytest tests/test_foo.py::test_bar

# Add a dependency
uv add <package>
```

## Structure

```
data/raw/        ← raw input data (never modified by code)
data/processed/  ← outputs of preprocessing steps
notebooks/       ← exploratory Jupyter notebooks
models/          ← serialised model artifacts
src/             ← importable Python source package
frontend/        ← frontend application
tests/           ← pytest test suite
docs/            ← project documentation (see below)
main.py          ← top-level entry point
```

## Documentation (`docs/`)

Read these before making non-trivial decisions — they define scope, architecture, and ownership.

- **`docs/competition.md`** — Hackathon theme and judging criteria for both the qualifier and final rounds. Consult when prioritising features.
- **`docs/approach.md`** — Technical approach: HyDE, Orchestrator/Subagent pattern, fine-tuning plan (Gemma SLM→LLM), NVFP4 quantization, reranking, RAGAS/DeepEval benchmarking.
- **`docs/data_ingestion.md`** — Ingestion pipeline for PDF/DOCX/HTML/image/audio/video, including the two-branch PDF strategy (text-only vs. image-heavy) and open questions on tooling.
- **`docs/team_roles.md`** — Who owns what: research, data, architecture, LLM work, frontend.

## Conventions

- Use `uv` for all package management. Do not use `pip` directly.
- Source code lives in `src/`; notebooks are for exploration only and should not be imported by `src/`.
- Raw data in `data/raw/` is read-only; all transformations write to `data/processed/`.
- Frontend code lives in `frontend/` at the repo root (monorepo layout).

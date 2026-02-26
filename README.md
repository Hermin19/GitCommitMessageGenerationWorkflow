# git-commit-gen MVP

LLM-powered Git commit message generator — MVP (Phase 1).

## Quick Start

```bash
# 1. Install
pip install -e ".[dev]"

# 2. Set your LLM key (pick one)
export OPENAI_API_KEY=sk-fed70168eeff4c0f9a4e05ca4f31c4aa #LLM_api_key (LLM_CMG_1)
#export ANTHROPIC_API_KEY=sk-ant-...
# Or run Ollama locally (no key needed)

# 3. Stage your changes
git add .

# 4. Generate a commit message
python -m interfaces.cli generate

# With options
python -m interfaces.cli generate --top-k 3 --dry-run

# Validate a message manually
python -m interfaces.cli validate "feat(auth): add OAuth2 login"
```

## MVP Flow

```
git diff --cached
     │
     ▼
GitDiffParser        → DiffContext (files, raw_diff, branch, stats)
     │
     ▼
CommitMessageGenerator → LLM call (OpenAI / Anthropic / Ollama)
     │
     ▼
CommitValidator      → ValidationResult (valid, errors, suggested_fix)
     │
     ▼
CLI output / git commit
```

## Module Summary

| Module | File | Responsibility |
|--------|------|---------------|
| `GitDiffParser` | `core/parser.py` | Extract diff & metadata from repo |
| `CommitMessageGenerator` | `core/generator.py` | Call LLM with structured prompt |
| `CommitValidator` | `core/validator.py` | Validate Conventional Commits spec |
| CLI | `interfaces/cli.py` | Typer CLI with Rich output |

## Phase 2 (next)

- `CommitCluster` — semantic clustering of history for style injection
- Streamlit WebUI (`interfaces/app.py`)
- `--top-k` interactive selection in CLI
# test

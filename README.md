# didico-agent-skills

An open, label-driven **Skill Index & Lazy Resolver** for AI coding agents.

## Why?

Loading dozens of `SKILL.md` files into every agent prompt causes **context bloat**, higher token costs, and noisy instructions. `didico-agent-skills` acts as a lightweight registry so agents start lean with only their default skills and dynamically fetch the highest-rated skills for the task at hand (e.g., `frontend` + `ux`, `qa` + `browser`, `api` + `security`).

## Features

- **Structured Taxonomy:** Every skill is indexed with `category`, `subcategory`, `score` (`0–100`), `labels`, and a concise `description`.
- **Ranked Discovery:** Agents can filter by category/labels and sort by `score` to pick the best tool for the job.
- **Lazy Git Resolution with TTL Cache:** Skills are cloned/updated on demand (`--depth 1`) and cached locally with a 24h TTL.
- **Local Overrides:** Users can keep personal scores, `default` flags, or private skills in `~/.didico-agent-skills/local.json` without modifying the public index.

## Quickstart

```bash
pip install -e .

# Search by labels and minimum score
agent-skills search --labels ux,frontend --min-score 90

# Filter by category and subcategory
agent-skills search --category QA --subcategory Tools

# Resolve a skill to a local cached file path
agent-skills resolve archify

# Bootstrap default skills + dynamic discovery rules for agy, kiro, codex, and claude
agent-skills bootstrap --target all
```

## Python SDK

```python
from pathlib import Path
from didico_agent_skills import load_registry, query_skills, resolve_skill

skills = load_registry(Path("registry.json"))
top_frontend = query_skills(skills, labels=["frontend", "ux"], min_score=90, limit=3)
skill_path = resolve_skill(top_frontend[0])
```

## Contributing

1. Add your skill entry to `registry.json` following `registry.schema.json`.
2. Run `pytest -v --timeout=10`.
3. Open a Pull Request.

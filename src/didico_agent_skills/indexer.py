"""Core registry loader, label/category ranker, and TTL-cached Git resolver."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

DEFAULT_TTL_SECONDS = 24 * 60 * 60


def default_local_override_path() -> Path:
    return Path.home() / ".didico-agent-skills" / "local.json"


def default_cache_dir() -> Path:
    return Path.home() / ".didico-agent-skills" / "cache"


def validate_registry_data(data: dict[str, Any]) -> list[str]:
    """Validate registry structure and return a list of human-readable errors."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["Registry root must be a JSON object."]
    skills = data.get("skills")
    if not isinstance(skills, list):
        return ["Registry 'skills' must be a list."]

    seen_ids: set[str] = set()
    required = ("id", "name", "category", "subcategory", "score", "labels", "description", "repo")
    for idx, skill in enumerate(skills):
        if not isinstance(skill, dict):
            errors.append(f"skills[{idx}] must be an object.")
            continue
        for field in required:
            if field not in skill:
                errors.append(f"skills[{idx}] missing required field '{field}'.")
        sid = str(skill.get("id", "")).strip()
        if sid:
            if sid in seen_ids:
                errors.append(f"Duplicate skill id '{sid}'.")
            seen_ids.add(sid)
        score = skill.get("score")
        if not isinstance(score, int) or not (0 <= score <= 100):
            errors.append(f"skills[{idx}] ('{sid}') score must be an integer 0..100.")
        labels = skill.get("labels")
        if not isinstance(labels, list) or len(labels) == 0:
            errors.append(f"skills[{idx}] ('{sid}') labels must be a non-empty list.")
        repo = str(skill.get("repo", ""))
        if not repo.startswith("https://"):
            errors.append(f"skills[{idx}] ('{sid}') repo must start with https://.")
    return errors


def load_registry(
    registry_path: Path,
    local_path: Optional[Path] = None,
) -> list[dict[str, Any]]:
    """Load public registry and merge optional local overrides/private skills."""
    raw = json.loads(Path(registry_path).read_text(encoding="utf-8"))
    by_id: dict[str, dict[str, Any]] = {
        s["id"]: dict(s) for s in raw.get("skills", []) if isinstance(s, dict) and s.get("id")
    }

    override_file = local_path if local_path is not None else default_local_override_path()
    if override_file.exists():
        local_raw = json.loads(override_file.read_text(encoding="utf-8"))
        for item in local_raw.get("skills", []):
            if not isinstance(item, dict) or not item.get("id"):
                continue
            sid = item["id"]
            if sid in by_id:
                by_id[sid].update(item)
            else:
                by_id[sid] = dict(item)

    return list(by_id.values())


def query_skills(
    skills: Iterable[dict[str, Any]],
    *,
    category: Optional[str] = None,
    subcategory: Optional[str] = None,
    labels: Optional[Iterable[str]] = None,
    min_score: int = 0,
    default_only: bool = False,
    limit: Optional[int] = None,
) -> list[dict[str, Any]]:
    """Filter skills by category, subcategory, labels, and score, sorted by score DESC."""
    wanted_labels = {lbl.strip().lower() for lbl in (labels or []) if lbl and lbl.strip()}
    cat_norm = category.strip().lower() if category else None
    sub_norm = subcategory.strip().lower() if subcategory else None

    matched: list[dict[str, Any]] = []
    for s in skills:
        if default_only and not bool(s.get("default", False)):
            continue
        if int(s.get("score", 0)) < min_score:
            continue
        if cat_norm and str(s.get("category", "")).strip().lower() != cat_norm:
            continue
        if sub_norm and str(s.get("subcategory", "")).strip().lower() != sub_norm:
            continue
        if wanted_labels:
            skill_labels = {str(l).strip().lower() for l in s.get("labels", [])}
            if not (skill_labels & wanted_labels):
                continue
        matched.append(s)

    matched.sort(key=lambda x: (-int(x.get("score", 0)), str(x.get("name", "")).lower()))
    if limit is not None and limit > 0:
        return matched[:limit]
    return matched


def _default_git_runner(args: list[str], cwd: Optional[Path] = None) -> None:
    subprocess.run(args, cwd=cwd, check=True, timeout=60, capture_output=True, text=True)


def resolve_skill(
    skill: dict[str, Any],
    *,
    cache_dir: Optional[Path] = None,
    ttl_seconds: int = DEFAULT_TTL_SECONDS,
    git_runner: Callable[..., None] = _default_git_runner,
) -> Path:
    """Clone or TTL-refresh a skill repository and return the target skill file path."""
    root = cache_dir if cache_dir is not None else default_cache_dir()
    root.mkdir(parents=True, exist_ok=True)
    repo_dir = root / skill["id"]
    stamp_file = repo_dir / ".last_sync"
    track = str(skill.get("track") or "main")

    if not (repo_dir / ".git").exists():
        git_runner(["git", "clone", "--depth", "1", "--branch", track, skill["repo"], str(repo_dir)])
        stamp_file.write_text(str(time.time()), encoding="utf-8")
    else:
        stale = True
        if stamp_file.exists():
            try:
                stale = (time.time() - float(stamp_file.read_text(encoding="utf-8").strip())) > ttl_seconds
            except ValueError:
                stale = True
        if stale:
            git_runner(["git", "-C", str(repo_dir), "pull", "--ff-only"])
            stamp_file.write_text(str(time.time()), encoding="utf-8")

    rel_path = str(skill.get("path") or "SKILL.md").lstrip("/")
    return repo_dir / rel_path


AGENT_TARGETS: dict[str, tuple[str, str]] = {
    "agy": (".gemini/config/skills", ".gemini/AGENTS.md"),
    "kiro": (".kiro/skills", ".kiro/steering/agent-skills.md"),
    "codex": (".codex/skills", ".codex/AGENTS.md"),
    "claude": (".claude/skills", ".claude/CLAUDE.md"),
}

BOOTSTRAP_MARKER = "<!-- didico-agent-skills:bootstrap -->"
BOOTSTRAP_RULE = f"""{BOOTSTRAP_MARKER}
## Dynamic Agent Skills
When working on specialized tasks (frontend/UX, API security, browser QA, architecture diagrams), query the skill index on demand:
`agent-skills search --labels <label1,label2> --min-score 85`
`agent-skills resolve <skill_id>`
"""


def bootstrap_agents(
    skills: Iterable[dict[str, Any]],
    *,
    targets: Optional[Iterable[str]] = None,
    home_dir: Optional[Path] = None,
    cache_dir: Optional[Path] = None,
    git_runner: Callable[..., None] = _default_git_runner,
) -> dict[str, list[str]]:
    """Install default skills and dynamic-discovery rules for agy, kiro, codex, and claude."""
    home = home_dir if home_dir is not None else Path.home()
    selected = list(targets) if targets else list(AGENT_TARGETS.keys())
    if "all" in selected:
        selected = list(AGENT_TARGETS.keys())

    defaults = query_skills(skills, default_only=True)
    resolved_dirs: dict[str, Path] = {}
    for s in defaults:
        resolved_file = resolve_skill(s, cache_dir=cache_dir, git_runner=git_runner)
        resolved_dirs[s["id"]] = resolved_file.parent

    summary: dict[str, list[str]] = {}
    for target in selected:
        if target not in AGENT_TARGETS:
            continue
        skills_rel, rule_rel = AGENT_TARGETS[target]
        skills_dir = home / skills_rel
        rule_file = home / rule_rel
        skills_dir.mkdir(parents=True, exist_ok=True)
        rule_file.parent.mkdir(parents=True, exist_ok=True)

        installed: list[str] = []
        for sid, src_dir in resolved_dirs.items():
            dest = skills_dir / sid
            if dest.is_symlink() or dest.exists():
                if dest.is_symlink():
                    dest.unlink()
                else:
                    continue
            dest.symlink_to(src_dir)
            installed.append(sid)

        existing_rule = rule_file.read_text(encoding="utf-8") if rule_file.exists() else ""
        if BOOTSTRAP_MARKER not in existing_rule:
            prefix = f"{existing_rule.rstrip()}\n\n" if existing_rule.strip() else ""
            rule_file.write_text(prefix + BOOTSTRAP_RULE, encoding="utf-8")

        summary[target] = installed

    return summary

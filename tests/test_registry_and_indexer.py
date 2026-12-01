import json
from pathlib import Path

from didico_agent_skills.indexer import (
    load_registry,
    query_skills,
    resolve_skill,
    validate_registry_data,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_public_registry_is_valid():
    data = json.loads((REPO_ROOT / "registry.json").read_text(encoding="utf-8"))
    errors = validate_registry_data(data)
    assert errors == [], f"Registry validation errors: {errors}"


def test_load_registry_merges_local_overrides(tmp_path: Path):
    reg = tmp_path / "registry.json"
    reg.write_text(
        json.dumps(
            {
                "version": "1.0.0",
                "skills": [
                    {
                        "id": "obscura",
                        "name": "Obscura",
                        "category": "QA",
                        "subcategory": "Tools",
                        "score": 92,
                        "labels": ["browser"],
                        "description": "Fast Rust headless browser.",
                        "repo": "https://github.com/h4ckf0r0day/obscura",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    local = tmp_path / "local.json"
    local.write_text(
        json.dumps(
            {
                "skills": [
                    {"id": "obscura", "score": 98, "default": True},
                    {
                        "id": "custom-api",
                        "name": "Custom API",
                        "category": "Backend",
                        "subcategory": "Security",
                        "score": 90,
                        "labels": ["api", "curl"],
                        "description": "Private API security checklist.",
                        "repo": "https://github.com/example/custom-api",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    skills = load_registry(reg, local_path=local)
    by_id = {s["id"]: s for s in skills}
    assert by_id["obscura"]["score"] == 98
    assert by_id["obscura"]["default"] is True
    assert "custom-api" in by_id


def test_query_skills_filters_and_sorts_by_score_desc():
    skills = load_registry(REPO_ROOT / "registry.json", local_path=REPO_ROOT / "nonexistent.json")
    qa = query_skills(skills, category="QA", subcategory="Tools")
    assert len(qa) == 1
    assert qa[0]["id"] == "obscura"

    ux = query_skills(skills, labels=["ux", "diagrams"], min_score=90)
    assert [s["id"] for s in ux] == ["ui-ux-pro-max", "archify"]


def test_resolve_skill_uses_ttl_cache_without_network(tmp_path: Path):
    calls: list[list[str]] = []

    def fake_git(args: list[str], cwd=None):
        calls.append(args)
        if args[1] == "clone":
            target = Path(args[-1])
            (target / ".git").mkdir(parents=True, exist_ok=True)
            (target / "SKILL.md").write_text("# Obscura", encoding="utf-8")

    skill = {
        "id": "obscura",
        "repo": "https://github.com/h4ckf0r0day/obscura",
        "path": "SKILL.md",
        "track": "main",
    }

    p1 = resolve_skill(skill, cache_dir=tmp_path, ttl_seconds=3600, git_runner=fake_git)
    assert p1.exists()
    assert len(calls) == 1

    # Second call within TTL must hit local cache without running git pull
    p2 = resolve_skill(skill, cache_dir=tmp_path, ttl_seconds=3600, git_runner=fake_git)
    assert p2 == p1
    assert len(calls) == 1

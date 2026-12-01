"""CLI entrypoint for querying and resolving skills from didico-agent-skills."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .indexer import AGENT_TARGETS, bootstrap_agents, load_registry, query_skills, resolve_skill


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agent-skills", description="Query and resolve agent skills by category, labels, and score.")
    parser.add_argument("--registry", type=Path, default=Path(__file__).resolve().parents[2] / "registry.json")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_search = sub.add_parser("search", help="Search and rank skills.")
    p_search.add_argument("--category", default=None)
    p_search.add_argument("--subcategory", default=None)
    p_search.add_argument("--labels", default="", help="Comma-separated labels")
    p_search.add_argument("--min-score", type=int, default=0)
    p_search.add_argument("--default-only", action="store_true")
    p_search.add_argument("--limit", type=int, default=None)

    p_resolve = sub.add_parser("resolve", help="Clone/refresh a skill and print its local file path.")
    p_resolve.add_argument("skill_id")

    p_boot = sub.add_parser("bootstrap", help="Install default skills and dynamic-discovery rules for AI agents.")
    p_boot.add_argument(
        "--target",
        default="all",
        help=f"Comma-separated targets ({', '.join(AGENT_TARGETS.keys())}, or all).",
    )

    args = parser.parse_args(argv)
    skills = load_registry(args.registry)

    if args.cmd == "search":
        labels = [l.strip() for l in args.labels.split(",") if l.strip()]
        results = query_skills(
            skills,
            category=args.category,
            subcategory=args.subcategory,
            labels=labels,
            min_score=args.min_score,
            default_only=args.default_only,
            limit=args.limit,
        )
        print(json.dumps(results, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "resolve":
        match = next((s for s in skills if s["id"] == args.skill_id), None)
        if not match:
            raise SystemExit(f"Skill '{args.skill_id}' not found in registry.")
        path = resolve_skill(match)
        print(str(path))
        return 0

    if args.cmd == "bootstrap":
        targets = [t.strip().lower() for t in args.target.split(",") if t.strip()]
        summary = bootstrap_agents(skills, targets=targets)
        print(json.dumps(summary, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())

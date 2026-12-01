"""Open, label-driven skill registry and lazy resolver for AI agents."""

from .indexer import load_registry, query_skills, resolve_skill, validate_registry_data

__all__ = [
    "load_registry",
    "query_skills",
    "resolve_skill",
    "validate_registry_data",
]

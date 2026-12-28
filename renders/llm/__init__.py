"""LLM wrapper, offline template fallback and scene generation helpers."""

from renders.llm.schema import (
    DENSITIES,
    BlockoutGroup,
    BlockoutObject,
    BlockoutSpec,
    SceneBrief,
    ScenePick,
    SceneRecommendation,
    SchemaError,
    validate_blockout_spec,
    validate_brief,
    validate_recommendation,
)

__all__ = [
    "DENSITIES",
    "BlockoutGroup",
    "BlockoutObject",
    "BlockoutSpec",
    "SceneBrief",
    "ScenePick",
    "SceneRecommendation",
    "SchemaError",
    "validate_blockout_spec",
    "validate_brief",
    "validate_recommendation",
]

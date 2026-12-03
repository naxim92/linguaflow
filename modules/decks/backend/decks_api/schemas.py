"""Request bodies from docs/modules/decks/openapi.yaml.

Strict models: unknown properties and type coercion are rejected, so schema
violations surface as ``422 VALIDATION_ERROR``.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, field_validator

_STRICT = ConfigDict(extra="forbid", strict=True)

FilterValue = Annotated[StrictStr, Field(min_length=1)]


def _unique(values: list[str] | None) -> list[str] | None:
    if values is not None and len(set(values)) != len(values):
        raise ValueError("items must be unique")
    return values


class SessionFilters(BaseModel):
    model_config = _STRICT

    tags: list[FilterValue] | None = None
    parts_of_speech: list[FilterValue] | None = None

    _unique_tags = field_validator("tags")(_unique)
    _unique_parts_of_speech = field_validator("parts_of_speech")(_unique)


class CreateSessionRequest(BaseModel):
    model_config = _STRICT

    filters: SessionFilters | None = None


class SubmitAnswerRequest(BaseModel):
    model_config = _STRICT

    answer: Annotated[StrictStr, Field(max_length=5000)]


class SetRatingRequest(BaseModel):
    model_config = _STRICT

    value: Annotated[StrictInt, Field(ge=1, le=5)]

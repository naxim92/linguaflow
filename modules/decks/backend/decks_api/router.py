"""Decks API router.

Declares no operations yet: each endpoint is added test-first, one behavior at
a time (D-023), against docs/modules/decks/openapi.yaml.
"""

from fastapi import APIRouter

DECKS_PREFIX = "/api/v1/decks"

router = APIRouter(tags=["decks"])

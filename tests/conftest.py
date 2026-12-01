from pathlib import Path

import pytest
from ruamel.yaml import YAML


@pytest.fixture(scope="session")
def openapi_document() -> dict:
    spec_path = (
        Path(__file__).resolve().parents[1]
        / "docs"
        / "modules"
        / "decks"
        / "openapi.yaml"
    )
    yaml = YAML(typ="safe")
    yaml.allow_duplicate_keys = False
    with spec_path.open(encoding="utf-8") as stream:
        document = yaml.load(stream)
    assert isinstance(document, dict)
    return document

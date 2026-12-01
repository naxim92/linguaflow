from collections.abc import Callable
from pathlib import Path

import pytest
from ruamel.yaml import YAML

OPENAPI_PATH = (
    Path(__file__).resolve().parents[1] / "docs" / "modules" / "decks" / "openapi.yaml"
)


def _load_yaml_rejecting_duplicates(path: Path) -> object:
    yaml = YAML(typ="safe")
    yaml.allow_duplicate_keys = False
    with path.open(encoding="utf-8") as stream:
        return yaml.load(stream)


@pytest.fixture(scope="session")
def load_yaml() -> Callable[[Path], object]:
    """Loader used for the contract; duplicate mapping keys raise an error."""
    return _load_yaml_rejecting_duplicates


@pytest.fixture(scope="session")
def openapi_document() -> dict:
    document = _load_yaml_rejecting_duplicates(OPENAPI_PATH)
    assert isinstance(document, dict)
    return document

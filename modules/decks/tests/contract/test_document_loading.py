from pathlib import Path
from collections.abc import Callable

import pytest
from ruamel.yaml.constructor import DuplicateKeyError

pytestmark = pytest.mark.contract


def test_loader_rejects_duplicate_mapping_keys(
    tmp_path: Path, load_yaml: Callable[[Path], object]
) -> None:
    spec = tmp_path / "duplicate.yaml"
    spec.write_text(
        "paths:\n"
        "  /sessions:\n"
        "    post: {operationId: createSession}\n"
        "  /sessions:\n"
        "    get: {operationId: listSessions}\n",
        encoding="utf-8",
    )

    with pytest.raises(DuplicateKeyError):
        load_yaml(spec)


def test_loader_rejects_duplicate_nested_keys(
    tmp_path: Path, load_yaml: Callable[[Path], object]
) -> None:
    spec = tmp_path / "duplicate_nested.yaml"
    spec.write_text(
        "components:\n"
        "  schemas:\n"
        "    SetRatingRequest:\n"
        "      type: object\n"
        "      type: array\n",
        encoding="utf-8",
    )

    with pytest.raises(DuplicateKeyError):
        load_yaml(spec)


def test_document_declares_openapi_3_1_and_base_path(openapi_document: dict) -> None:
    assert openapi_document["openapi"] == "3.1.0"
    assert [server["url"] for server in openapi_document["servers"]] == [
        "/api/v1/decks"
    ]

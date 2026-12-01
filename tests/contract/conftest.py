from collections.abc import Callable

import pytest
from openapi_schema_validator import OAS31Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

DOCUMENT_URI = "urn:linguaflow:decks:openapi"

SchemaValidatorFactory = Callable[[str], OAS31Validator]


@pytest.fixture(scope="session")
def schema_validator(openapi_document: dict) -> SchemaValidatorFactory:
    """Return a factory building OpenAPI 3.1 validators for document pointers.

    Accepts a component schema name (``"Card"``) or a JSON pointer into the
    document (``"#/paths/~1sessions/get/..."``). References inside the schema
    resolve against the complete OpenAPI document.
    """
    registry = Registry().with_resource(
        DOCUMENT_URI,
        Resource(contents=openapi_document, specification=DRAFT202012),
    )

    def factory(target: str) -> OAS31Validator:
        pointer = target if target.startswith("#") else f"#/components/schemas/{target}"
        return OAS31Validator({"$ref": f"{DOCUMENT_URI}{pointer}"}, registry=registry)

    return factory

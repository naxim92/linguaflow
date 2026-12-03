import pytest
from openapi_spec_validator import validate

pytestmark = pytest.mark.contract


def test_openapi_document_is_valid(openapi_document: dict) -> None:
    validate(openapi_document)


def test_session_creation_and_filter_lookup_use_distinct_routes(
    openapi_document: dict,
) -> None:
    paths = openapi_document["paths"]

    assert paths["/sessions"]["post"]["operationId"] == "createSession"
    assert paths["/filters"]["get"]["operationId"] == "getAvailableFilters"
    assert "post" not in paths["/filters"]


def test_session_filters_include_tags_and_parts_of_speech(
    openapi_document: dict,
) -> None:
    schemas = openapi_document["components"]["schemas"]

    assert set(schemas["SessionFilters"]["properties"]) == {
        "tags",
        "parts_of_speech",
    }
    assert set(schemas["AvailableFilters"]["properties"]) == {
        "tags",
        "parts_of_speech",
    }


def test_empty_answer_is_allowed_by_the_request_schema(
    openapi_document: dict,
) -> None:
    answer_schema = openapi_document["components"]["schemas"]["SubmitAnswerRequest"]
    answer_field = answer_schema["properties"]["answer"]

    assert "answer" in answer_schema["required"]
    assert "minLength" not in answer_field
    assert answer_field["maxLength"] == 5000

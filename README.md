# linguaflow

The shared planning and implementation workflow for functional modules is documented in [docs/ai-workflow/README.md](docs/ai-workflow/README.md). Start a module-planning chat with [docs/ai-workflow/new-chat-prompt.md](docs/ai-workflow/new-chat-prompt.md).

Decks API design artifacts:

- [API design and implementation notes](docs/modules/decks/api.md)
- [OpenAPI 3.1 contract](docs/modules/decks/openapi.yaml)
- [API test plan](docs/modules/decks/api-test-plan.md)

## Running tests

The repository currently has no application implementation. The runnable suite
checks the Decks OpenAPI contract, including duplicate YAML keys, route mapping,
and selected schema decisions. Install the test dependencies in a virtual
environment, then run pytest:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-test.txt
python -m pytest
```

Run only contract checks with:

```sh
python -m pytest -m contract
```

The pytest configuration also reserves `unit`, `api`, and `postgres` markers for
the domain, HTTP, and database tests described in the [test plan](docs/modules/decks/api-test-plan.md).
Those tests will become runnable when the backend and its test database setup
are implemented.

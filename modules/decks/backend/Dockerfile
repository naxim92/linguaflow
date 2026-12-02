# Decks API image (backend only). Build context: modules/decks/backend.
# Contains only requirements.txt and the decks_api package: no tests, seed
# data, .env, .venv or .git. Configuration and credentials are passed at run
# time through environment variables (see the root compose.yaml).
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY decks_api ./decks_api

RUN useradd --system --uid 10001 --no-create-home decks
USER decks

ENV PYTHONPATH=/app
EXPOSE 8000

# JSON logs come from decks_api.main; Uvicorn's access log is replaced by
# the decks_api.access record.
CMD ["uvicorn", "decks_api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

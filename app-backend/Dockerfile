FROM python:3.12-slim-bookworm AS build
COPY --from=ghcr.io/astral-sh/uv:0.7.21 /uv /usr/local/bin/uv

ENV UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY app-backend/pyproject.toml app-backend/uv.lock ./
ARG VERTEX_ENABLE_SEMANTIC=0
RUN if [ "$VERTEX_ENABLE_SEMANTIC" = "1" ]; then uv sync --locked --no-dev --no-install-project --extra semantic; else uv sync --locked --no-dev --no-install-project; fi
RUN .venv/bin/python -m nltk.downloader --exit-on-error \
    -d /app/.nltk_data stopwords wordnet punkt_tab averaged_perceptron_tagger_eng

FROM python:3.12-slim-bookworm AS runtime

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 vertex \
    && useradd --uid 10001 --gid vertex --no-create-home --shell /usr/sbin/nologin vertex

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/tmp/vertex-huggingface
WORKDIR /app
COPY --from=build /app/.venv ./.venv
COPY --from=build --chown=10001:10001 /app/.nltk_data ./.nltk_data
COPY app-backend/app ./app

RUN chmod -R go-w /app/.nltk_data && mkdir /app/collections && chown 10001:10001 /app/collections
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

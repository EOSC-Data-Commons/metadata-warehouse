FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

COPY ./pyproject.toml ./uv.lock /code/

WORKDIR /code
ENV UV_LINK_MODE=copy
RUN uv sync --frozen --no-dev

COPY ./src /code/src
COPY ./config /code/config

# Alembic migrations ship with the image so deployments can run
# `alembic upgrade head` (from /code) with the exact revisions matching the code.
COPY ./alembic.ini /code/alembic.ini
COPY ./alembic /code/alembic

WORKDIR /code/src
ENV PATH="/code/.venv/bin:$PATH"

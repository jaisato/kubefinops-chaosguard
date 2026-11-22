FROM ghcr.io/astral-sh/uv:0.9.11 AS uv
FROM python:3.12-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev && useradd --uid 10001 --create-home gateway
USER 10001
ENV PATH="/app/.venv/bin:${PATH}" PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "kubefinops.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]

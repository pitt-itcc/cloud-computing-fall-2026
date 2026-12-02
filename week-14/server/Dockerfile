# Same image runs locally (compose), on Lambda, on ECS, or on K8s.
# On Lambda, the Web Adapter extension turns Lambda invokes into plain HTTP requests to :8080.
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS build
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

FROM python:3.13-slim-bookworm
COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:1.0.0 /lambda-adapter /opt/extensions/lambda-adapter
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY server.py db.py schedule.json ./
ENV PATH="/app/.venv/bin:$PATH" PORT=8080 AWS_LWA_PORT=8080 PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["python", "server.py", "--http"]

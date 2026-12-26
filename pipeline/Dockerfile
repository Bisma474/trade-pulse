# syntax=docker/dockerfile:1
# Spark needs Linux and Java, so the pipeline runs in this image.
FROM python:3.11-slim-bookworm

# The same version and checksum are in .github/workflows/ci.yml.
ARG JDBC_VERSION=42.7.15
ARG JDBC_SHA256=9776fca62dfc84f312d5c1aff9791f6f3cf56d518a8eca4a3a8dca7a95ef8881

# procps provides `ps`, which Spark's start scripts call.
RUN apt-get update \
    && apt-get install -y --no-install-recommends openjdk-17-jre-headless procps \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.12.19 /uv /usr/local/bin/uv

# The packages live outside /app, so mounting the code over /app does not hide them.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    PATH=/opt/venv/bin:$PATH \
    PYTHONPATH=/app/api:/app \
    PG_JDBC_JAR=/opt/postgresql.jar

WORKDIR /app
COPY pyproject.toml uv.lock ./
# The cache mount keeps downloads between builds, and out of the image.
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --group pipeline --no-install-project

# --chmod because a downloaded file is otherwise readable by root only.
ADD --chmod=644 --checksum=sha256:${JDBC_SHA256} \
    https://repo1.maven.org/maven2/org/postgresql/postgresql/${JDBC_VERSION}/postgresql-${JDBC_VERSION}.jar \
    /opt/postgresql.jar

COPY . .
RUN useradd --create-home pipeline && mkdir -p data && chown pipeline data
USER pipeline

CMD ["python", "-m", "pipeline.run"]

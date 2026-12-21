FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --group dbt --no-install-project

COPY README.md ./
COPY src ./src
COPY dbt ./dbt 
RUN uv sync --locked --no-dev --group dbt 

ENV PATH="/app/.venv/bin:$PATH"
CMD ["python", "src/swiss_rail_punctuality/daily.py"] 

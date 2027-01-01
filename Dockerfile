# One image for the dashboard and for Airflow. docker-compose.yml starts both.
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.11.32 /uv /usr/local/bin/

WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --all-extras --no-install-project
COPY . .
RUN uv sync --locked --no-dev --all-extras

ENV PATH="/app/.venv/bin:$PATH"
CMD ["streamlit", "run", "signaldeck/dashboard.py", "--server.address=0.0.0.0"]

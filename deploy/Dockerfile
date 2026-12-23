FROM python:3.12-slim
RUN pip install --no-cache-dir uv && useradd -m gateway
WORKDIR /srv
COPY pyproject.toml uv.lock ./
COPY src src
COPY config config
COPY migrations migrations
RUN uv sync --frozen --no-dev && mkdir -p /data && chown gateway /data
USER gateway
ENV GATEWAY_DB=/data/gateway.db PYTHONUTF8=1
EXPOSE 8080
# One worker only: calls live in process memory and the ledger is one SQLite file.
CMD ["/srv/.venv/bin/python", "-m", "uvicorn", "boat_agent.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080", "--workers", "1", "--no-access-log"]

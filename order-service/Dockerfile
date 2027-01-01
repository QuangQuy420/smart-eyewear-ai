# Dockerfile — order-service (Python + FastAPI)
FROM python:3.11-slim

# curl: the Compose healthcheck calls GET /health with it.
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN chmod +x entrypoint.sh
EXPOSE 3003

# Applies pending Alembic migrations before the app starts (see entrypoint.sh).
ENTRYPOINT ["./entrypoint.sh"]
# One worker, because it also runs the consumers and the jobs. Open requests get 2 s at shutdown, so
# that these can finish too before Docker kills the container (10 s).
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-3003} --timeout-graceful-shutdown 2"]

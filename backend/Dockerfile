# Builds the FulfillIQ API and the mock Loyalty service from the same code.
# docker-compose (infra/docker-compose.yml) chooses which one to run.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 8000

# Run migrations first, then start the API. The container only listens inside Docker;
# Traefik (the existing HTTPS proxy on the VPS) is what the internet reaches.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers"]

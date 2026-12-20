FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 ANONYMIZED_TELEMETRY=False
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --disable-pip-version-check --timeout 60 --retries 5 -r requirements.txt
RUN useradd --create-home --uid 10001 bridge && mkdir /app/data && chown bridge /app/data
COPY . .
USER bridge
CMD ["sh","-ec","alembic upgrade head && exec uvicorn main:app --host 0.0.0.0 --port 8000 --no-proxy-headers --no-access-log"]

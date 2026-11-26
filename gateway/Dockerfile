FROM python:3.12.7-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY seed.py .
COPY seed_data/ ./seed_data/

# Non-root runtime user; /data holds the SQLite DB (volume).
RUN useradd --uid 10001 --no-create-home appuser \
 && mkdir -p /data && chown appuser /data
USER appuser

EXPOSE 8080
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080", "--no-server-header", "--no-proxy-headers"]

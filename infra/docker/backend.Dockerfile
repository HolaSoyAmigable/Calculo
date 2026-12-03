FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    libexpat1 \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY hydrology-engine /app/hydrology-engine
COPY backend /app/backend

RUN pip install --upgrade pip \
    && pip install -e /app/hydrology-engine \
    && pip install -e /app/backend

WORKDIR /app/backend
EXPOSE 8000

FROM python:3.12-slim

WORKDIR /srv
RUN pip install --no-cache-dir fastapi==0.165.0 uvicorn==0.54.0 httpx==0.29.0
COPY . .

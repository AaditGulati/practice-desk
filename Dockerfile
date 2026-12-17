# Practice Desk — API + worker image (serves built SPA)
FROM node:22-bookworm AS frontend-build
WORKDIR /fe
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install
COPY frontend/ ./
RUN npm run build

FROM python:3.11-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-eng \
    libgl1 \
    libglib2.0-0 \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend/ /app/backend/
COPY scripts/seed_demo.py scripts/start.sh /app/scripts/
COPY --from=frontend-build /fe/dist /app/backend/app/static
RUN sed -i 's/\r$//' /app/scripts/start.sh && chmod +x /app/scripts/start.sh

ENV PYTHONPATH=/app/backend
ENV STORAGE_DIR=/data/storage
ENV TESSERACT_CMD=/usr/bin/tesseract

WORKDIR /app/backend
EXPOSE 8000

CMD ["/app/scripts/start.sh"]

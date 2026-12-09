# Server/Linux option (CPU). Build from the project root:  docker build -f packaging/Dockerfile -t gts-transcriber .
FROM node:22-slim AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm install
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/ backend/
COPY --from=ui /ui/dist frontend/dist
ENV GTS_DATA_DIR=/data
VOLUME /data
EXPOSE 8765
WORKDIR /app/backend
# 0.0.0.0 inside the container only; docker-compose publishes it on 127.0.0.1
CMD ["python", "-c", "import uvicorn; from app.api.server import app; uvicorn.run(app, host='0.0.0.0', port=8765)"]

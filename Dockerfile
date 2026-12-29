# The whole app in one container: the API also serves the built web app.
#   docker build -t spds .  &&  docker run -p 127.0.0.1:8000:8000 spds   ->  http://localhost:8000
# There is no authentication: do not publish the port beyond this machine (api/docs/security-review.md).
# Mock detector by default. Real YOLO: build with --build-arg YOLO=1 (CPU torch, ~1 GB) and mount the weights, they are never in this image (Dockerfile.bundle adds them for the company package):
#   docker run -p 127.0.0.1:8000:8000 -e DETECTOR=yolo -e MODEL_PATH=/models/best.pt -v ./models:/models:ro spds-yolo
# Data in RAM unless SUPABASE_URL + SUPABASE_SECRET_KEY are passed at run time (--env-file api/.env).
FROM node:24-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
# --mode demo: the web calls the API on its own origin (see web/vite.config.ts)
RUN npx vite build --mode demo --outDir /site

FROM python:3.12-slim
# OPENCV_IO_MAX_IMAGE_PIXELS: refuse photos over 100 MP (decompression bombs).
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 OPENCV_IO_MAX_IMAGE_PIXELS=100000000 \
    DEMO_MEMORY=true SPDS_SITE=/site YOLO_CONFIG_DIR=/tmp/Ultralytics
WORKDIR /app
COPY api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ARG YOLO=0
COPY api/requirements-model.txt .
RUN if [ "$YOLO" = 1 ]; then \
      pip install --no-cache-dir torch==2.15.0 torchvision==0.29.2 --index-url https://download.pytorch.org/whl/cpu \
      && pip install --no-cache-dir -r requirements-model.txt; fi
COPY api/app ./app
COPY --from=web /site /site
RUN useradd --system --uid 10001 appuser
USER appuser
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

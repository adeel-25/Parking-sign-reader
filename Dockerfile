# ParkScan backend for Google Cloud Run
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    YOLO_CONFIG_DIR=/tmp/Ultralytics

# System libraries needed by OpenCV and PaddlePaddle
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# CPU-only PyTorch (much smaller than the default GPU version)
RUN pip install torch==2.15.0 torchvision==0.29.2 \
    --index-url https://download.pytorch.org/whl/cpu

COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt

# Download the PaddleOCR models during the build, not on the first scan
RUN python -c "from paddleocr import PaddleOCR; PaddleOCR(lang='en', enable_mkldnn=False, use_doc_orientation_classify=False, use_doc_unwarping=False, use_textline_orientation=False)"

COPY backend/ backend/
COPY ocr-testing/parking_sign_v9_best.pt ocr-testing/parking_sign_v9_best.pt

# Cloud Run provides the PORT variable (8080 by default)
CMD exec uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8080}

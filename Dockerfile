# ParkScan backend (runs on AWS Lambda; also works on Cloud Run or any Docker host)
FROM python:3.11-slim

# Lets the normal FastAPI/uvicorn server run on AWS Lambda.
# It does nothing when the image runs anywhere else.
COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:0.9.1 /lambda-adapter /opt/extensions/lambda-adapter

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HOME=/tmp \
    YOLO_CONFIG_DIR=/tmp/Ultralytics \
    MPLCONFIGDIR=/tmp/matplotlib \
    PADDLE_PDX_CACHE_HOME=/opt/paddlex \
    PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True \
    PORT=8080 \
    AWS_LWA_PORT=8080 \
    AWS_LWA_READINESS_CHECK_PATH=/ \
    AWS_LWA_ASYNC_INIT=true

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

# Download the PaddleOCR models during the build, not on the first scan.
# They are saved in /opt/paddlex because Lambda can only read (not write) outside /tmp.
RUN python -c "from paddleocr import PaddleOCR; PaddleOCR(lang='en', enable_mkldnn=False, use_doc_orientation_classify=False, use_doc_unwarping=False, use_textline_orientation=False)" \
    && chmod -R a+rX /opt/paddlex

COPY backend/ backend/
COPY ocr-testing/parking_sign_v9_best.pt ocr-testing/parking_sign_v9_best.pt

# Start the server on port 8080
CMD exec uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8080}

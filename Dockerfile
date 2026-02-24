FROM python:3.10-slim

# Suppress MediaPipe GPU probe noise at startup
ENV MEDIAPIPE_DISABLE_GPU=1

# System deps for OpenCV + X11 forwarding
RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 \
    libsm6 \
    libxrender1 \
    libxext6 \
    libgl1 \
    v4l-utils \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Persist database and reports outside the container layer
VOLUME /app/data

EXPOSE 5000

ENV DISPLAY=:0

# Health check – polls the /api/health endpoint every 30 s
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:5000/api/health || exit 1

CMD ["python", "main.py"]

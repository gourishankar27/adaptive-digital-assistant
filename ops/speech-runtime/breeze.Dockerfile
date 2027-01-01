# Breeze TTS 2 for the Windows app. The model stays in a Docker volume, not in this image.
FROM python:3.12.16-slim
RUN apt-get update && apt-get install -y --no-install-recommends build-essential libsndfile1 sox \
    && rm -rf /var/lib/apt/lists/*
COPY breeze-requirements.txt .
RUN pip install --no-cache-dir -r breeze-requirements.txt --extra-index-url https://download.pytorch.org/whl/cu128

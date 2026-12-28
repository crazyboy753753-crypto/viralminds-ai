FROM python:3.12-slim

# ffmpeg is required for the reel pipeline; fonts for Indic scripts
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg fonts-lohit-deva fonts-lohit-taml fonts-lohit-telu fonts-lohit-beng-bengali \
    fonts-lohit-gujr fonts-lohit-guru fonts-lohit-orya fonts-lohit-knda fonts-lohit-mlym \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN mkdir -p media/reels media/thumbs media/audio media/images media/.tmp

ENV DISABLE_SCHEDULER=0
EXPOSE 8000

# Single worker: the in-process 7AM scheduler must not run twice.
CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]

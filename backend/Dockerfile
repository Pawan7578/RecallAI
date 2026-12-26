FROM python:3.11-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 HF_HOME=/tmp/hf_cache
# ffmpeg is required by yt-dlp for audio extraction; deno is required by yt-dlp-ejs for YouTube JS challenges
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg curl unzip && rm -rf /var/lib/apt/lists/* \
    && curl -fsSL https://deno.land/install.sh | DENO_INSTALL=/usr/local sh
# CPU-only PyTorch keeps the image far smaller than the default CUDA build.
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt requirements-eval.txt ./
ARG WITH_EVAL=1
RUN pip install -r requirements.txt && if [ "$WITH_EVAL" = "1" ]; then pip install -r requirements-eval.txt; fi
COPY . .
# Ensure non-root container platforms (e.g. Hugging Face Spaces UID 1000) can write uploads, Chroma, and HF cache
RUN mkdir -p /app/data /tmp/hf_cache && chmod -R 777 /app/data /tmp/hf_cache
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.getenv(\"PORT\", \"8000\")}/health')"
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

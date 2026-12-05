FROM node:24-bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    NODE_ENV=production \
    HOST=0.0.0.0 \
    PORT=3456 \
    STUDIO_VOLUME_DIR=/data

# Install FFmpeg, Python 3, crisp Linux fonts, and Pillow/NumPy/Edge-TTS
RUN apt-get update && apt-get install -y --no-install-recommends \
      ffmpeg \
      python3 \
      python3-pip \
      python3-pil \
      python3-numpy \
      fonts-dejavu-core \
      fonts-liberation \
      ca-certificates \
      curl \
    && pip3 install --no-cache-dir --break-system-packages edge-tts \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy application source, skills, sfxwright, and bundled 62 world flag emblems
COPY package.json server.mjs factory-worker.mjs cloud-entrypoint.mjs studio-cli.mjs ./
COPY lib ./lib
COPY public ./public
COPY scripts ./scripts
COPY tools ./tools
COPY .agents ./.agents
COPY data/world-flags-pack.json ./data/world-flags-pack.json
COPY storage/emblems ./storage/emblems

# Prepare persistent data directories (attach a Railway Volume mounted at /data for persistence)
RUN mkdir -p /data/data /data/storage/uploads /data/storage/outputs /data/storage/thumbs /data/storage/emblems /data/logs

EXPOSE 3456

HEALTHCHECK --interval=30s --timeout=8s --start-period=15s --retries=3 \
  CMD curl -fsS "http://127.0.0.1:${PORT:-3456}/api/health" || exit 1

CMD ["node", "cloud-entrypoint.mjs"]

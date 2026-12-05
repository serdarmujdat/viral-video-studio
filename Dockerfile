FROM node:24-bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    NODE_ENV=production \
    HOST=0.0.0.0 \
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

# Prepare persistent volume mount point (attach Railway Volume at /data from dashboard — do NOT use VOLUME in Dockerfile)
RUN mkdir -p /data/data /data/storage/uploads /data/storage/outputs /data/storage/thumbs /data/storage/emblems /data/logs

EXPOSE 3456

CMD ["node", "cloud-entrypoint.mjs"]

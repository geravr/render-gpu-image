FROM node:22-bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive \
    NVIDIA_DRIVER_CAPABILITIES=all \
    DO_NOT_TRACK=1 \
    HYPERFRAMES_NO_TELEMETRY=1

# HyperFrames renders with its own chrome-headless-shell, so only the libraries
# that binary loads are installed, not Debian's Chromium. The dpkg purge drops
# Mesa's software drivers and LLVM, which ffmpeg pulls in and a render never
# loads: on a GPU host the NVIDIA libraries are mounted by the container runtime,
# and without a GPU Chrome uses its bundled SwiftShader.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl ffmpeg python3 python3-numpy python3-venv \
      fonts-noto fonts-noto-color-emoji libvulkan1 libegl1 libgl1 \
      libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libxkbcommon0 libxcomposite1 libxdamage1 \
      libxfixes3 libxrandr2 libgbm1 libasound2 libpango-1.0-0 libcairo2 libdbus-1-3 libexpat1 libx11-6 libxcb1 libxext6 \
 && dpkg --purge --force-depends libgl1-mesa-dri libllvm15 libz3-4 \
 && rm -rf /var/lib/apt/lists/* /usr/share/doc /usr/share/man

RUN npm i -g hyperframes@0.10.63 && hyperframes browser ensure && npm cache clean --force

RUN curl -fsSL https://github.com/runpod/runpodctl/releases/latest/download/runpodctl-linux-amd64.tar.gz \
 | tar xz -C /usr/local/bin runpodctl

# Serverless receiver, in its own venv so renders keep using the system python.
RUN python3 -m venv /opt/handler/venv \
 && /opt/handler/venv/bin/pip install --no-cache-dir runpod==2.5.0 \
 && /opt/handler/venv/bin/pip uninstall -y pip
COPY handler.py /opt/handler/
COPY --chmod=755 start.sh /usr/local/bin/start.sh

WORKDIR /work
CMD ["start.sh"]

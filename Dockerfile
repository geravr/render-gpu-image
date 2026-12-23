FROM node:22-bookworm-slim
ENV DEBIAN_FRONTEND=noninteractive NVIDIA_DRIVER_CAPABILITIES=all DO_NOT_TRACK=1 HYPERFRAMES_NO_TELEMETRY=1
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl ffmpeg python3 python3-numpy \
      fonts-noto fonts-noto-color-emoji chromium libvulkan1 libegl1 libgl1 \
 && rm -rf /var/lib/apt/lists/*
RUN npm i -g hyperframes@0.10.63 && hyperframes browser ensure && npm cache clean --force
RUN curl -fsSL https://github.com/runpod/runpodctl/releases/latest/download/runpodctl-linux-amd64.tar.gz \
 | tar xz -C /usr/local/bin runpodctl
WORKDIR /work
CMD ["sleep", "infinity"]

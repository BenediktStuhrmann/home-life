# Built by the Home Assistant Supervisor with this folder as build context.
# The base image is multi-arch, so no BUILD_FROM argument or build.yaml is needed.
FROM python:3.13-slim

# HOME_LIFE_PORT comes from config.yaml. Only the ingress proxy may connect,
# because Home Assistant handles the login. The Supervisor writes the options file.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HOME_LIFE_HOST=0.0.0.0 \
    HOME_LIFE_DATA_DIR=/data \
    HOME_LIFE_ALLOWED_CLIENTS=172.30.32.2 \
    HOME_LIFE_OPTIONS_FILE=/data/options.json

WORKDIR /app
COPY app/requirements.txt .
RUN pip install --no-cache-dir --root-user-action=ignore -r requirements.txt
COPY app/home_life home_life

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
    CMD ["python", "-c", "import os, urllib.request as r; r.urlopen('http://127.0.0.1:' + os.environ['HOME_LIFE_PORT'] + '/health', timeout=4)"]

CMD ["python", "-m", "home_life"]

# Supplied by the Supervisor at build time.
ARG BUILD_ARCH
ARG BUILD_VERSION
LABEL io.hass.type="app" \
      io.hass.arch="${BUILD_ARCH}" \
      io.hass.version="${BUILD_VERSION}"

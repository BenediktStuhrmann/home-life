FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HOME_LIFE_HOST=0.0.0.0 \
    HOME_LIFE_PORT=8099 \
    HOME_LIFE_DATA_DIR=/data

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --root-user-action=ignore -r requirements.txt
COPY src/home_life home_life

# A new named volume inherits this ownership.
RUN useradd --system --uid 1000 home-life && install -d -o home-life /data
USER home-life
VOLUME /data
EXPOSE 8099

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --start-interval=1s \
    CMD ["python", "-c", "import os, urllib.request as r; r.urlopen('http://127.0.0.1:' + os.environ['HOME_LIFE_PORT'] + '/health', timeout=4)"]

CMD ["python", "-m", "home_life"]

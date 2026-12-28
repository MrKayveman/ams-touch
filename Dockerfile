FROM python:3.13-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
LABEL org.opencontainers.image.title="AMS-Touch" \
      org.opencontainers.image.description="Touch-first filament management companion for Bambu Studio" \
      org.opencontainers.image.source="https://github.com/MrKayveman/ams-touch" \
      org.opencontainers.image.url="https://mrkayveman.me/ams-touch/" \
      org.opencontainers.image.licenses="AGPL-3.0-only"
WORKDIR /app
COPY requirements.txt ./
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir -r requirements.txt \
    && useradd --system --uid 10001 --no-create-home app \
    && install -d -o 10001 -g 10001 -m 0700 /data
COPY --chown=10001:10001 ams_touch ./ams_touch
COPY LICENSE THIRD_PARTY.md VERSION ./
USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["python", "-m", "ams_touch"]
CMD ["serve"]

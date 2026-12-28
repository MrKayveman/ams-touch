FROM python:3.13-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
# Distribution defaults: validated Linux X11 GUI profile. Runtime overrides remain supported.
ENV AMS_DIRECT_SCROLL=true \
    AMS_FAST_COLOR=true \
    AMS_FAST_READBACK=true \
    AMS_ALT_SELECT=true \
    AMS_ALT_HEX=true \
    AMS_READBACK_SETTLE_SECONDS=0.5 \
    AMS_FAST_PROFILE=true \
    AMS_DIRECT_HEX_ENTRY=true \
    AMS_PROFILE_READY_POLL=true \
    AMS_QUICK_TABS=true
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

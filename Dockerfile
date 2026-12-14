FROM python:3.13-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --system --uid 10001 --no-create-home app
COPY --chown=10001:10001 ams_touch ./ams_touch
USER 10001:10001
ENTRYPOINT ["python", "-m", "ams_touch"]
CMD ["read-all"]

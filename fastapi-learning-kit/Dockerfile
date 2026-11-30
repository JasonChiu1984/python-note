FROM python:3.12-slim
WORKDIR /work
COPY dist/*.whl /tmp/wheels/
RUN python -m pip install --no-cache-dir /tmp/wheels/*.whl \
    && rm -r /tmp/wheels \
    && useradd --create-home --uid 10001 appuser
USER appuser
EXPOSE 8000
# Probe the running uvicorn process, not just "can Python import the package".
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-m", "telemetry_api.healthcheck"]
CMD ["python", "-m", "uvicorn", "telemetry_api.main:app", "--host", "0.0.0.0", "--port", "8000"]

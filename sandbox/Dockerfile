# Hardened code-execution sandbox. Run it ONLY with the runtime restrictions in docker-compose.yml
# (internal network with no egress, read-only root, tmpfs /tmp, no capabilities, pids/memory/CPU limits).
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    SANDBOX_ISOLATED=1 SANDBOX_MEMORY_MB=256
WORKDIR /srv
COPY requirements.txt .
# pip is removed afterwards so learner code cannot install anything.
RUN pip install -r requirements.txt && (pip uninstall -y pip setuptools wheel || true)
COPY sandbox_service ./sandbox_service
RUN useradd --no-create-home --uid 10002 --shell /usr/sbin/nologin runner
USER runner
EXPOSE 8100
CMD ["python", "-m", "uvicorn", "sandbox_service.main:app", "--host", "0.0.0.0", "--port", "8100", "--workers", "2"]

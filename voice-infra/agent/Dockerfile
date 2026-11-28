FROM python:3.12.15-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.9.21 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1 \
    HF_HOME=/srv/hf
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
ENV PATH="/srv/.venv/bin:$PATH"
RUN python -m livekit.agents download-files
ENV HF_HUB_OFFLINE=1
COPY agent ./agent
CMD ["python", "-m", "livekit.agents", "start", "agent/main.py"]

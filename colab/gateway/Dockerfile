# The Colab runtime in a container: the same start.py, Ollama and models on the local GPU.
FROM nvidia/cuda:12.6.3-base-ubuntu24.04
# git: uv fetches haas-asr from its repository
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl git zstd \
    && rm -rf /var/lib/apt/lists/*
COPY install_ollama.sh /tmp/
RUN sh /tmp/install_ollama.sh /usr/local && rm /tmp/install_ollama.sh
COPY --from=ghcr.io/astral-sh/uv:0.9.21 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_INSTALL_DIR=/opt/python PYTHONUNBUFFERED=1 \
    HF_HUB_DISABLE_TELEMETRY=1
WORKDIR /srv
COPY .python-version pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
ENV PATH="/srv/.venv/bin:$PATH" MODEL_CACHE_DIR=/models
COPY gateway ./gateway
COPY start.py ./
EXPOSE 8000
CMD ["python", "start.py"]

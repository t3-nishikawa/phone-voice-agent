FROM python:3.12.15-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.9.21 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
# livekit-client is served from this image, not from a CDN. The checksum is of the npm tarball,
# whose sha512 matches the registry's dist.integrity for 2.24.1.
ADD --checksum=sha256:c727f998e38079cb78ae16f9256207293e53e8cd6853f2c013c7fdd2187337d8 \
    https://registry.npmjs.org/livekit-client/-/livekit-client-2.24.1.tgz /tmp/livekit-client.tgz
RUN mkdir -p static/vendor \
    && tar -xzf /tmp/livekit-client.tgz -O package/dist/livekit-client.esm.mjs > static/vendor/livekit-client.esm.mjs \
    && rm /tmp/livekit-client.tgz
COPY app ./app
COPY static ./static
ENV PATH="/srv/.venv/bin:$PATH"
EXPOSE 8000
CMD ["uvicorn", "app.main:create_app_from_env", "--factory", "--host", "0.0.0.0", "--port", "8000"]

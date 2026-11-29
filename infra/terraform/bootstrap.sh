#!/bin/bash
# Installs pinned Docker, Compose and buildx on Amazon Linux 2023 (arm64).
# Runs as user_data on first boot, and again from infra/ops/remote-deploy.sh on every deploy, so it
# must stay a no-op once everything is installed.
set -euo pipefail

docker_rpm=docker-25.0.18-1.amzn2023.0.4
plugins=/usr/local/lib/docker/cli-plugins

install_plugin() {
  local name=$1 url=$2 sha256=$3 tmp
  echo "$sha256  $plugins/$name" | sha256sum -c --status 2>/dev/null && return 0
  tmp=$(mktemp)
  curl -fsSL -o "$tmp" "$url"
  echo "$sha256  $tmp" | sha256sum -c -
  install -D -m 0755 "$tmp" "$plugins/$name"
  rm -f "$tmp"
}

dnf install -y "$docker_rpm"
# Compose v5 builds only with buildx 0.17 or later; the docker RPM ships 0.12.
install_plugin docker-compose \
  https://github.com/docker/compose/releases/download/v5.7.1/docker-compose-linux-aarch64 \
  f2f49f903240895fa764c0dca3a14548b754ad9426f6b609ccaf55ec5a3aa2a5
install_plugin docker-buildx \
  https://github.com/docker/buildx/releases/download/v0.38.2/buildx-v0.38.2.linux-arm64 \
  46c0f334772de3cb0b341cc415caf7339fb5cfc8b8438ebcb5a10e7f23800d36

systemctl enable --now docker
docker compose version
docker buildx version

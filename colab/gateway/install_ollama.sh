#!/bin/sh
# Install the pinned Ollama release under PREFIX (default /usr/local). Needs curl and zstd.
# Used by the gateway Dockerfile and by colab/ops/remote_serve.py, so both run the same build.
set -eu
VERSION=0.40.17
SHA256=1df9d6228bac5a22e420b242708c0d10e5b886db97bab99d446a41760f4e79af
PREFIX=${1:-/usr/local}

if "$PREFIX/bin/ollama" --version 2>&1 | grep -q "version is $VERSION"; then
  echo "ollama $VERSION is already installed"
  exit 0
fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
curl -fsSL -o "$tmp/ollama.tar.zst" \
  "https://github.com/ollama/ollama/releases/download/v$VERSION/ollama-linux-amd64.tar.zst"
echo "$SHA256  $tmp/ollama.tar.zst" | sha256sum -c -
zstd -dc "$tmp/ollama.tar.zst" | tar -x -C "$PREFIX"
"$PREFIX/bin/ollama" --version 2>&1 | grep "version is"

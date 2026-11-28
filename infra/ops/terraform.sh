#!/usr/bin/env bash
# Runs the pinned Terraform image in infra/terraform with the host's AWS SSO session.
#   infra/ops/terraform.sh plan -var power=on
set -euo pipefail

image=hashicorp/terraform:1.17.2@sha256:6e9c1e647c31a960dc9b59e13272f9111d90010c10b717f77ffb324767660475
repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)

tty=()
[[ -t 0 && -t 1 ]] && tty=(-t)

exec docker run --rm -i "${tty[@]}" \
  --user "$(id -u):$(id -g)" \
  -e HOME=/home/tf \
  -e AWS_PROFILE="${AWS_PROFILE:-pva}" \
  -e CHECKPOINT_DISABLE=1 \
  -v "$HOME/.aws:/home/tf/.aws" \
  -v "$repo:$repo" \
  -w "$repo/infra/terraform" \
  "$image" "$@"

#!/bin/bash
# Runs on the relay through SSM Run Command (infra/ops/stack.sh up sends it):
#   remote-deploy.sh <git sha>
# Expects /opt/pva/releases/<sha>.tar.gz. Unpacks it, writes the relay's .env from SSM Parameter Store,
# then builds and starts infra/relay/compose.yml. Safe to rerun.
set -euo pipefail

sha=$1
region=ap-northeast-1
params=/phone-voice-agent/relay
releases=/opt/pva/releases
release=$releases/$sha
example=relay/.env.example
env_file=infra/relay/.env
compose=infra/relay/compose.yml

if [[ ! -f $release/.unpacked ]]; then
  rm -rf "$release.tmp"
  mkdir -p "$release.tmp"
  tar -xzf "$release.tar.gz" -C "$release.tmp"
  touch "$release.tmp/.unpacked"
  rm -rf "$release"
  mv "$release.tmp" "$release"
fi
rm -f "$release.tar.gz"

# On first boot user_data may still be installing Docker. Rerun it: it finishes a run that failed
# halfway and is a no-op once everything is in place.
cloud-init status --wait >/dev/null || true
bash "$release/infra/terraform/bootstrap.sh" >/dev/null

# .env = relay/.env.example with every key that SSM holds replaced.
declare -A values=()
out=$(aws ssm get-parameters-by-path --region "$region" --path "$params" --with-decryption \
  --query 'Parameters[].[Name,Value]' --output text)
while IFS=$'\t' read -r name value; do
  [[ -n $name ]] && values[${name##*/}]=$value
done <<<"$out"

umask 077
tmp=$(mktemp "$release/$env_file.XXXXXX")
{
  while IFS= read -r line || [[ -n $line ]]; do
    key=${line%%=*}
    [[ $line != \#* && $line == *=* && -v values[$key] ]] && continue
    printf '%s\n' "$line"
  done <"$release/$example"
  for key in "${!values[@]}"; do
    if [[ ${values[$key]} == *\'* ]]; then
      echo "$key contains a single quote, which .env cannot hold" >&2
      exit 1
    fi
    printf "%s='%s'\n" "$key" "${values[$key]}"
  done
} >"$tmp"

missing=$(grep -E '^[A-Z_]+=.*(change-me|dxxxxxxxxxxxxx)' "$tmp" | cut -d= -f1 | xargs || true)
if [[ -n $missing ]]; then
  rm -f "$tmp"
  echo "SSM has no value for: $missing (run infra/ops/stack.sh secrets)" >&2
  exit 1
fi
mv "$tmp" "$release/$env_file"

log=/opt/pva/deploy.log
if ! docker compose -f "$release/$compose" up -d --build --wait --wait-timeout 900 --remove-orphans >"$log" 2>&1; then
  tail -n 60 "$log" >&2
  exit 1
fi

# Old releases hold old .env files with secrets in them.
find "$releases" -mindepth 1 -maxdepth 1 ! -name "$sha" -exec rm -rf {} +
docker image prune -f >/dev/null
docker compose -f "$release/$compose" ps

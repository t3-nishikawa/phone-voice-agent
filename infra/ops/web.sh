#!/usr/bin/env bash
# Talk to the production agent from a browser on this machine. LiveKit stays in the private subnet:
# two SSM port forwards carry its signalling (7880 -> local 17880) and ICE over TCP (7881 -> local 7881),
# and the token page runs here in Docker. Open the printed URL; Ctrl-C closes everything.
#   infra/ops/web.sh            (after infra/ops/stack.sh up)
set -euo pipefail

export AWS_PROFILE=${AWS_PROFILE:-pva} AWS_REGION=ap-northeast-1 AWS_PAGER=""
ops=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
repo=$(cd "$ops/../.." && pwd)
secrets_file=${PVA_SECRETS_FILE:-$HOME/.config/phone-voice-agent/secrets.env}
web_port=${WEB_PORT:-8088}
signal_port=17880
container=pva-web

aws sts get-caller-identity >/dev/null 2>&1 || { echo "AWS session expired: aws sso login --profile $AWS_PROFILE" >&2; exit 1; }
voice=$(aws ec2 describe-instances --filters Name=tag:Name,Values=pva-voice Name=instance-state-name,Values=running \
  --query 'Reservations[0].Instances[0].InstanceId' --output text)
[[ $voice == i-* ]] || { echo "pva-voice is not running: infra/ops/stack.sh up" >&2; exit 1; }

scratch=$(mktemp -d)
pids=()
cleanup() {
  local pid
  # aws start-session leaves its session-manager-plugin child running unless that is stopped too.
  for pid in "${pids[@]}"; do pkill -TERM -P "$pid" 2>/dev/null || true; kill "$pid" 2>/dev/null || true; done
  docker rm -f "$container" >/dev/null 2>&1 || true
  rm -rf -- "$scratch"
}
trap cleanup EXIT

forward() {
  aws ssm start-session --target "$voice" --document-name AWS-StartPortForwardingSession \
    --parameters "{\"portNumber\":[\"$1\"],\"localPortNumber\":[\"$2\"]}" >"$scratch/forward-$1.log" 2>&1 &
  pids+=($!)
}
# ICE over TCP must use the same local port, since LiveKit advertises 127.0.0.1:7881.
forward 7880 "$signal_port"
forward 7881 7881

# Only the two LiveKit keys go to the container, through a file rather than the command line.
umask 077
grep -E '^LIVEKIT_API_(KEY|SECRET)=' "$secrets_file" >"$scratch/web.env"
[[ $(wc -l <"$scratch/web.env") == 2 ]] || { echo "LIVEKIT_API_KEY/SECRET missing from $secrets_file" >&2; exit 1; }

docker build -q -t pva-web "$repo/web" >/dev/null
docker rm -f "$container" >/dev/null 2>&1 || true
docker run -d --name "$container" --env-file "$scratch/web.env" \
  -e LIVEKIT_PUBLIC_URL="ws://localhost:$signal_port" -p "127.0.0.1:$web_port:8000" pva-web >/dev/null

for _ in $(seq 30); do
  curl -fsS -m 3 "http://127.0.0.1:$signal_port/" >/dev/null 2>&1 && curl -fsS -m 3 "http://127.0.0.1:$web_port/" >/dev/null 2>&1 && break
  sleep 2
done
curl -fsS -m 3 "http://127.0.0.1:$signal_port/" >/dev/null || { cat "$scratch"/forward-*.log >&2; echo "the port forward to LiveKit did not open" >&2; exit 1; }

echo "open http://localhost:$web_port  (Ctrl-C to stop)"
wait "${pids[0]}"

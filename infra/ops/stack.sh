#!/usr/bin/env bash
# Starts, stops and deploys the AWS relay (CloudFront -> relay EC2). Every command is safe to rerun after a crash.
#   infra/ops/stack.sh secrets          put the relay's secrets from ~/.config/phone-voice-agent/secrets.env to SSM
#   infra/ops/stack.sh up               start the relay, deploy HEAD, check /healthz, push the state
#   infra/ops/stack.sh down             stop the relay, push the state
#   infra/ops/stack.sh plan [on|off]    show what an apply would change
#   infra/ops/stack.sh destroy          delete every resource (asks first)
set -euo pipefail

export AWS_PROFILE=${AWS_PROFILE:-pva} AWS_REGION=ap-northeast-1 AWS_PAGER=""
ops=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
repo=$(cd "$ops/../.." && pwd)
state=infra/terraform/terraform.tfstate
secrets_file=${PVA_SECRETS_FILE:-$HOME/.config/phone-voice-agent/secrets.env}
params=/phone-voice-agent/relay # the one SSM path the relay reads

log() { printf '\n== %s\n' "$*" >&2; }
fail() { printf 'error: %s\n' "$*" >&2; exit 1; }
tf() { "$ops/terraform.sh" "$@"; }
tf_init() { tf init -input=false -lockfile=readonly >/dev/null; }

require_aws() {
  aws sts get-caller-identity >/dev/null 2>&1 || fail "AWS session for profile $AWS_PROFILE has expired: aws sso login --profile $AWS_PROFILE"
}

commit_state() {
  [[ -f $repo/$state ]] || return 0
  git -C "$repo" add -- "$state"
  git -C "$repo" diff --cached --quiet -- "$state" || git -C "$repo" commit -q -m "chore(infra): $1" -- "$state"
}

# A run that crashed before committing leaves the state file modified. Record it, then rebase.
sync_repo() {
  commit_state "record terraform state left by an interrupted run"
  git -C "$repo" pull -q --rebase --autostash
}

publish_state() {
  commit_state "$1"
  git -C "$repo" push -q || log "push failed; the next up or down pushes the state"
}

wait_online() {
  local id=$1 status
  for _ in $(seq 60); do
    status=$(aws ssm describe-instance-information --filters "Key=InstanceIds,Values=$id" \
      --query 'InstanceInformationList[0].PingStatus' --output text)
    [[ $status == Online ]] && return 0
    sleep 10
  done
  fail "$id did not come online in SSM within 10 minutes"
}

send_deploy() {
  local id=$1 bucket=$2 sha=$3 json
  json=$(python3 -I -c 'import json, sys; print(json.dumps({"commands": sys.argv[1:]}))' \
    "set -euo pipefail" \
    "mkdir -p /opt/pva/releases" \
    "aws s3 cp --region $AWS_REGION --only-show-errors s3://$bucket/releases/$sha.tar.gz /opt/pva/releases/$sha.tar.gz" \
    "tar -xzOf /opt/pva/releases/$sha.tar.gz infra/ops/remote-deploy.sh >/opt/pva/remote-deploy.sh" \
    "bash /opt/pva/remote-deploy.sh $sha")
  aws ssm send-command --instance-ids "$id" --document-name AWS-RunShellScript \
    --comment "deploy relay ${sha:0:12}" --parameters "$json" --query Command.CommandId --output text
}

wait_command() {
  local command=$1 id=$2 status
  while :; do
    status=$(aws ssm get-command-invocation --command-id "$command" --instance-id "$id" \
      --query Status --output text 2>/dev/null || echo Pending)
    case $status in
      Success) log "relay deployed"; return 0 ;;
      Pending | InProgress | Delayed) sleep 15 ;;
      *)
        aws ssm get-command-invocation --command-id "$command" --instance-id "$id" \
          --query '[StandardOutputContent, StandardErrorContent]' --output text >&2
        fail "relay deploy ended with $status"
        ;;
    esac
  done
}

# What the relay needs. Not the state file: it holds the origin secret.
release_paths=(relay infra/ops infra/relay infra/terraform/bootstrap.sh)

deploy() {
  local bucket=$1 relay=$2 sha command
  sha=$(git -C "$repo" rev-parse HEAD)
  if [[ -n $(git -C "$repo" status --porcelain -- "${release_paths[@]}") ]]; then
    log "uncommitted changes are not deployed, only HEAD ${sha:0:12}"
  fi
  log "uploading release ${sha:0:12}"
  git -C "$repo" archive --format=tar.gz HEAD "${release_paths[@]}" |
    aws s3 cp --only-show-errors - "s3://$bucket/releases/$sha.tar.gz"
  wait_online "$relay"
  log "building and starting the relay"
  command=$(send_deploy "$relay" "$bucket" "$sha")
  wait_command "$command" "$relay"
}

# Passing proves CloudFront reaches the relay app. Retry while the relay starts and while an edge still
# answers from the stopped-state S3 origin (403). idle_bridges may be 0: the bridges dial in from Colab.
check_health() {
  local url=$1 body=""
  log "checking $url/healthz"
  for _ in $(seq 30); do
    if body=$(curl -fsS --max-time 10 "$url/healthz" 2>/dev/null) &&
      python3 -I -c 'import json, sys; b = json.loads(sys.argv[1]); assert b["status"] == "ok" and type(b["idle_bridges"]) is int' "$body" 2>/dev/null; then
      echo "$body"
      return 0
    fi
    sleep 10
  done
  fail "the relay never answered /healthz (last response: ${body:-none})"
}

cmd_up() {
  require_aws
  sync_repo
  trap 'publish_state "record terraform state (power on)"' EXIT
  tf_init
  log "terraform apply power=on"
  tf apply -input=false -auto-approve -var power=on
  local dist bucket url relay
  dist=$(tf output -raw distribution_id)
  bucket=$(tf output -raw artifact_bucket)
  url=$(tf output -raw public_url)
  relay=$(tf output -raw relay_instance_id)
  log "waiting for CloudFront to deploy the relay's new address"
  aws cloudfront wait distribution-deployed --id "$dist"
  deploy "$bucket" "$relay"
  check_health "$url"
  log "up: $url (bridges dial wss://${url#https://}/bridge)"
}

cmd_down() {
  require_aws
  sync_repo
  trap 'publish_state "record terraform state (power off)"' EXIT
  tf_init
  tf apply -input=false -auto-approve -var power=off
}

cmd_plan() {
  require_aws
  tf_init
  tf plan -input=false -var "power=${1:-on}"
}

cmd_destroy() {
  local answer
  read -r -p "This deletes every AWS resource of the stack. Type phone-voice-agent to continue: " answer
  [[ $answer == phone-voice-agent ]] || fail "aborted"
  require_aws
  sync_repo
  trap 'publish_state "record terraform state (destroyed)"' EXIT
  tf_init
  tf destroy -input=false -auto-approve -var power=off
  log "the parameters written by 'secrets' remain under $params in SSM"
}

secret() { sed -n "s/^$1=//p" "$secrets_file" | tail -n 1; }

# Appends a random value for $1 to the secrets file unless it already has one. Never prints it.
generate() {
  [[ -z $(secret "$1") ]] || return 0
  printf '%s=%s\n' "$1" "$(python3 -I -c 'import secrets; print(secrets.token_urlsafe(32))')" >>"$secrets_file"
  log "generated $1 in $secrets_file ($2)"
}

cmd_secrets() {
  [[ -f $secrets_file ]] || fail "$secrets_file not found"
  chmod 600 "$secrets_file"
  [[ -z $(tail -c 1 "$secrets_file") ]] || echo >>"$secrets_file"
  generate BRIDGE_TOKEN "the Colab bridge needs the same value"
  generate BROWSER_KEY "enter it on https://<CloudFront>/browser/"

  require_aws
  local scratch key value current stale name
  scratch=$(mktemp -d)
  trap "rm -rf -- '$scratch'" EXIT
  # ORIGIN_SECRET and RELAY_PUBLIC_URL come from Terraform (infra/terraform/artifacts.tf).
  for key in BRIDGE_TOKEN BROWSER_KEY TWILIO_AUTH_TOKEN; do
    value=$(secret "$key")
    if [[ -z $value ]]; then
      log "TWILIO_AUTH_TOKEN is not set, so the relay will not check Twilio signatures"
      continue
    fi
    [[ $value != *[[:space:]\']* ]] || fail "$key contains whitespace or a quote"
    current=$(aws ssm get-parameter --name "$params/$key" --with-decryption \
      --query Parameter.Value --output text 2>/dev/null) || current=""
    if [[ $current == "$value" ]]; then
      log "$params/$key unchanged"
      continue
    fi
    printf '%s' "$value" >"$scratch/value"
    aws ssm put-parameter --name "$params/$key" --type SecureString --overwrite \
      --value "file://$scratch/value" >/dev/null
    log "$params/$key written"
  done

  # The relay is the only reader, so nothing else under the project's prefix should hold a secret.
  stale=$(aws ssm get-parameters-by-path --path "${params%/*}" --recursive \
    --query "Parameters[?!starts_with(Name, '$params/')].Name" --output text)
  for name in $stale; do
    aws ssm delete-parameter --name "$name"
    log "$name deleted"
  done
}

case ${1:-} in
  up | down | destroy | secrets) "cmd_$1" ;;
  plan) cmd_plan "${2:-on}" ;;
  *) sed -n '2,7p' "$0" >&2; exit 2 ;;
esac

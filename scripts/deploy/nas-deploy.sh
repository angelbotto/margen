#!/usr/bin/env bash
# Deploy a published portal image (ghcr.io/angelbotto/margen-portal:<sha>) to the NAS.
#
#   scripts/deploy/nas-deploy.sh <sha> [--dry-run] [--rehearsal]
#
# From a workstation it copies deploy/nas/compose.yaml to the NAS and re-runs itself there over SSH.
# On the NAS: backup -> pull -> write MARGEN_IMAGE -> up -d -> wait for /health -> roll back on failure.
# --dry-run    prints every change instead of making it (reads current state only).
# --rehearsal  uses a separate project, root, port and container names; production is not touched.
# Production deploys need Angel's GO. See docs/hosted-service.md.
set -euo pipefail

usage() { sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
SHA="" DRY=0 REHEARSAL=0
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY=1 ;;
    --rehearsal) REHEARSAL=1 ;;
    -h|--help) usage ;;
    *) SHA="$arg" ;;
  esac
done
[[ "$SHA" =~ ^[0-9a-f]{40}$ ]] || { echo "Need the full 40-character commit SHA of a published image." >&2; usage; }

NAS_HOST="${NAS_HOST:-namakarius}"
IMAGE_REPO="${IMAGE_REPO:-ghcr.io/angelbotto/margen-portal}"
if (( REHEARSAL )); then
  ROOT="${MARGEN_ROOT:-/volume1/docker/bottifact-rehearsal}" PROJECT=margen-rehearsal PREFIX=margen-rehearsal PORT=8799
else
  ROOT="${MARGEN_ROOT:-/volume1/docker/bottifact}" PROJECT=portal PREFIX=bottifact PORT=8788
fi
DEPLOY_DIR="$ROOT/deploy"

if [[ -z "${MARGEN_ON_NAS:-}" ]]; then
  here="$(cd "$(dirname "$0")/../.." && pwd)"
  echo "== Copying compose to $NAS_HOST:$DEPLOY_DIR"
  if (( DRY )); then
    echo "[dry-run] ssh $NAS_HOST 'mkdir -p $DEPLOY_DIR && cat > $DEPLOY_DIR/compose.next.yaml' < deploy/nas/compose.yaml"
    remote_compose="$DEPLOY_DIR/compose.next.yaml (not copied)"
  else
    ssh "$NAS_HOST" "mkdir -p '$DEPLOY_DIR' && cat > '$DEPLOY_DIR/compose.next.yaml'" < "$here/deploy/nas/compose.yaml"
    remote_compose="$DEPLOY_DIR/compose.next.yaml"
  fi
  echo "   $remote_compose"
  exec ssh "$NAS_HOST" "MARGEN_ON_NAS=1 MARGEN_ROOT='$ROOT' IMAGE_REPO='$IMAGE_REPO' bash -s -- $*" < "$0"
fi

# ---- Everything below runs on the NAS ----
D="sudo -n /usr/local/bin/docker"
TARGET="$IMAGE_REPO:$SHA"
cd "$DEPLOY_DIR" 2>/dev/null || { (( DRY )) && echo "[dry-run] $DEPLOY_DIR does not exist yet" && DEPLOY_DIR=/tmp; cd "$DEPLOY_DIR"; }

run() { if (( DRY )); then echo "[dry-run] $*"; else eval "$*"; fi; }
compose() { $D compose -p "$PROJECT" -f compose.yaml --env-file .env "$@"; }
write_env() {  # write_env <image>
  run "printf '%s\n' 'MARGEN_IMAGE=$1' 'MARGEN_PROJECT=$PROJECT' 'MARGEN_ROOT=$ROOT' 'MARGEN_PREFIX=$PREFIX' 'MARGEN_PORT=$PORT' > .env.next && mv .env.next .env"
}
healthy() {
  for _ in $(seq 1 40); do
    state="$($D inspect -f '{{.State.Health.Status}} {{.Config.Image}}' "$PREFIX-portal" 2>/dev/null || true)"
    if [[ "$state" == "healthy $1" ]] && curl -fsS -m 3 "http://127.0.0.1:$PORT/health" >/dev/null; then return 0; fi
    sleep 3
  done
  return 1
}

PREVIOUS="$($D inspect -f '{{.Config.Image}}' "$PREFIX-portal" 2>/dev/null || true)"
echo "== $PROJECT on $(hostname): ${PREVIOUS:-<no container>} -> $TARGET"
if [[ "$PREVIOUS" == "$TARGET" ]]; then echo "Already running $TARGET."; exit 0; fi

if (( REHEARSAL )); then
  echo "== 0/5 Rehearsal root $ROOT (empty data, copy of the production config)"
  run "mkdir -p '$ROOT/data' '$ROOT/backups' '$ROOT/releases' && chmod 700 '$ROOT/data' '$ROOT/backups'"
  # Without the mail key the rehearsal worker cannot send digests.
  run "[ -f '$ROOT/config.env' ] || (umask 077 && grep -v '^BOTTIFACT_EMAIL_KEY=' /volume1/docker/bottifact/config.env > '$ROOT/config.env')"
fi

echo "== 1/5 Backup before deploy"
if $D inspect "$PREFIX-worker" >/dev/null 2>&1; then
  run "$D exec $PREFIX-worker python -m portal.backup create --data /data --output /backups --config /backup-config/config.env | tail -1"
else
  echo "   No $PREFIX-worker running: nothing to back up."
fi

echo "== 2/5 Pull $TARGET"
if $D image inspect "$TARGET" >/dev/null 2>&1; then echo "   Already on the NAS (tags by SHA are immutable)."; else run "$D pull -q '$TARGET'"; fi

echo "== 3/5 Point compose at $TARGET"
[[ -f compose.next.yaml ]] && run "mv compose.next.yaml compose.yaml"
[[ -f .env ]] && run "cp .env .env.previous"
write_env "$TARGET"
(( DRY )) || compose config --quiet

echo "== 4/5 up -d"
run "compose up -d --remove-orphans"

echo "== 5/5 Wait for /health"
if (( DRY )); then echo "[dry-run] wait until $PREFIX-portal is healthy on $TARGET and 127.0.0.1:$PORT/health answers"; exit 0; fi
if healthy "$TARGET"; then
  echo "OK: $PREFIX-portal healthy on $TARGET (previous: ${PREVIOUS:-none})"
  $D ps --format '{{.Names}} {{.Image}} {{.Status}}' | grep "^$PREFIX-" || true
  exit 0
fi

echo "!! $TARGET did not become healthy. Logs:" >&2
$D logs --tail 30 "$PREFIX-portal" >&2 || true
if [[ -z "$PREVIOUS" ]]; then echo "!! No previous image to roll back to." >&2; exit 1; fi
echo "== Rolling back to $PREVIOUS" >&2
write_env "$PREVIOUS"
compose up -d --remove-orphans
if healthy "$PREVIOUS"; then echo "Rolled back: $PREFIX-portal healthy on $PREVIOUS" >&2; else echo "!! Rollback is not healthy either: check by hand." >&2; fi
exit 1

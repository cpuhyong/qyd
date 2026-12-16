#!/usr/bin/env bash
# Controlled production release entrypoint for 「轻一点」.
# Follows the strict 7-step release order:
# 1. Host lock + stale release rejection + disk & artifact preflight
# 2. Mandatory pre-migration consistent SQLite backup (aborts immediately on failure)
# 3. Backward-compatible Alembic migration & API container update
# 4. Readiness & Caddy smoke test
# 5. Atomic same-filesystem H5 index.html swap (never removes fixed parent dir; retains >=2 rollbacks)
# 6. Post-deploy verification summary (external site + existing sibling sites reminder)

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

RELEASE_ID="${RELEASE_ID:-}"
IMAGE_REF="${IMAGE_REF:-}"
H5_ARTIFACT_DIR="${H5_ARTIFACT_DIR:-}"
H5_PUBLISH_DIR="${H5_PUBLISH_DIR:-/data/appdata/daka/h5}"
COMPOSE_DIR="${COMPOSE_DIR:-/data/compose/daka}"
LOCK_FILE="${LOCK_FILE:-/tmp/qyd-deploy.lock}"
STATE_DIR="${STATE_DIR:-${H5_PUBLISH_DIR}/.releases}"
KEEP_RELEASES="${KEEP_RELEASES:-3}"
MIN_FREE_MB="${MIN_FREE_MB:-512}"
SKIP_DOCKER="${SKIP_DOCKER:-0}"
SMOKE_URL="${SMOKE_URL:-}"

if [[ -z "${RELEASE_ID}" ]]; then
  echo "ERROR: RELEASE_ID (e.g., v0.1.0-<sha>) is required." >&2
  exit 1
fi

if [[ -z "${H5_ARTIFACT_DIR}" || ! -f "${H5_ARTIFACT_DIR}/index.html" ]]; then
  echo "ERROR: H5_ARTIFACT_DIR must point to a built H5 directory containing index.html." >&2
  exit 1
fi

if [[ "${SKIP_DOCKER}" != "1" && -z "${IMAGE_REF}" ]]; then
  echo "ERROR: IMAGE_REF (immutable image digest) is required when SKIP_DOCKER!=1." >&2
  exit 1
fi

# Acquire exclusive host deployment lock
exec 9>"${LOCK_FILE}"
if ! flock -n 9; then
  echo "ERROR: Another deployment is currently in progress (lock: ${LOCK_FILE})." >&2
  exit 1
fi

mkdir -p "${H5_PUBLISH_DIR}" "${STATE_DIR}"

# Reject stale/already-deployed release unless ALLOW_REDEPLOY=1
CURRENT_META="${STATE_DIR}/current.env"
if [[ -f "${CURRENT_META}" && "${ALLOW_REDEPLOY:-0}" != "1" ]]; then
  # shellcheck disable=SC1090
  source "${CURRENT_META}"
  if [[ "${DEPLOYED_RELEASE_ID:-}" == "${RELEASE_ID}" ]]; then
    echo "ERROR: Release ${RELEASE_ID} is already deployed. Set ALLOW_REDEPLOY=1 to override." >&2
    exit 1
  fi
fi

# Step 1: Preflight disk check
AVAIL_MB="$(df -Pm "${H5_PUBLISH_DIR}" | awk 'NR==2 {print $4}')"
if [[ "${AVAIL_MB}" -lt "${MIN_FREE_MB}" ]]; then
  echo "ERROR: Insufficient disk space (${AVAIL_MB}MB < ${MIN_FREE_MB}MB)." >&2
  exit 1
fi

# Step 2: Mandatory pre-migration backup (NEVER swallow backup failure)
if [[ "${SKIP_BACKUP:-0}" != "1" ]]; then
  "${SCRIPT_DIR}/backup.sh"
fi

# Step 3 & 4: Alembic migration + API container update + readiness check
if [[ "${SKIP_DOCKER}" != "1" ]]; then
  echo "Running backward-compatible Alembic migration..."
  (
    cd "${COMPOSE_DIR}"
    IMAGE_REF="${IMAGE_REF}" docker compose run --rm daka-api alembic upgrade head
    IMAGE_REF="${IMAGE_REF}" docker compose up -d daka-api
  )

  echo "Waiting for daka-api readiness..."
  READY=0
  for _ in $(seq 1 20); do
    if docker exec daka-api python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/readyz', timeout=3)" >/dev/null 2>&1; then
      READY=1
      break
    fi
    sleep 2
  done
  if [[ "${READY}" != "1" ]]; then
    echo "ERROR: daka-api failed readiness check. Aborting H5 switch." >&2
    exit 1
  fi
fi

# Step 5: Stage H5 assets without deleting fixed parent dir or existing hashed assets,
# then atomically replace index.html on the same filesystem.
RELEASE_DIR="${STATE_DIR}/${RELEASE_ID}"
mkdir -p "${RELEASE_DIR}"
cp -a "${H5_ARTIFACT_DIR}/." "${RELEASE_DIR}/"

# Copy hashed assets & static files (excluding index.html) into fixed parent dir first
if [[ -d "${H5_ARTIFACT_DIR}/assets" ]]; then
  mkdir -p "${H5_PUBLISH_DIR}/assets"
  cp -a --update=none "${H5_ARTIFACT_DIR}/assets/." "${H5_PUBLISH_DIR}/assets/"
fi
if [[ -d "${H5_ARTIFACT_DIR}/static" ]]; then
  mkdir -p "${H5_PUBLISH_DIR}/static"
  cp -a "${H5_ARTIFACT_DIR}/static/." "${H5_PUBLISH_DIR}/static/"
fi

# Atomic same-filesystem replacement of index.html
TMP_INDEX="${H5_PUBLISH_DIR}/.index.html.new.${RELEASE_ID}"
cp "${H5_ARTIFACT_DIR}/index.html" "${TMP_INDEX}"
mv -f "${TMP_INDEX}" "${H5_PUBLISH_DIR}/index.html"

# Record release history (retain previous release metadata for rollback)
PREV_RELEASE_ID=""
PREV_IMAGE_REF=""
if [[ -f "${CURRENT_META}" ]]; then
  # shellcheck disable=SC1090
  source "${CURRENT_META}"
  PREV_RELEASE_ID="${DEPLOYED_RELEASE_ID:-}"
  PREV_IMAGE_REF="${DEPLOYED_IMAGE_REF:-}"
fi

cat > "${CURRENT_META}.tmp" <<EOF
DEPLOYED_RELEASE_ID=${RELEASE_ID}
DEPLOYED_IMAGE_REF=${IMAGE_REF}
PREVIOUS_RELEASE_ID=${PREV_RELEASE_ID}
PREVIOUS_IMAGE_REF=${PREV_IMAGE_REF}
DEPLOYED_AT_UTC=$(date -u +%Y-%m-%dT%H:%M:%SZ)
EOF
mv -f "${CURRENT_META}.tmp" "${CURRENT_META}"

# Prune old release snapshots while keeping at least KEEP_RELEASES (default 3 -> current + 2 rollbacks)
mapfile -t ALL_RELEASES < <(find "${STATE_DIR}" -mindepth 1 -maxdepth 1 -type d -printf '%T@ %p\n' | sort -rn | awk '{print $2}')
if [[ "${#ALL_RELEASES[@]}" -gt "${KEEP_RELEASES}" ]]; then
  for old_dir in "${ALL_RELEASES[@]:${KEEP_RELEASES}}"; do
    rm -rf "${old_dir}"
  done
fi

# Optional external smoke check via Caddy
if [[ -n "${SMOKE_URL}" ]]; then
  curl -fsS --max-time 10 "${SMOKE_URL%/}/readyz" >/dev/null
  curl -fsS --max-time 10 "${SMOKE_URL%/}/" >/dev/null
fi

echo "DEPLOY_OK release=${RELEASE_ID} previous=${PREV_RELEASE_ID:-none}"

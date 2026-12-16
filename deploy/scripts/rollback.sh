#!/usr/bin/env bash
# Controlled rollback script: restores previous H5 index.html atomically and (optionally) previous API image.
# Preserves database and all user data (never overwrites live DB with an older snapshot during code rollback).

set -euo pipefail

H5_PUBLISH_DIR="${H5_PUBLISH_DIR:-/data/appdata/daka/h5}"
STATE_DIR="${STATE_DIR:-${H5_PUBLISH_DIR}/.releases}"
COMPOSE_DIR="${COMPOSE_DIR:-/data/compose/daka}"
LOCK_FILE="${LOCK_FILE:-/tmp/qyd-deploy.lock}"
SKIP_DOCKER="${SKIP_DOCKER:-0}"
TARGET_RELEASE_ID="${1:-}"

exec 9>"${LOCK_FILE}"
if ! flock -n 9; then
  echo "ERROR: Another deployment or rollback is in progress." >&2
  exit 1
fi

CURRENT_META="${STATE_DIR}/current.env"
if [[ ! -f "${CURRENT_META}" ]]; then
  echo "ERROR: No current release metadata found at ${CURRENT_META}." >&2
  exit 1
fi

# shellcheck disable=SC1090
source "${CURRENT_META}"

ROLLBACK_RELEASE="${TARGET_RELEASE_ID:-${PREVIOUS_RELEASE_ID:-}}"
ROLLBACK_IMAGE="${PREVIOUS_IMAGE_REF:-}"

if [[ -z "${ROLLBACK_RELEASE}" ]]; then
  echo "ERROR: No previous release ID recorded to roll back to." >&2
  exit 1
fi

RELEASE_DIR="${STATE_DIR}/${ROLLBACK_RELEASE}"
if [[ ! -f "${RELEASE_DIR}/index.html" ]]; then
  echo "ERROR: Rollback release snapshot not found: ${RELEASE_DIR}/index.html" >&2
  exit 1
fi

if [[ "${SKIP_DOCKER}" != "1" ]]; then
  if [[ -z "${ROLLBACK_IMAGE}" ]]; then
    echo "ERROR: No previous immutable IMAGE_REF recorded for API rollback." >&2
    exit 1
  fi
  (
    cd "${COMPOSE_DIR}"
    IMAGE_REF="${ROLLBACK_IMAGE}" docker compose up -d daka-api
  )
fi

# Atomically restore H5 index.html without removing fixed mount parent directory
TMP_INDEX="${H5_PUBLISH_DIR}/.index.html.rollback.${ROLLBACK_RELEASE}"
cp "${RELEASE_DIR}/index.html" "${TMP_INDEX}"
mv -f "${TMP_INDEX}" "${H5_PUBLISH_DIR}/index.html"

cat > "${CURRENT_META}.tmp" <<EOF
DEPLOYED_RELEASE_ID=${ROLLBACK_RELEASE}
DEPLOYED_IMAGE_REF=${ROLLBACK_IMAGE}
PREVIOUS_RELEASE_ID=${DEPLOYED_RELEASE_ID:-}
PREVIOUS_IMAGE_REF=${DEPLOYED_IMAGE_REF:-}
DEPLOYED_AT_UTC=$(date -u +%Y-%m-%dT%H:%M:%SZ)
EOF
mv -f "${CURRENT_META}.tmp" "${CURRENT_META}"

echo "ROLLBACK_OK release=${ROLLBACK_RELEASE}"

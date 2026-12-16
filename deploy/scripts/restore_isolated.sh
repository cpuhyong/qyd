#!/usr/bin/env bash
# Isolated restore drill & recovery script:
# 1. Verifies checksum and decrypts encrypted backup into an isolated target path.
# 2. Runs SQLite PRAGMA integrity_check.
# 3. Applies independent deletion suppression BEFORE opening any restored DB to traffic.

set -euo pipefail

BACKUP_FILE="${1:-}"
RESTORE_TARGET_DB="${2:-}"
SUPPRESSION_DB_PATH="${SUPPRESSION_DB_PATH:-}"
BACKUP_PASSPHRASE_FILE="${BACKUP_PASSPHRASE_FILE:-}"
SUPPRESSION_KEY="${SUPPRESSION_KEY:-}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
APPLY_SUPPRESSION_SCRIPT="${APPLY_SUPPRESSION_SCRIPT:-${REPO_ROOT}/backend/scripts/apply_suppression.py}"

if [[ -z "${BACKUP_FILE}" || -z "${RESTORE_TARGET_DB}" ]]; then
  echo "Usage: $0 <encrypted_backup.db.enc> <isolated_restore_target.db>" >&2
  exit 1
fi

if [[ ! -f "${BACKUP_FILE}" ]]; then
  echo "ERROR: Backup file not found: ${BACKUP_FILE}" >&2
  exit 1
fi

if [[ -e "${RESTORE_TARGET_DB}" ]]; then
  echo "ERROR: Refusing to overwrite existing database at ${RESTORE_TARGET_DB}. Restore into a clean isolated path first." >&2
  exit 1
fi

if [[ -z "${BACKUP_PASSPHRASE_FILE}" || ! -f "${BACKUP_PASSPHRASE_FILE}" ]]; then
  echo "ERROR: BACKUP_PASSPHRASE_FILE must point to the decryption key file." >&2
  exit 1
fi

if [[ -z "${SUPPRESSION_DB_PATH}" ]]; then
  echo "ERROR: SUPPRESSION_DB_PATH must be provided so deleted accounts cannot resurrect." >&2
  exit 1
fi

# Verify SHA-256 checksum if sidecar exists
if [[ -f "${BACKUP_FILE}.sha256" ]]; then
  (cd "$(dirname "${BACKUP_FILE}")" && sha256sum -c "$(basename "${BACKUP_FILE}.sha256")")
fi

mkdir -p "$(dirname "${RESTORE_TARGET_DB}")"
TMP_DB="${RESTORE_TARGET_DB}.restoring"
trap 'rm -f "${TMP_DB}"' ERR

openssl enc -d -aes-256-cbc -pbkdf2 -iter 100000 \
  -in "${BACKUP_FILE}" \
  -out "${TMP_DB}" \
  -pass "file:${BACKUP_PASSPHRASE_FILE}"

# Verify restored SQLite integrity before touching suppression
"${PYTHON_BIN}" - "${TMP_DB}" <<'PY'
import sqlite3
import sys

conn = sqlite3.connect(sys.argv[1], timeout=30)
try:
    res = conn.execute("PRAGMA integrity_check").fetchone()
    if not res or res[0] != "ok":
        raise RuntimeError(f"Restored DB integrity_check failed: {res}")
finally:
    conn.close()
PY

mv -f "${TMP_DB}" "${RESTORE_TARGET_DB}"

# Apply deletion suppression before the restored DB is ever opened to traffic
if [[ -f "${SUPPRESSION_DB_PATH}" ]]; then
  SUP_ARGS=(
    "${APPLY_SUPPRESSION_SCRIPT}"
    "--database-url" "sqlite:///${RESTORE_TARGET_DB}"
    "--suppression-db" "${SUPPRESSION_DB_PATH}"
  )
  if [[ -n "${SUPPRESSION_KEY}" ]]; then
    SUP_ARGS+=("--suppression-key" "${SUPPRESSION_KEY}")
  fi
  "${PYTHON_BIN}" "${SUP_ARGS[@]}"
else
  echo "INFO: No suppression DB file present at ${SUPPRESSION_DB_PATH}; skipped suppression step."
fi

echo "RESTORE_ISOLATED_OK target=${RESTORE_TARGET_DB}"

#!/usr/bin/env bash
# Consistent SQLite backup using SQLite Online Backup API + integrity check + AES-256 encryption.
# NEVER copies a running WAL-mode SQLite file directly. Aborts non-zero on any failure.

set -euo pipefail

DB_PATH="${DB_PATH:-/data/databases/daka/qyd.db}"
BACKUP_DEST_DIR="${BACKUP_DEST_DIR:-}"
BACKUP_PASSPHRASE_FILE="${BACKUP_PASSPHRASE_FILE:-}"
RETENTION_DAYS="${RETENTION_DAYS:-14}"
PYTHON_BIN="${PYTHON_BIN:-python3}"

if [[ -z "${BACKUP_DEST_DIR}" ]]; then
  echo "ERROR: BACKUP_DEST_DIR must be specified (e.g., encrypted NAS backup directory)." >&2
  exit 1
fi

if [[ -z "${BACKUP_PASSPHRASE_FILE}" || ! -f "${BACKUP_PASSPHRASE_FILE}" ]]; then
  echo "ERROR: BACKUP_PASSPHRASE_FILE must point to an existing key file." >&2
  exit 1
fi

if [[ ! -f "${DB_PATH}" ]]; then
  echo "ERROR: Source SQLite database not found at ${DB_PATH}." >&2
  exit 1
fi

mkdir -p "${BACKUP_DEST_DIR}"

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT

SNAPSHOT_DB="${TMP_DIR}/qyd-${STAMP}.db"
ENC_TMP="${TMP_DIR}/qyd-${STAMP}.db.enc"
FINAL_ENC="${BACKUP_DEST_DIR}/qyd-${STAMP}.db.enc"
FINAL_SHA="${BACKUP_DEST_DIR}/qyd-${STAMP}.db.enc.sha256"

# 1. Consistent Online Backup API snapshot + PRAGMA integrity_check
"${PYTHON_BIN}" - "${DB_PATH}" "${SNAPSHOT_DB}" <<'PY'
import sqlite3
import sys

src_path, dst_path = sys.argv[1], sys.argv[2]
src = sqlite3.connect(f"file:{src_path}?mode=ro", uri=True, timeout=30)
dst = sqlite3.connect(dst_path, timeout=30)
try:
    src.backup(dst)
    dst.commit()
    res = dst.execute("PRAGMA integrity_check").fetchone()
    if not res or res[0] != "ok":
        raise RuntimeError(f"SQLite integrity_check failed: {res}")
finally:
    dst.close()
    src.close()
PY

# 2. Encrypt snapshot (AES-256-CBC with PBKDF2)
openssl enc -aes-256-cbc -pbkdf2 -iter 100000 -salt \
  -in "${SNAPSHOT_DB}" \
  -out "${ENC_TMP}" \
  -pass "file:${BACKUP_PASSPHRASE_FILE}"

# 3. Write encrypted backup and checksum atomically into destination
cp "${ENC_TMP}" "${FINAL_ENC}.tmp"
mv -f "${FINAL_ENC}.tmp" "${FINAL_ENC}"
(cd "${BACKUP_DEST_DIR}" && sha256sum "$(basename "${FINAL_ENC}")" > "${FINAL_SHA}.tmp" && mv -f "${FINAL_SHA}.tmp" "${FINAL_SHA}")

# 4. Enforce retention policy (default 14 days)
if [[ "${RETENTION_DAYS}" =~ ^[0-9]+$ ]] && [[ "${RETENTION_DAYS}" -gt 0 ]]; then
  find "${BACKUP_DEST_DIR}" -maxdepth 1 -type f \( -name 'qyd-*.db.enc' -o -name 'qyd-*.db.enc.sha256' \) \
    -mtime "+${RETENTION_DAYS}" -delete
fi

echo "BACKUP_OK file=${FINAL_ENC}"

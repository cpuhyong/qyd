#!/usr/bin/env bash
# Automated isolated verification drill for backup.sh, restore_isolated.sh (+ deletion suppression),
# deploy.sh (atomic H5 swap & parent dir inode preservation), and rollback.sh.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
PYTHON_BIN="${REPO_ROOT}/backend/.venv/bin/python"
ALEMBIC_BIN="${REPO_ROOT}/backend/.venv/bin/alembic"

WORK_DIR="$(mktemp -d)"
trap 'rm -rf "${WORK_DIR}"' EXIT

MAIN_DB="${WORK_DIR}/live/qyd.db"
SUP_DB="${WORK_DIR}/suppression/suppression.db"
BACKUP_DIR="${WORK_DIR}/nas_backups"
PASS_FILE="${WORK_DIR}/backup.key"
H5_PUBLISH="${WORK_DIR}/h5_publish"
LOCK_FILE="${WORK_DIR}/deploy.lock"
SUP_KEY="drill-suppression-key-32-chars-minimum-12345"

mkdir -p "$(dirname "${MAIN_DB}")" "$(dirname "${SUP_DB}")" "${BACKUP_DIR}" "${H5_PUBLISH}"
openssl rand -hex 32 > "${PASS_FILE}"
chmod 600 "${PASS_FILE}"

# 1. Initialize live DB with Alembic & seed Alice and Bob
(cd "${REPO_ROOT}/backend" && DATABASE_URL="sqlite:///${MAIN_DB}" "${ALEMBIC_BIN}" upgrade head)

"${PYTHON_BIN}" - "${MAIN_DB}" <<'PY'
import sys
from pathlib import Path

sys.path.insert(0, str(Path(".").resolve() / "backend"))
from app.database import build_engine, build_session_factory
from app.models import AuthIdentity, DailyEntry, User

engine = build_engine(f"sqlite:///{sys.argv[1]}")
sf = build_session_factory(engine)
with sf() as db:
    alice = User(id="user-alice", age_mode="adult")
    bob = User(id="user-bob", age_mode="adult")
    db.add_all([alice, bob])
    db.flush()
    db.add_all([
        AuthIdentity(user_id=alice.id, provider="wechat_mp", app_id="wx1", provider_user_id="openid-alice"),
        AuthIdentity(user_id=bob.id, provider="wechat_mp", app_id="wx1", provider_user_id="openid-bob"),
        DailyEntry(user_id=alice.id, entry_date="2026-12-16", weight_grams=60500, note="alice"),
        DailyEntry(user_id=bob.id, entry_date="2026-12-16", weight_grams=71000, note="bob"),
    ])
    db.commit()
engine.dispose()
PY

# 2. Run encrypted online backup BEFORE Alice deletes her account
DB_PATH="${MAIN_DB}" \
BACKUP_DEST_DIR="${BACKUP_DIR}" \
BACKUP_PASSPHRASE_FILE="${PASS_FILE}" \
PYTHON_BIN="${PYTHON_BIN}" \
  "${SCRIPT_DIR}/backup.sh"

ENC_FILE="$(find "${BACKUP_DIR}" -maxdepth 1 -name 'qyd-*.db.enc' | head -n 1)"
test -f "${ENC_FILE}"
test -f "${ENC_FILE}.sha256"

# 3. Alice deletes her account online (writes suppression DB)
"${PYTHON_BIN}" - "${MAIN_DB}" "${SUP_DB}" "${SUP_KEY}" <<'PY'
import sys
from pathlib import Path

sys.path.insert(0, str(Path(".").resolve() / "backend"))
from app.database import build_engine, build_session_factory
from app.models import User
from app.services.deletion import delete_account_and_suppress

engine = build_engine(f"sqlite:///{sys.argv[1]}")
sf = build_session_factory(engine)
with sf() as db:
    alice = db.get(User, "user-alice")
    assert alice is not None
    delete_account_and_suppress(
        db=db,
        user=alice,
        suppression_db_path=sys.argv[2],
        suppression_key=sys.argv[3],
        retention_days=14,
    )
engine.dispose()
PY

# 4. Isolated restore from the pre-deletion backup -> verify Alice is purged & Bob survives
RESTORED_DB="${WORK_DIR}/restored/qyd_restored.db"
SUPPRESSION_DB_PATH="${SUP_DB}" \
SUPPRESSION_KEY="${SUP_KEY}" \
BACKUP_PASSPHRASE_FILE="${PASS_FILE}" \
PYTHON_BIN="${PYTHON_BIN}" \
  "${SCRIPT_DIR}/restore_isolated.sh" "${ENC_FILE}" "${RESTORED_DB}"

"${PYTHON_BIN}" - "${RESTORED_DB}" <<'PY'
import sqlite3
import sys

conn = sqlite3.connect(sys.argv[1])
try:
    users = {row[0] for row in conn.execute("SELECT id FROM users").fetchall()}
    entries = {row[0] for row in conn.execute("SELECT user_id FROM daily_entries").fetchall()}
    assert users == {"user-bob"}, f"Unexpected users after restore+suppression: {users}"
    assert entries == {"user-bob"}, f"Unexpected entries after restore+suppression: {entries}"
finally:
    conn.close()
print("RESTORE_SUPPRESSION_ASSERT_OK")
PY

# 5. Test H5 atomic deploy v1 -> v2 -> rollback to v1 (preserving fixed parent dir inode)
ART_V1="${WORK_DIR}/art_v1"
ART_V2="${WORK_DIR}/art_v2"
mkdir -p "${ART_V1}/assets" "${ART_V2}/assets"
echo "<html>v1</html>" > "${ART_V1}/index.html"
echo "v1-js" > "${ART_V1}/assets/app-111.js"
echo "<html>v2</html>" > "${ART_V2}/index.html"
echo "v2-js" > "${ART_V2}/assets/app-222.js"

PARENT_INODE_BEFORE="$(stat -c %i "${H5_PUBLISH}")"

RELEASE_ID="v0.1.0-aaa" H5_ARTIFACT_DIR="${ART_V1}" H5_PUBLISH_DIR="${H5_PUBLISH}" \
LOCK_FILE="${LOCK_FILE}" SKIP_DOCKER=1 SKIP_BACKUP=1 "${SCRIPT_DIR}/deploy.sh"
grep -q "v1" "${H5_PUBLISH}/index.html"

RELEASE_ID="v0.1.1-bbb" H5_ARTIFACT_DIR="${ART_V2}" H5_PUBLISH_DIR="${H5_PUBLISH}" \
LOCK_FILE="${LOCK_FILE}" SKIP_DOCKER=1 SKIP_BACKUP=1 "${SCRIPT_DIR}/deploy.sh"
grep -q "v2" "${H5_PUBLISH}/index.html"
test -f "${H5_PUBLISH}/assets/app-111.js"
test -f "${H5_PUBLISH}/assets/app-222.js"

H5_PUBLISH_DIR="${H5_PUBLISH}" LOCK_FILE="${LOCK_FILE}" SKIP_DOCKER=1 "${SCRIPT_DIR}/rollback.sh"
grep -q "v1" "${H5_PUBLISH}/index.html"

PARENT_INODE_AFTER="$(stat -c %i "${H5_PUBLISH}")"
test "${PARENT_INODE_BEFORE}" == "${PARENT_INODE_AFTER}"

echo "ALL_OPS_DRILLS_PASSED"

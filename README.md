# 轻一点（Qingyidian）

「轻一点」是一款以生活习惯记录为基础、温和不施压的日常记录应用，支持微信小程序与手机 H5 共享同一服务器账户与数据。完整产品与架构设计见 [docs/项目方案.md](docs/项目方案.md)，仓库协作与工程边界见 [AGENTS.md](AGENTS.md)。

## 目录结构

```text
qyd/
├── AGENTS.md                   # 仓库工程规范与红线
├── README.md                   # 本文件：经验证的开发、测试、构建与运维命令
├── docs/
│   └── 项目方案.md              # 完整产品与架构方案（v3）
├── backend/                    # FastAPI + SQLite + Alembic 后端与测试
│   ├── app/                    # API、模型、统计、导出、删除抑制与微信接入
│   ├── alembic/                # 数据库迁移脚本（0001_initial_schema）
│   ├── scripts/                # 独立删除抑制执行脚本（apply_suppression.py）
│   ├── tests/                  # pytest 自动化测试
│   └── Dockerfile              # 非 root 生产镜像定义
├── frontend/                   # uni-app (Vue 3) 微信小程序与手机 H5 共用前端
│   ├── src/                    # 页面、组件、工具、状态与 Vitest 单测
│   └── scripts/                # 微信小程序上传脚本（upload-mp-weixin.mjs）
└── deploy/                     # 生产模板与受控部署/备份/恢复/回退脚本
    ├── docker-compose.yml
    ├── Caddyfile.example
    ├── daka.env.example
    └── scripts/
```

---

## 1. 环境要求与依赖安装（已本地验证）

已在本机（`Ubuntu 24.04 x86_64`）实测通过的工具链版本：

- **Python**：`3.12.3`（SQLite `3.45.1`）
- **Node.js**：`v22.24.0`（位于 `~/.local/bin`，若不在 `PATH` 中先执行 `export PATH="$HOME/.local/bin:$PATH"`）
- **pnpm**：`9.15.4`
- **系统工具**：`openssl`、`tar`、`jq`、`flock`、`docker`

### 1.1 后端依赖安装

```bash
cd backend

# 若系统 Python 已安装 python3-venv 的 ensurepip：
python3 -m venv .venv

# 若系统缺少 ensurepip（本机已验证路径）：
# python3 -m venv --without-pip .venv
# curl -sSL https://bootstrap.pypa.io/get-pip.py -o .venv/get-pip.py
# .venv/bin/python .venv/get-pip.py && rm -f .venv/get-pip.py

.venv/bin/pip install -r requirements-dev.txt
```

### 1.2 前端依赖安装

```bash
export PATH="$HOME/.local/bin:$PATH"
cd frontend
pnpm install --frozen-lockfile
```

---

## 2. 配置文件示例

- 生产/服务端环境变量模板：[deploy/daka.env.example](deploy/daka.env.example)
- 前端环境变量模板：[frontend/.env.example](frontend/.env.example)
- Caddy 反向代理与静态站参考配置：[deploy/Caddyfile.example](deploy/Caddyfile.example)
- Docker Compose 生产编排模板：[deploy/docker-compose.yml](deploy/docker-compose.yml)

本地开发可直接在 `backend/.env`（已被 `.gitignore` 忽略，**严禁入库**）配置：

```env
APP_ENV=development
ALLOW_DEV_AUTH=true
DATABASE_URL=sqlite:///./data/qyd.db
SUPPRESSION_DB_PATH=./data/suppression.db
SESSION_SECRET=local-dev-secret-change-in-production-at-least-32-chars
SUPPRESSION_KEY=local-dev-suppression-key-at-least-32-chars
COOKIE_SECURE=false
PUBLIC_H5_ORIGIN=http://127.0.0.1:5173
ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

> **安全红线**：`APP_ENV=production` 时程序启动会强制拒绝 `ALLOW_DEV_AUTH=true`、弱 `SESSION_SECRET`、未配置的 `SUPPRESSION_KEY` 以及 `COOKIE_SECURE=false`。

---

## 3. 数据库迁移（Alembic，已本地验证）

```bash
cd backend
DATABASE_URL="sqlite:///./data/qyd.db" .venv/bin/alembic upgrade head
```

验证回退与重升：

```bash
cd backend
DATABASE_URL="sqlite:///./data/qyd.db" .venv/bin/alembic downgrade base
DATABASE_URL="sqlite:///./data/qyd.db" .venv/bin/alembic upgrade head
```

---

## 4. 本地启动

### 4.1 启动后端 API

```bash
cd backend
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

健康与就绪检查：

- `GET http://127.0.0.1:8000/healthz` → `{"status":"ok"}`
- `GET http://127.0.0.1:8000/readyz` → `{"status":"ready"}`
- `GET http://127.0.0.1:8000/api/v1/meta`

### 4.2 启动前端（H5 / 微信小程序）

```bash
export PATH="$HOME/.local/bin:$PATH"
cd frontend

# 手机 H5（Vite 会自动将 /api 代理至本地 127.0.0.1:8000，保持同源 Cookie）
pnpm dev:h5

# 微信小程序开发构建（输出到 dist/dev/mp-weixin，用微信开发者工具导入）
pnpm dev:mp-weixin
```

---

## 5. 测试、Lint 与构建（均已本地实测通过）

### 5.1 后端测试与代码检查

```bash
cd backend
.venv/bin/pytest -v
.venv/bin/ruff check app tests alembic scripts
.venv/bin/ruff format --check app tests alembic scripts
```

### 5.2 前端单测、Lint、类型检查与双端构建

```bash
export PATH="$HOME/.local/bin:$PATH"
cd frontend
pnpm test
pnpm lint
pnpm typecheck
pnpm build:h5         # 产物位于 frontend/dist/build/h5/
pnpm build:mp-weixin  # 产物位于 frontend/dist/build/mp-weixin/
```

### 5.3 运维脚本离线演练（备份、隔离恢复+删除抑制、原子发布与回退）

```bash
bash deploy/scripts/test_ops_scripts.sh
```

---

## 6. 微信真实接入步骤（需真实凭据与微信真机验证）

1. **后端配置**：在服务端密钥文件（如 `/data/secrets/daka.env`）填入真实 `WECHAT_APP_ID` 与 `WECHAT_APP_SECRET`，确保 `APP_ENV=production` 且 `ALLOW_DEV_AUTH=false`。`AppSecret`、`session_key`、`OpenID` 仅留存后端，不进入前端或日志。
2. **微信公众平台配置**：
   - 将经核实的正式 HTTPS 域名加入小程序 `request合法域名`。
   - 核实小程序主体、服务类目及隐私保护指引。
   - 若启用 CI 上传，配置上传白名单与代码上传私钥（`.key` 文件）。
3. **前端构建配置**：
   - 将 [frontend/src/manifest.json](frontend/src/manifest.json) 中 `mp-weixin.appid` 替换为真实 AppID。
   - 构建微信小程序前设置 `VITE_MP_API_ORIGIN=https://<verified-domain>`（不含末尾斜杠和 `/api/v1`），再运行 `pnpm build:mp-weixin`。
4. **候选版上传**：
   - 使用微信开发者工具导入 `frontend/dist/build/mp-weixin` 真机调试；
   - 或在授权环境中安装 `miniprogram-ci` 后运行 [frontend/scripts/upload-mp-weixin.mjs](frontend/scripts/upload-mp-weixin.mjs)（通过 `WECHAT_UPLOAD_PRIVATE_KEY_PATH` 传入私钥**文件路径**，切勿将路径字符串当作 PEM 内容）。
5. **待平台核实能力**：
   - 分享海报基础路径为本机生成并保存图片；直接分享至朋友圈与小程序订阅提醒须在微信后台确认资质并完成真机验收后再启用。

---

## 7. 生产部署、备份、隔离恢复与回退

> 所有生产路径、域名、Caddy 网络名与挂载配置须在部署前逐项核实；部署前必须确认不影响 `KCSMITSERVER` 同机既有服务。

### 7.1 一致性在线备份（SQLite Online Backup API + AES-256 加密）

严禁直接复制运行中的 SQLite `.db` 文件。使用 [deploy/scripts/backup.sh](deploy/scripts/backup.sh)：

```bash
DB_PATH=/data/databases/daka/qyd.db \
BACKUP_DEST_DIR=/path/to/nas/daka-backups \
BACKUP_PASSPHRASE_FILE=/data/secrets/daka-backup.key \
RETENTION_DAYS=14 \
  bash deploy/scripts/backup.sh
```

脚本会通过 `sqlite3` Online Backup API 生成一致性快照、执行 `PRAGMA integrity_check`、以 AES-256-CBC（PBKDF2）加密并生成 `.sha256` 校验文件；任何步骤失败立即非零退出。

### 7.2 隔离恢复与删除抑制验证

使用 [deploy/scripts/restore_isolated.sh](deploy/scripts/restore_isolated.sh) 将加密备份恢复到**隔离路径**（绝不直接覆盖在线库），并自动运行 [backend/scripts/apply_suppression.py](backend/scripts/apply_suppression.py) 清除已在删除抑制库中记录的注销账户：

```bash
BACKUP_PASSPHRASE_FILE=/data/secrets/daka-backup.key \
SUPPRESSION_DB_PATH=/data/databases/daka-suppression/suppression.db \
SUPPRESSION_KEY="<production-suppression-key>" \
  bash deploy/scripts/restore_isolated.sh \
    /path/to/nas/daka-backups/qyd-YYYYMMDDTHHMMSSZ.db.enc \
    /tmp/restore-drill/qyd_restored.db
```

### 7.3 受控部署流程

构建并推送不可变后端镜像（记录 `@sha256:...` digest）与同 commit SHA 的 H5 产物后，由管理员执行 [deploy/scripts/deploy.sh](deploy/scripts/deploy.sh)：

```bash
RELEASE_ID="v0.1.0-<git_sha>" \
IMAGE_REF="registry.example/qyd-api@sha256:<digest>" \
H5_ARTIFACT_DIR="/path/to/h5-dist" \
H5_PUBLISH_DIR="/data/appdata/daka/h5" \
COMPOSE_DIR="/data/compose/daka" \
DB_PATH="/data/databases/daka/qyd.db" \
BACKUP_DEST_DIR="/path/to/nas/daka-backups" \
BACKUP_PASSPHRASE_FILE="/data/secrets/daka-backup.key" \
SMOKE_URL="https://<verified-domain>" \
  bash deploy/scripts/deploy.sh
```

执行顺序：① 主机排他锁 + 拒绝重复/过时发布 + 磁盘检查 → ② 强制执行迁移前在线备份（失败立即中止）→ ③ 向后兼容的 Alembic 迁移与 API 更新 → ④ `/readyz` 容器就绪校验 → ⑤ 保留既有静态资产与固定父目录，同文件系统原子替换 `index.html`（至少保留 2 个回退版本）→ ⑥ 经 Caddy 执行 smoke check。

### 7.4 程序回退（保留数据）

代码故障优先回退程序并保留数据库新增记录。使用 [deploy/scripts/rollback.sh](deploy/scripts/rollback.sh)：

```bash
H5_PUBLISH_DIR="/data/appdata/daka/h5" \
COMPOSE_DIR="/data/compose/daka" \
  bash deploy/scripts/rollback.sh
```

若出现 schema 不兼容故障，先停止写入保全现场，评估前向修复或通过 `restore_isolated.sh` 隔离恢复，严禁直接用旧快照覆盖新增用户数据。

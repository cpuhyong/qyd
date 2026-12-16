# Repository Guidelines — 「轻一点」

> 完整产品与架构方案见 [docs/项目方案.md](docs/项目方案.md)（v3，2026-12-14）。
> 本文件供 Codex 与 Antigravity 共用；仓库文档与产品界面文案默认使用简体中文。

## 1. 项目现状与授权边界

- **当前状态**：已完成首版前后端代码、Alembic 迁移、自动化测试与运维脚本开发并完成本地验证；尚未执行生产服务器部署、真实微信平台配置、真机验收及对外发布。
- **按次授权原则**：生产基础设施变更、外部平台配置、推送远端及应用发布均须依用户**当次明确授权**执行；方案与模板中的 Caddyfile、路径和脚本须经核实与授权后方可用于生产。
- **仓库隔离**：当前目录已初始化为独立 Git 仓库（`main` 分支，远端 `origin -> git@github.com:cpuhyong/qyd.git`）；暂存与提交前务必检查 `git status` / `git diff`，绝不提交密钥、本地 `.env`、数据库文件或真实用户数据。

## 2. 技术栈与目录规划

- **既定技术栈**：
  - 前端：`uni-app`（Vue 3），一套代码适配微信小程序与手机 H5（hash 路由、手机优先、桌面主体约 480px 居中；登录、会话、分享按平台适配）。
  - 后端：`FastAPI` + `SQLite`（本机磁盘，启用外键、短事务、合理 busy timeout，初期单 API 实例）+ `Alembic`（从首版管理迁移）。
  - 运行与网关：`Docker Compose`（非 root、限资源、日志轮转、不直接暴露 API 公网端口）接入 `KCSMITSERVER` 现有 `Caddy`。
- **规划与实际目录**：`docs/`、`backend/`、`frontend/`、`deploy/`、`README.md` 均已创建，实际安装、测试、构建与运维命令以 [README.md](README.md) 为准。

## 3. 产品红线与业务口径（禁止偏离）

- **温和定位与年龄模式**：
  - 首版包含：每日生活习惯与可选体重记录、成年用户可选体重目标、长期趋势统计、私人文字日记、主动生成分享海报、公开注册与邀请小程序码（访问入口而非注册门槛）。
  - 采用年龄段自我声明，不默认收集完整生日；未成年或未确认成年用户仅进入生活习惯记录模式，禁止展示减重目标与减重激励。
  - **首版明确不做**：断签惩罚、未填自动记零或“未完成”、倒数施压、公开动态广场、评论私信、减重排行、身材对比、BMI 评分、AI 饮食处方、热量限制、快速减重承诺、从习惯与体重推断因果、日记上传图片或公开日记链接。
- **记录与统计口径**：
  - 每日汇总每人每日唯一（`daily_entries`），体重可空，习惯快照（`daily_habits`）在同一事务保存；允许补记与漏记，禁止保存未来日期为已发生记录。日记（`journal_entries`）独立建模，一天可多篇，创建须带幂等标识。
  - 体重接口使用定点十进制字符串（单位 kg，最多一位小数），后端转**整数克**存储；明确拒绝负数、非有限值、非法格式及超范围输入（合理边界实现前统一确定）。
  - 原始曲线缺失日期留空，严禁补造体重或把缺失当零；趋势参考为过去 7 个日历日内实际测量值均值并展示样本数（无数据不画线）；期间变化按区间首末实际测量值计算并标明日期（不足两次不计算）。
- **分享与邀请隐私**：
  - 分享海报为当次静态快照，默认隐藏体重、目标与日期，不建立服务端公开分享正文库；生成前预览并提示无法远程收回。基础路径为保存图片，直接分享朋友圈及小程序提醒须待平台资格与真机核实后才可启用。
  - 邀请来源与配对凭据完全分离；邀请关系不授予私人数据访问权，不做邀请排行、奖励或受邀者名单。

## 4. 认证、同步与 API 契约

- **账号与配对**：
  - 小程序为注册登录入口（`wx.login` 短效 code 换取本服务可撤销 session）；不默认索取手机号、头像或真实姓名；`AppSecret`、`session_key`、`OpenID` 严禁离开后端。采集前展示隐私说明并记录确认版本与时间（`privacy_consents`）。
  - 正式版 H5 必须通过小程序配对共享同一服务器账户，**不得以独立本机 H5 账户替代双端同步**。配对流程：发起浏览器持有私有领取凭证并展示配对码 → 已登录小程序确认 → 仅发起浏览器可凭领取凭证换取 session（仅知配对码无法领取）。配对码单次、短效、限次，轮询限流；H5 使用 `Secure`、`HttpOnly`、`SameSite=Lax` cookie，写入校验 `Origin` 并做 CSRF 防护。
- **API、时区与并发**：
  - 业务接口统一前缀 `/api/v1`（另有 `/healthz`、`/readyz`，不泄露敏感信息）；H5 使用同源相对路径 `/api/v1`（禁止任意跨域），小程序使用完整 HTTPS origin + `/api/v1`。
  - 记录日期一律按 `Asia/Hong_Kong`，事件时间存 `UTC`。
  - 所有私人资源必须从服务端 session 解析归属用户，**绝不信任客户端传入的所有者 ID**。
  - 服务器为权威数据源，首版不做离线编辑与自动合并（网络失败保留输入并明确提示未保存）。更新与删除必须校验版本，并发冲突返回 `HTTP 409` 及当前版本，**禁止静默覆盖**。
- **安全与生命周期**：
  - 登录、配对、导出实施限流；正文渲染不执行用户 HTML；CSV 导出须防御公式注入。
  - 账户删除须立即撤销所有会话并清除在线数据；最小化**删除抑制标识**独立受控保存至相关备份全部过期（初始保留目标 14 日），恢复旧备份后必须先执行删除抑制再对外开放，防止已删除账户复活。

## 5. 构建、代码风格与测试验证

- **工具链与命令**：已固定 Python `3.12`（`backend/requirements.txt` 与 `requirements-dev.txt`）与 Node `22` + `pnpm 9`（`frontend/package.json` 与 `pnpm-lock.yaml`），体重合理边界统一设为 `20.0` 至 `300.0` kg（`20000` 至 `300000` 克）。已验证命令如下（详见 [README.md](README.md)）：
  - 后端测试与检查：`cd backend && .venv/bin/pytest -v && .venv/bin/ruff check app tests alembic scripts && .venv/bin/ruff format --check app tests alembic scripts`
  - 后端迁移：`cd backend && DATABASE_URL="sqlite:///./data/qyd.db" .venv/bin/alembic upgrade head`
  - 前端测试、检查与构建：`cd frontend && pnpm test && pnpm lint && pnpm typecheck && pnpm build:h5 && pnpm build:mp-weixin`
  - 运维脚本隔离演练：`bash deploy/scripts/test_ops_scripts.sh`
- **代码风格**：Vue/JS 2 空格、Vue 组件 `PascalCase`；Python 4 空格、模块与函数 `snake_case`。首次实现时即配置格式化与 lint 并持续沿用。演示、测试与提审一律使用虚构数据。
- **重点测试与验收**：
  - 自动化核心覆盖：跨账户隔离（A 不可读写删 B 的任何资源）、`Asia/Hong_Kong` 跨日与未来日期拦截、整数克体重精度、缺失数据统计、幂等重复写入、`409` 版本冲突、配对码过期/重用/爆破/非发起者领取、会话撤销、CSV 公式注入防护、导出清理与账户删除抑制。
  - 真机界面验收：窄屏、虚拟键盘、系统大字体、安全区，覆盖 iOS Safari、Android Chrome、微信浏览器与微信小程序真机。
  - 公开收集数据前必须完成隔离恢复（含删除抑制验证）与版本回退演练。

## 6. Git、CI/CD 与 KCSMITSERVER 部署红线

- **Git 与 MR**：提交标题清晰（如 `Add weight trend statistics`）；MR 须说明行为变化、验证结果、Alembic 迁移与回退影响，涉及界面变更附截图。
- **CI 权限隔离**：MR 跑测试与构建，`main` 验证打包，受保护 release tag 发布（API 用不可变 image digest，H5 与小程序关联同一 commit SHA）。普通 CI job **严禁接触生产密钥、生产挂载或主机 Docker socket**；先跑通管理员固定部署入口再接入 CI，并加生产部署锁拒绝过时发布。
- **待核实环境清单**（部署前必须核实，严禁影响同机既有服务）：
  - 目标路径：`/data/compose/daka/`、`/data/appdata/daka/h5/`、`/data/databases/daka/`、`/data/secrets/daka.env`、NAS 独立加密备份目录。
  - 候选域名 `dakar.cpuhy.abrdns.com`（须核实 DNS、外网 443、TLS 续期与微信平台可接受性；不合要求则另选域名）、Caddy 网络名、`daka-api` alias、微信主体/类目/上传白名单及 Zabbix 监控接入条件。
- **Caddy 与发布顺序**：
  - Caddy 只读挂载 H5 固定父目录至 `/srv/daka-h5`，**保留 `/api` 前缀**（禁止用 `handle_path` 剥除前缀）；`/` 与 `/index.html` 设为 `Cache-Control: no-cache`，hash 资产长缓存；未知 API 返回 JSON 404。首次新增挂载若需重建 Caddy 容器，须安排窗口并验证原有站点。
  - 受控发布顺序：① 检查磁盘/产物/回退版本 → ② 用 **SQLite Online Backup API** 生成一致性快照、校完整性并加密传至 NAS（**禁止直接复制运行中 db 文件；备份失败立即中止变更**）→ ③ 执行向后兼容的 Alembic 迁移并更新 API（兼容现行与候选小程序，破坏性删字段延后）→ ④ 检查容器 readiness 并经 Caddy 做 smoke test → ⑤ 同文件系统原子替换 `index.html`（不删固定父目录，保留旧资产及至少两个回退版本）→ ⑥ 外网验证本站与同机既有站点 → ⑦ 同 SHA 上传小程序候选版（若用 GitLab File variable，按文件路径读取私钥而非将路径当 PEM；必要时手动上传）。
- **脱敏日志**：日志仅记录 request ID、状态与耗时，严禁记录 token、cookie、私人日记正文或敏感微信身份信息；接口响应不泄露堆栈.

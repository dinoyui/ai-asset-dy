# AI 视频创作管理台（Creation Console）

本地部署的短视频资产管理平台：创意收集 → 视频创作 → 数据中心 → 发布账号，配套人物资产、素材共享、角色权限与配置中心。前端 Vue 3 + Element Plus + Vite，后端 FastAPI + SQLAlchemy + SQLite。

## 交付状态

仓库内是**已清空用户业务数据**的可运行基线：

- 仅保留管理员账号 `admin`、系统配置与默认上传图标；其余账号、作品、快照、日志、登录态、用户图片均已清除。
- 登录页不再显示默认管理员凭据。
- 发布账号不预置演示数据；首次启动只初始化 5 个默认分类与 3 个默认素材库。
- 数据库不入库（`backend/ai_video_assets.db` 已加入 `.gitignore`）：首次启动自动创建空库与超管账号，本地业务数据只保留在各自机器上；需要带数据交付时用 `scripts/package.py --with-db`。

## 快速启动

### Windows 一键启动

双击根目录 `start.bat`：自动探测 Python/Node、按需安装依赖、释放端口、启动后端与前端并打开浏览器。

- 前端：<http://localhost:5173>
- 后端：<http://127.0.0.1:8000>
- 健康检查：<http://127.0.0.1:8000/api/health>
- 默认管理员：`admin / admin123456`（**登录后立即修改**）

### macOS / Linux 开发启动（推荐）

依赖：Python ≥ 3.9、Node.js ≥ 18（macOS 可 `brew install node`）。

```bash
# 1. 后端依赖（建议使用虚拟环境）
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -r backend/requirements.txt

# 2. 前端依赖 + 抖音采集所需的浏览器内核
cd frontend && npm install && npx playwright install chromium && cd ..

# 3. 一条命令同时启动前后端（自动检查/安装缺失依赖，Ctrl+C 一起退出）
python scripts/dev.py
```

- 前端：<http://localhost:5173>（Vite 热更新，`/api`、`/uploads` 已代理到后端）
- 后端：<http://127.0.0.1:8000>（代码热重载）
- 只想检查环境：`python scripts/dev.py --check`
- 跳过自动安装：`python scripts/dev.py --no-install`

抖音扫码登录需要图形会话：macOS 桌面直接可用；无桌面的 Linux 服务器用 Xvfb（`xvfb-run`）或改用浏览器扩展导入登录态。浏览器不在常见安装位置时，可用 `AVM_BROWSER_PATH` 指定可执行文件路径。

### 打包分发给同事（Windows + macOS）

```bash
python scripts/package.py                            # 生成 release/ai-video-assets-日期.zip
python scripts/package.py --with-db --with-uploads   # 连本地数据库与上传文件一起打包（含业务数据，谨慎）
```

- 包内**不含** `node_modules`、`.venv`、运行期数据库、抖音登录态（`backend/data/`）、用户上传文件（`backend/uploads/`）与 `.trae/`，避免把本机数据发给别人。
- 同事解压后只需要 Python ≥ 3.9 与 Node ≥ 18，然后一条命令起开发环境（缺依赖会自动安装）：
  - macOS / Linux：`python3 -m venv .venv && source .venv/bin/activate && python scripts/dev.py --install-browser`
  - Windows：`py -3 -m venv .venv && .venv\Scripts\activate && python scripts\dev.py --install-browser`
- 默认不带数据库时，首次启动会自动创建空库与 `admin / admin123456`；需要完整演示数据再用 `--with-db --with-uploads`。

多人协作约定：数据库、抖音登录态、上传文件都是**本机数据，不提交 Git**。若历史提交过数据库，执行一次 `git rm --cached backend/ai_video_assets.db` 即可停止跟踪（本地文件保留）。

### 手动启动

```bash
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```bash
cd frontend
npm install
npm run dev
```

生产环境可 `cd frontend && npm run build`，用 Nginx 托管 `frontend/dist` 并将 `/api`、`/uploads` 反代到后端。

### 本机常驻服务（Windows 计划任务）

本机由计划任务 `AI Video Assets Service` 独立运行后端，不依赖任何对话会话：

- 改完代码后必须双击根目录 `重启服务.bat`（或执行 `restart-service.ps1`），它会按命令行结束旧的 `serve:app` / `service_launcher.py` 进程再启动；**单纯 Stop/Start-ScheduledTask 不会结束旧进程**，改动不会生效。
- 局域网访问：<http://192.168.100.26:8000>；健康检查：<http://127.0.0.1:8000/api/health> 返回 `{"ok":true}`。
- 改前端源码后需重建：`cd frontend && npm run build`（清空 `dist/assets` 与 build 分两次执行）。

## 环境变量

| 变量 | 作用 | 默认值 |
| --- | --- | --- |
| `AVM_SECRET_KEY` | JWT 签名密钥，**生产必设** | 开发默认密钥 |
| `AVM_DB_PATH` | SQLite 绝对路径 | `backend/ai_video_assets.db` |
| `AVM_PROFILE_DIR` | 抖音公共登录态目录 | `backend/data/douyin_profile` |
| `AVM_PROFILE_ROOT` | 多账号登录态根目录 | `backend/data/douyin_profiles` |
| `AVM_NODE_MODULES` | 采集脚本依赖目录 | `frontend/node_modules` |
| `AVM_NODE_BIN` | 指定 node 可执行文件（PATH 未命中时） | 自动探测 |
| `AVM_BROWSER_PATH` | 指定扫码/登录使用的系统浏览器可执行文件 | 自动探测 Edge/Chrome/Chromium |
| `AVM_DOUYIN_CLI_BIN` | 指定 douyin-open-cli 可执行文件（官方通道，可选） | 自动探测 |

生产部署还需收紧 `main.py` 中的 CORS 配置，并修改默认管理员密码。

## 部署环境要求

### 基础运行（必需）

| 组件 | 要求 | 用途 / 缺失后果 |
| --- | --- | --- |
| Python | ≥3.9（本机 3.13.14） | 后端运行；`pip install -r backend/requirements.txt` |
| Node.js | ≥18（本机 v22.22.2） | 前端构建与开发服务 |
| 前端依赖 | `cd frontend && npm install` | 构建前端；缺失则无法启动前端与抖音采集 |
| 数据库 | `backend/ai_video_assets.db` | 首次启动自动创建（不入库），含默认分类、素材库与超管账号 |
| 上传目录 | `backend/uploads/` | 图标与用户图片；缺失则图片 404 |

### 抖音自动化（扫码登录 / 自动采集时需要）

| 条件 | 要求 | 缺失时的表现 |
| --- | --- | --- |
| 采集脚本 | `backend/collector/douyin_collect.mjs` | 扫码接口返回「浏览器采集组件缺失」 |
| Playwright | `frontend/node_modules` 内，或 `AVM_NODE_MODULES` 指向独立目录 | 扫码接口返回「浏览器采集依赖缺失」 |
| Chromium | `cd frontend && npx playwright install chromium` | 浏览器无法启动 |
| 图形会话 | 运行后端的用户能打开有头窗口；Linux 无桌面需 Xvfb | 无弹窗、无法扫码 |

依赖缺失时接口会明确报错并给出 `manual_hint`，**不会创建空账号，也不会把账号误标为「已登录」**。

### 前端反代（Nginx 托管 dist 时）

`/api` 与 `/uploads` 必须反代到后端；上传体积限制需 ≥ 后端设定。完整资产清单、数据库迁移步骤与自检清单见 `项目文档.md` 第 17 章。

## 验证

```bash
# 后端（需后端服务已启动）
python backend/smoke_test.py
# 前端（Playwright + Chromium）
cd frontend && node smoke_test.cjs
```

2026-12-08 交付验证：后端 **318/318**、前端 **195/195**、Vite 构建通过（最新功能迭代见 `项目文档.md` 第 65～70 章）。测试可通过 `AVM_TEST_DB_PATH` 指向临时库，避免污染交付数据；测试上传图片按当前项目路径自动回收，不残留于交付目录。

本周创作计划：首页「本周创作计划」弹窗按账号 × 周一至周日展示实际计划数据，并按更新节奏区分「暂无更新计划（待排期）」与「无需更新（非更新日）」；视频创作「发布」弹窗单行绑定发布账号并展示计划发布时间，除备注外字段必填；发布数据创意关联只显示当前账号未关联记录，作品详情标题可跳转抖音；发布数据与视频创作已取消删除，创意灵感抖音链接编辑态为禁用文本框、有绑定计划时禁止删除。

作品详情：「补充指标」标题行右侧提供紧凑的「同步 / 编辑」入口，编辑态在该行取消或保存；快照指标为空时自动回落到采集行，创作者中心同步会按 video_id 补齐历史快照并校准账号作品数，未录入差额随之归零。

首页宽度：统计卡片与更新任务卡片统一一行四列，窄屏下也不折行，卡片内容与宽度同步收紧。

更新提醒：首页提醒卡片与页头弹窗改为纯状态展示，已取消「去排期 / 一键排期」及自动生成创意接口；卡片上方为账号名称，下方为 `@账号责任人 + 更新节奏标签`，右侧显示「漏更 / 今天 / 明天 / 离线 · 日期」徽标。需要排期时在创意灵感页选择具体创意、制作人与日期。

发布数据同步：「同步创作者数据」入口在登录态下从抖音创作者中心读取本人作品全集，直接用真实可见性判定「正常 / 隐藏」，平台全集中不存在的历史作品标「删除」，并自动采集完播率、2s 跳出率、5s 完播率、平均播放时长；推荐页占比 / 同城页占比仍为手工补充。

隐藏对账（仅降级通道）：只有确认抓到完整公开列表（未被采集条数截断且条数与账号作品数相符）时才按差集标隐藏；只取「最近 N 条」或匿名首屏等部分列表时，仅把重新出现的作品恢复正常，不会把其余作品误标为隐藏。第 72 章起配置中心不再展示「降级采集作品数」，后端保留内部默认条数供降级通道使用。

入口定位（第 71～72 章起）：「我的账号 · 同步创作者数据」是**全量更新**——对所有已登录账号从创作者中心拉含隐藏作品的全集、带完播率等指标、一键直接写库；发布数据页「获取抖音数据」是**自定义更新**——走公开主页列表、选账号选条数、先预览再勾选导入（条数默认「全部」= 公开列表最多 50 条）。「我的账号」行内「更新」按第 72 章口径**只更新账号资料**（作品数 / 获赞 / 粉丝 / 头像等）并写一条历史快照，**不拉取作品、不写发布数据**；每日自动任务仍会同步发布数据（创作者中心优先、公开列表降级）。详见 `项目文档.md` 第 70～72 章。

扫码登录环境：新主机缺登录组件时不再向用户显示命令行。登录弹窗会在检测阶段识别环境，缺失时显示大白话引导与「一键修复环境」按钮（后端自动安装依赖与浏览器内核，需服务器联网），失败时引导把截图发给管理员。若自动修复受限于服务器网络/权限，由管理员按 `项目文档.md` 第 17 章补齐环境。

## 文档

- `项目文档.md`：功能、接口、配置、迁移部署指南（第 17 章，含 17.8 常驻服务与 GitHub 同步）、交付基线（第 18 章）与历次变更（第 19～70 章）
- `测试报告.md`：全量功能测试明细（历史记录）
- `start.bat`：Windows 一键启动脚本（日常常驻用 `重启服务.bat`）

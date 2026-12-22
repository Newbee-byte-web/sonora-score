# Sonora 声谱 · 独立网页计划

> 2026-12-20 · **M0–M9 本地版完成**：独立网页、真实本机账号与谱库、音频草稿、API 连接、
> 真实 Transkun + Beat This! 转谱、取消/重启恢复、同源服务、CSP 与集成验收均已走通。
> “完成”指**受信本机环境**；公网部署、HTTPS、邮件/OAuth、找回密码与人工校对不在本轮。

> **2026-12-22 v1.6.0 / API 0.9.0（当前）**：反馈“不清楚怎么弹 + 混音准确度不高”。混音改为 Demucs HTDemucs_6s 六轨隔离（独立 guitar 轨 + 同音高/起音 ±.05s 的其它五轨串音剔除），guitar 能量≥.97 保留原音频；3 shifts/seed0，混合阈值 onset.60/frame.50/min58ms/conf.55；六轨能量/候选门槛/剔除数入 report。三视图共用弦品数据，吉他卷帘上方新增随播放/seek更新的“现在怎么弹”cue（当前/下一音的弦+品、左右手动作、空弦/和弦/然后）。`engine_status`/`engine_repair` 改要求并补全 HTDemucs_6s 权重；不要求 HDEMUCS。准确率见 `logs/web/GUITAR_MIXED_VALIDATION.md`：本地可控合成混音 A 的 v1.5→v1.6 吉他 pitch F1 .565→.828、更难B .441→.732；纯独奏仍保留原路径 .915。**合成压力探针、同轨调参，不是用户原曲/留出泛化**；弦品仍约73%匹配恰合且为推荐指法，非原演奏者金标。API **0.9.0**、`SonoraApp/0.9`，guitar 14项就绪检查；旧 v0.8 报告只读兼容。旧HDEMUCS-other细节为历史记录，不再用于吉他任务。

> **2026-12-22 v1.5.0 / API 0.8.0**：工作台 `general` 多乐器模式已被 `guitar` 六线谱模式替换。实现采用 Guitar-tuned Basic Pitch → TabSampler（MIT vendored）弦品解码 → 吉他量化（保留弦品，处理同音高重叠）→ 三视图吉他化（六弦列卷帘/指板、Treble8vb 单谱表五线谱、带弦品的简谱）。支持边界为标准调弦、无变调夹、≤22品；弦/品是推荐指法而非原演奏者金标；混音只取 HDEMUCS other 声部且拍号/调性仍是模型估计。实现/验收细节见 `logs/web/GUITAR_MODE_VALIDATION.md` 与 `API_CONTRACT.md`。

## 目标

在保留现有单文件跟弹页（`dist/跟弹学习页_v2.html`）的前提下，做一个独立的新网页入口：

- 深色舞台 + 薄荷绿/金色光、波形/音符动效；桌面与手机可用；
- 顶部导航与头像：个人信息、切换账号、退出登录；
- 登录/注册/路由守卫；**真实本地 SQLite 账号**，谱库按账号保存并跨浏览器 context 同步；
- 工作台导入音频、试听、看波形、可改谱名、可恢复草稿；
- “模型连接”真实 health；通过本地桥接 **导入 → 转谱 → 阶段进度 → 停止/取消 → 保存谱库 → 打开/下载**。

### 本轮范围外（仍未做）

- 公网部署与 HTTPS 终止、正式域名/反向代理运维；
- 邮件验证、找回密码、OAuth、二次验证、管理员/账号注销后台；
- 人工逐音校对、MusicXML/PDF 导出、云端多实例队列；
- 多实例共享同一 `logs/web/jobs` 的文件锁（不建议同时启动两个实例）。

## 已定做法

| 主题 | 做法 |
|---|---|
| 技术栈 | 原生 HTML/CSS/JS，无构建步骤、无外链字体/图标；`web/` 独立存放 |
| 路由 | hash 路由：`#/` `#/login` `#/register` `#/app` `#/library` `#/connect` |
| 视觉 | `#06101c` 深色舞台 + 薄荷绿/琥珀金/紫；canvas 浮尘；`prefers-reduced-motion` 关闭动效 |
| 响应式 | 1440 / 390 无横向溢出；移动端折叠导航 |
| 账号 | SQLite（`logs/web/sonora.sqlite3`）；PBKDF2-HMAC-SHA256 310k + 随机盐；session token 只存 SHA-256 |
| 登录态 | `HttpOnly; SameSite=Lax; Path=/` Cookie `sonora_session`，30 天；localStorage 只缓存公开资料/邮箱，不存口令哈希 |
| 演示账号 | `demo@sonora.app / demo1234`（u_lin）、`mira@sonora.app / mira1234`（u_mira）；服务首次启动 seed，不覆盖已有用户 |
| 切换/退出 | 先 POST logout 清 Cookie；切换需在登录页重新输入目标密码，不无密码切换；活跃任务时阻止退出 |
| 谱库 | 服务器 `scores(user_id,id,payload)` 按 (user,id) 隔离；服务端强制 ownerEmail=当前用户；登录时补传旧本地本人谱 |
| 音频草稿 | Blob 在 IndexedDB；元数据（含 title）在 localStorage；刷新恢复；删除/完成时清理 |
| 格式 | 接受 MP3/WAV/FLAC/M4A/AAC/OGG/OGA/Opus/WMA/AIFF/AIF/AMR/WebM/MP4；浏览器 WebAudio 可解码则预览并转 WAV |
| API 密钥 | 只放 `sessionStorage['sonora.apiKey']`，不进 `localStorage` |
| API 连接 | `GET {baseUrl}/api/v1/health`；成功才显示“已连接”；默认同源 `http://127.0.0.1:8765` |
| 统一服务 | `web/bridge_server.py` 同时托管 `/web/` `/dist/`、`/api/auth/*`、`/api/scores`、`/api/v1/*`；一键 `启动Sonora.cmd` 或 `--open` |
| 转谱规则 | 钢琴模式新歌卷帘 = **Transkun 原始时长 + CC64 踏板延音**（C，不变）；通用模式 = HDEMUCS 去鼓 + Basic Pitch ONNX 音符原始时长（无踏板）；五线谱/简谱都走 PPQ 480 量化 |
| 取消/恢复 | 作业 JSON 快照 + 队列；queued 重启重新排队，processing 重启标中断；运行中取消终止 subprocess 并清理上传 |
| 保存/删除 | 完成后服务端谱库 upsert、移除草稿；谱库卡片可删除（只删服务器谱记录，不删磁盘文件） |
| 跟弹页 | 新歌在 `dist/jobs/<scoreId>.html` / `.mid`；**绝不覆盖 clean01、正式 dist、docs 副本** |

## 分阶段里程碑

### M0 · 计划与接口约定 — 完成
[PLAN.md](PLAN.md)、[API_CONTRACT.md](API_CONTRACT.md)、[README.md](README.md)、模块脚手架与 smoke 起点。

### M1 · 视觉框架与落地页 — 完成
品牌 Sonora 声谱 / “让练习有迹可循”，深色舞台、hero、动作条、试听样例卡、能力区、流程、CTA、页脚；桌面/手机。

### M2 · 登录 / 注册与本地会话 — 完成并升级
页面、校验、回跳；先做浏览器演示，M8 已换成服务器账号（旧 `passwordHash` 字段启动时剥离）。

### M3 · 顶部导航 + 头像菜单 — 完成
首页/工作台/谱库/模型连接；个人信息、切换账号、退出登录；Esc/空白关闭；切换和退出要求 password 或 logout。

### M4 · 音频导入 + 草稿 — 完成
拖放/回车/点击，时长/声道/采样率/波形/试听，WAV 转换与不能解码的保留路径；IndexedDB 草稿硬刷新恢复；**可编辑谱名**并随草稿保存。

### M5 · API 连接向导 — 完成
本机服务/自定义服务，三步提示，Base URL / 可选密钥 / 模型 ID，真实 health，失败原因、连接/断开。

### M6 · 本地桥接服务与持久化加固 — 完成
- `ThreadingHTTPServer` 单 worker + queue；health/models/jobs 列表/创建/查询。
- 真实流程：`preprocess.py` → `transkun.exe` → `midi_to_notes.py` → `beat_this.exe` → `build_structure.py` → `build_score.py` → A/raw/C → `build_staff.py` → `export_midi.py` → `build_page.py --out dist/jobs/…`。
- `logs/web/jobs/<jobId>.json` 快照；重启：queued 且上传在→重新排队；processing→`error`（interrupted）；终态保留。
- 取消：`POST /api/v1/jobs/{id}/cancel`：queued 立即 cancelled；processing 设 Event→停子进程（JobCancelled）→cancelled，无 result，清临时上传；二次取消 409。
- JobManager 优雅停止（Ctrl+C 终止当前子进程、保留排队）、作业/记录按 owner 隔离；失败可读、worker 不因单错退出。
- 限制：HTTP 320 MB、音频 900 s、单 CPU worker；每账号同时最多 3 个、整机 12 个排队/转谱中任务；启动时清孤儿上传；可选 Bearer token，但仍需登录会话。并发/速率以本机单用户为边界。

### M7 · 工作台作业 UI 与可用性 — 完成
- 真实 multipart `POST /api/v1/jobs`；阶段条、服务端阶段标签/百分比；轮询；**转谱中刷新恢复同一 jobId**。
- **取消按钮 + 确认 modal + “正在取消…” + 已取消面板**；取消后草稿保留可再试；401/404 状态有单独原因。
- 失败/取消态：原因 + 再试一次/收起保留草稿；完成：写谱库/清草稿/进谱库/打开跟弹页/MIDI；**删除谱库卡（确认）**。
- **焦点陷阱/关闭后回焦/aria-modal-labelledby/aria-live**；对触摸、窄屏、键盘操作友好。
- 现有 One night 示例仍指向正式页，原始数据不动。

### M8 · 真实账号后端 + 谱库隔离 — 完成（本地范围）
- `web/auth_service.py` SQLite：users/sessions/scores；PBKDF2 310k；会话 token 哈希；30 天；5 次失败/5 分钟按邮箱 throttling。
- `/api/auth/register|login|me|logout`；`/api/scores` GET/POST，`/api/scores/{id}` DELETE；`/api/v1/jobs*` 均需登录会话。
- Cookie HttpOnly/SameSite Lax/Path/Max-Age；无 localStorage token；退出删 session；重复邮箱 409；错误 401；越权 scores/jobs 404。
- 登录后同步服务器谱库；完成项目的 `syncProjectToServer`；旧本地本人谱登录时上传补同步；跨 origin 写用 Origin 白名单/403。
- 边界：没有邮箱验证、密码找回、OAuth、二次验证、管理员；SQLite 不加密；限流仅内存（重启重置）。

### M9 · 集成、打磨与本地“可运行” — 完成（未公网部署）
- 同源统一服务 + `/web/` `/dist/` 白名单（路径遍历防护、类型、Cache-Control）；根 `/` 重定向 `/web/`；保留旧 4321 静态兼容。
- CSP meta（`script-src 'self'`, `connect-src` 限 self/回环/https，无 `unsafe-eval`）；nosniff、Referrer-Policy、X-Frame-Options、no-store、Origin 检查。
- `--open`、`启动Sonora.cmd` 一键启动；`--db/--port/--host/--no-static/--token`，`SONORA_ALLOWED_ORIGINS` 追加允许来源；Ctrl+C 优雅停止。
- 错误/空/载入态、modal 可访问性、标题编辑、取消、库删除、旧密码哈希剥离、用后清理/兼容文档。
- 验收套件：UI 83 项、真实端到端 26 项、auth API 34 项、cancel API 16 项、UI cancel 8 项、job manager 12 项（均 PASS）。
- **未做**：公网部署/HTTPS、邮件/OAuth、隐私政策、备份运维、并发压力测试；不宣称生产可用。

## 数据模型

`localStorage['sonora.app.v1']`（version 2）：

```json
{
  "version": 2,
  "accounts": [{ "id": "u_lin", "name": "林夏", "email": "demo@sonora.app", "plan": "探索者" }],
  "sessionEmail": "demo@sonora.app",
  "connection": { "provider": "local-bridge", "baseUrl": "http://127.0.0.1:8765", "model": "transkun-2+beat-this", "status": "connected" },
  "projects": [{ "id": "web_…", "title": "Bridge E2E 15s", "ownerEmail": "demo@sonora.app", "link": "../dist/jobs/web_….html", "midi": "../dist/jobs/web_….mid" }],
  "drafts": [{ "id": "draft-…", "name": "…", "title": "…", "ownerEmail": "demo@sonora.app", "durationSec": 15.0 }],
  "activeJob": { "jobId": "job_…", "scoreId": "web_…", "ownerEmail": "demo@sonora.app", "status": "processing", "progress": 22, "stage": "transkun", "stageLabel": "Transkun 正在识别钢琴音符" }
}
```

- `sessionEmail` 只是界面缓存，每次启动用 `GET /api/auth/me` 确认；**口令哈希/明文/会话 token 都不在 localStorage**。
- API key 只在 `sessionStorage['sonora.apiKey']`；草稿 Blob 在 IndexedDB `sonora-audio` / `drafts`。
- `activeJob` 带 `draftId` 供刷新恢复与完成清理；`ownerEmail` 旧字段兼容，但权限以服务器 `user.id` 为准。

SQLite（`logs/web/sonora.sqlite3`）：
- `users(id PK, name, email UNIQUE NOCASE, password_hash, plan, created_at, color_a, color_b)`
- `sessions(token_hash PK, user_id FK→users ON DELETE CASCADE, created_at, expires_at, last_seen_at, user_agent)`
- `scores(user_id FK, id, payload JSON, created_at, updated_at, PRIMARY KEY(user_id,id))`
- 磁盘作业快照 `logs/web/jobs/<jobId>.json`；上传临时文件 `logs/web/uploads/<jobId>.<ext>`；成功或取消后清掉。

## 当前验收证据（2026-12-20 本地运行）

- `node --check web/app.js`、`py_compile`：通过。
- `web/smoke_test.py`：**83/83 PASS**（0 uncaught JS、0 unexpected console、0 站外请求）：
  真实服务器注册/登录/退出/Cookie、回跳、草稿硬刷新、切换需密码、改谱名、连接真实 health、模拟作业 multipart、
  刷新恢复同 jobId、完成同步服务器谱库、删除项目、手机布局。
- `web/bridge_smoke_test.py`：**26/26 PASS**（真实 CPU 15s WAV）：登录→health→POST→观察 transkun/beat/staff/page→
  谱库→服务器同步→新单文件页 95 音 12 小节 ♩83.33 E minor→官方 clean01/正式页/docs 摘要未变。
- `web/auth_smoke_test.py`：**34/34 PASS**：PBKDF2/会话哈希落库、HttpOnly、重复邮箱、错密码、注销、A/B 谱库隔离、
  越权删 404、evil Origin 403、拒 javascript: 链接、5 次失败 429。
- `web/cancel_smoke_test.py`：**16/16 PASS**：真实 queued 取消 + Transkun 运行中取消（0.56s）、无 player/MIDI、临时上传清理、activeJobs 0、跨账号 job 读/取消 404。
- `web/ui_cancel_test.py`：**8/8 PASS**：浏览器点取消→确认→已取消面板、草稿保留、无 JS 异常。
- `web/job_manager_test.py`：**12/12 PASS**：processing→error interrupted、queued 重启重跑、缺上传 error、终态保留、临时文件清理、优雅停止保留排队上传并于下轮重跑。
- 另：无 `bypass_csp` 的 Chrome 验证在 CSP 下正常渲染落地页且无 CSP violation；旧 4321 静态跨源登录/注销仍可用。
- 日志/截图在 `logs/web/`：`smoke_test.txt`、`bridge_smoke_test.txt`、`auth_smoke_test.txt`、`cancel_smoke_test.txt`、`ui_cancel_test.txt`、
  `job_manager_test.txt`；`01-landing.png` … `20-ui-job-cancelled.png`（`17`/`18`/`19` 真实 E2E，`20` 真实取消 UI）。

## 运行与验收

```powershell
# 一键启动（推荐）
.\启动Sonora.cmd
# 或手动
$env:PYTHONUTF8='1'
.\.venv\Scripts\python.exe web\bridge_server.py --open

# 快速自测（服务已启动；隔离测试可用 --port 8877 --db logs\web\test_smoke.sqlite3）
node --check web\app.js
.\.venv\Scripts\python.exe web\job_manager_test.py
.\.venv\Scripts\python.exe web\smoke_test.py
.\.venv\Scripts\python.exe web\bridge_smoke_test.py
.\.venv\Scripts\python.exe web\auth_smoke_test.py --db logs\web\sonora.sqlite3
.\.venv\Scripts\python.exe web\cancel_smoke_test.py
.\.venv\Scripts\python.exe web\ui_cancel_test.py
.\.venv\Scripts\python.exe web\home_section_test.py
```

登录 `demo@sonora.app / demo1234` → 模型连接（默认同源 8765）→ 测试连接 → 工作台导入 → 改谱名 → 开始转谱 →
中途可取消 → 完成进谱库 → 打开跟弹页 / MIDI。详细说明与边界见 [README.md](README.md)，接口见 [API_CONTRACT.md](API_CONTRACT.md)。

## 板块精修记录（一次一块）

### 第 1 块 · 首页 / 落地页 — 完成（2026-12-20）

- 顶部导航略放大：82px 高、brand 35px、nav 字号 14px、导航头像 42px；1440 与 390 无横溢。
- Hero 3D 翻转卡改为**悬停意图（hover intent）触发**（用户纠正：不是自动循环，也不能一碰就翻）：正面 One night 跟弹页截图 ↔ 背面“一束声音，三种读法”
  （1513 NOTES / 83 MEASURES / 480 PPQ / MIDI READY）；停留 0.45s 且移动 <16px 才触发，移动重置计时，快速扫过不触发；
  移出 0.18s 宽限后翻回正面，transition 0.95s；触屏不翻；悬浮标签带旋转漂浮；减少动态偏好下不翻转。
- 头像菜单新增 **我的谱子**（带生成数量；访客菜单显示“登录后查看”并登录后回跳）。新 protected 路由
  `#/my-scores`：仅本人生成谱，不含样例/草稿；计数条、空态、生成新谱/全部谱库、打开跟弹页/MIDI/删除。
- 修复 sync 谱库后 `/my-scores` 不重绘；首页 footer 旧“后端接入中”文案改正。
- 验收：`web/home_section_test.py` **40/40 PASS**，`web/smoke_test.py` 回归 **83/83 PASS**；报告
  `logs/web/HOME_SECTION_VALIDATION.md`，截图 `22`–`24`、`26`–`31`。
- **下一块建议：登录 / 注册页**（等用户确认后再动）。

### 第 2 块 · 工作台 — 完成（2026-12-21）

- 用户确认登录/注册页没有问题，跳过该块。
- 上方三块（导入音频 / MODEL LINK / YOUR SOUND）上下沿对齐，右栏两卡等高；错误/取消任务时也一起拉伸对齐。
- 「最近的谱面」重排：左卡是 One night **华丽播放按钮**，真实播本地 `web/assets/one-night-preview.mp3`，带进度和时间；
  点击喷出彩色的 `.flying-note` 缓慢音符（3.6–6.7s），播放时少量持续补充；暂停/切换路由停止并清理定时器；
  右卡只显示**最新生成的谱面**（按日期最新在前；没有则空态），样例不再作为普通近期卡片。
- 工作台新增**转谱模式**：`piano`（默认，Transkun 2 + Beat This!）和 `general`（HDEMUCS 去鼓 → Basic Pitch 0.4 ONNX →
  Beat This! → 量化 → 五线谱 → MIDI → 跟弹页）。鼓能量占比 <0.5% 时通用模式用原音频；结果 `durationMode:"general-raw"`，
  带 `result.general` 分离诊断；不输出鼓谱，是钢琴缩谱**实验初稿**。`model` 仍只校验 `transkun-2+beat-this`（连接服务 ID）。
- 真实小号 5.33s 测试暴露 Beat This! 不规则拍位（max=5）让 `build_structure.py` 72% 中止；现在回退近似 4/4 并在
  `timeSignatureSource` 标注 irregular/fallback approximate，小号作业 12 音/4 小节完成、4/4 与 BPM 是近似估计。
- **修复用户三次失败根因**：mido 默认 Latin-1 写 MIDI 元数据，中文曲名在「MIDI 导出」92% 抛 `UnicodeEncodeError`。
  `export_midi.py` 仅在遇到非 Latin-1 时改用 `MidiFile.charset='utf-8'`；ASCII 导出字节不变。旧失败曲目已重新导出并构建
  `dist/jobs/web_20261220_115104_467a.html`（1091 音符、12 页五线谱）。
- 验收：`web/workbench_section_test.py` **57/57 PASS**（含真实通用模式 UI 作业和中文标题、播放/暂停/飞音符/移动端/reduced-motion）；
  `web/transcription_general_test.py` **6/6**；`web/smoke_test.py` **83/83**、`web/home_section_test.py` **40/40**、
  `web/bridge_smoke_test.py` **26/26**、`tools/check_midi_export.py` **24/24**。
  报告 `logs/web/WORKBENCH_SECTION_VALIDATION.md`，截图 `33`–`41`。
- **2026-12-21 下午迭代 1（已完成）：模型连接 → 转谱引擎页**。双模式卡（钢琴独奏 / 多乐器·混合音乐）、当前工作台模式标记、
  `/api/v1/health` 的真实就绪探测（包 + 4 类权重、7/11 个检查项、缺失清单）、`engineCache` 占用、重新检测、
  未登录可拦截的 `/api/v1/engine/log` 最近日志弹窗；`startTranscription` 在模式 `ready:false` 时前置拦截。
  `web/engine_section_test.py` **49/49**，回归 smoke **83/83**、home **40/40**、workbench **57/57**、job_manager **12/12**。
  报告 `logs/web/ITERATION1_ENGINE_ROOM_VALIDATION.md`。下一块可选建议：通用模式转谱报告/边界提示。
- **2026-12-21 晚迭代 2（已完成）：首页滚轮翻卡 + 通用转谱报告 / 更明确失败指引**。Hero 改成悬停不翻、鼠标在卡片上滚轮才翻（向下→结果面、向上→正面；阈值+锁定；同向继续滚页面）；general 成功写
  `result.report`（引擎/音频选择/去鼓与鼓能量/总耗时与分阶段/音符/节拍回退 warnings/限制），谱库与最近完成卡有“转谱报告”弹窗；
  `failure{code,title,hint,stage,suggestedMode}` + 具体失败卡 + 改用钢琴模式重试草稿；新 `POST /api/v1/jobs/{jobId}/rerun`
  用服务器上 `00_audio.wav` 开新钢琴任务（不修改原谱）。服务版本 **0.5.0**。验收 workbench **82/82**、home **50/50**、
  transcription_report **26/26**、engine **49/49**、smoke **83/83**、job_manager **12/12**、transcription_general **6/6**；
  报告 `logs/web/ITERATION2_REPORT_AND_WHEEL_VALIDATION.md`，截图 53–57。
- **2026-12-21 晚迭代 3（已完成）：一键安装 + 中文环境体检**。新增 `安装Sonora.cmd` / `InstallSonora.ps1`：Python 3.12 检查、`.venv` 创建/修复、
  CPU torch/torchaudio → `requirements.lock.txt` 固定依赖、缓存/端口检测、自动启动打开；修复 lock 文件内隐藏 BOM。新增 `#/checkup` 与
  `GET /api/v1/checkup`（服务 **0.6.0**）：ready/attention/blocked 中文摘要、基础环境、按模式缺失项与“怎么修”、模型缓存、下一步建议。
  验收 `environment_check_test.py` **48/48**、engine **49/49**、home **50/50**、transcription_report **26/26**、workbench **82/82**、smoke **83/83**、
  job_manager **12/12**、transcription_general **6/6**；真实 `安装Sonora.cmd -Port 8899 -NoOpen` 成功启动并体检 ready。报告
  `logs/web/ITERATION3_INSTALL_CHECKUP_VALIDATION.md`，截图 60–62。
- **2026-12-21 晚迭代 4（已完成）：练琴体验**。`60_page/跟弹学习页_v2.html` 新增练琴面板：30–100% 速度滑条（5% 步进；
  30/50/70/85/100 五个可点速度点）、默认开启可取消的 3-2-1 倒计时、可选节拍器（按真实拍点与第一拍重音）、A-B 循环（当前时刻设点、
  B 晚于 A ≥0.2s、循环不重新倒数、清除恢复全程）、暂停后从当前附近音符起音续播（±1.25s、提示实际锚点）。
  **不伪造左右手**：当前转谱无任何可靠手别来源，明确显示“手别未知”并锁定 L/R；完整 L/R 数据时才解锁，
  单手实际过滤卷帘、键盘、声音、活跃计数与续播锚点。验收 `tools/practice_page_test.py` **84/84**，新旧模板
  `browser_smoke.py` 各 **105/105**，`web/workbench_section_test.py` **82/82**（真实通用任务产出新版页面）。服务 API 仍 **0.6.0**；
  报告 `logs/web/ITERATION4_PRACTICE_VALIDATION.md`，截图 66–73。正式 `dist/跟弹学习页_v2.html` 原字节不动，旧谱不改写，
  新转谱/重跑页使用新模板。
- **2026-12-21 晚 v1.4.1（已完成）：公开包异地使用修复**。用公开 v1.4.0 ZIP 在隔离目录复现示例音频缺失、示例/主页/谱库打开 404、
  连接成功缺 Beat This!+HDEMUCS 权重却没有修复入口。新增原创 11.8s 示例（`build_public_demo_audio.py` → 真实钢琴转谱 24 音/5 小节，
  发布 `web/assets/sonora-demo.wav`、`sample-sonora.html`、`sample-sonora.mid`，替换 `sample-roll.png`，迁移 localStorage 旧示例卡，
  去掉所有旧 One night/`../dist/跟弹学习页_v2.*` 链接与硬编码）。新增 API **0.7.0** 的需登录 `GET/POST /api/v1/engine/repair`
  （`web/engine_repair.py`）：只补 Beat This!/HDEMUCS 自动权重，.part+Range 续传、字节+SHA256 校验、进度、幂等，
  缺依赖/包内权重 409 转安装器；引擎页增加“模型权重一键补全”横幅/进度条/完成后自动重新检测到 2/2。
  `engine_repair_test.py` **23/23**（含掉线自动 Range 续传）、`public_portability_test.py` **30/30**；真实空 Torch 缓存浏览器补全见报告
  `logs/web/ITERATION4_1_PUBLIC_PORTABILITY_VALIDATION.md`。服务 0.7.0。

## 下一步（可选，不属于本轮）

先补人工校对/修订、导出 MusicXML/PDF 与更多账号安全；若上线再补 HTTPS/域名、邮件或 OAuth、备份、后台部署与并发压测。

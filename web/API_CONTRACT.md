# Sonora 本机服务 API 约定 v0.8（已实现本地版）

> 实现：`web/bridge_server.py` + `web/auth_service.py` + `web/transcribe_job.py`。
> 默认 `http://127.0.0.1:8765`，只监听回环地址；**本机个人版，不是公网生产 API**。
> 同一个源同时提供 `/web/`、`/dist/` 静态文件、账号/谱库和转谱作业。
> 前端默认服务 ID：`transkun-2+beat-this`（标识整个本地桥接服务；实际模式由工作台 `transcriptionMode` 选择）。
> 2026-12-22 凌晨 v1.5.0 / API **0.8.0**：多乐器 `general` 模式替换为 `guitar` 六线谱模式；health `transcriptionModes` 为 `piano` → `guitar`，features 增加 `guitar_transcription`、`guitar_string_fret`、`guitar_views`。`general` 不再是可提交的 `transcriptionMode`（旧的 `general` 报告仍可只读查看，旧通用谱页按原样保留）。钢琴模式与 Transkun 不变。

## 0. 通用约定

- JSON 响应 `Content-Type: application/json; charset=utf-8`，`ensure_ascii=False`。
- 错误：HTTP 4xx/5xx + `{ "ok": false, "error": "用户能看懂的中文原因" }`。
- **登录态**：浏览器用 `POST /api/auth/login` / `register` 后拿到的会话 Cookie：
  `sonora_session=<opaque>; Path=/; HttpOnly; SameSite=Lax; Max-Age=2592000`。
  不返回 token 到 JSON；DB 只存 token 的 SHA-256。浏览器请求用 `credentials: include`。
- **鉴权**：
  - `/api/auth/register|login|logout|me` 不需要 session（me/logout 自己检查）。
  - `/api/scores*`、`/api/v1/jobs*` 需要登录会话；`/api/v1/jobs` 列表与详情按当前 user id 过滤，其他账号返回 404。
  - 健康检查在**未设置 token 时**公开；若设了 `--token` / `SONORA_BRIDGE_TOKEN`，则除 auth 外需要
    `Authorization: Bearer <token>` **或**有效登录会话（浏览器登录后可直接用）。
  - `--token` 只是额外一层 API 密钥，不替代登录隔离。
- **CORS**：只回显同源、回环同端口（127.0.0.1 / localhost）和旧静态 `http://127.0.0.1:4321` 的 Origin，
  且 `Access-Control-Allow-Credentials: true`；其他来源默认不回显，写方法带不允许的 Origin → **403**。
  需要额外来源时设 `SONORA_ALLOWED_ORIGINS=https://a.example,http://localhost:9999`（逗号分隔）。
- **安全响应**：`X-Content-Type-Options: nosniff`、`Referrer-Policy: no-referrer`、`X-Frame-Options: DENY`，
  JSON `Cache-Control: no-store`；`web/index.html` 用 CSP meta（script-src self；无 unsafe-eval）。
- **上传/容量**：HTTP 请求体上限 320 MiB（`335,544,320 B`）；音频时长 ≤ 900 秒；一个 CPU worker 顺序执行；
  每账号同时最多 3 个、整机最多 12 个 `queued/processing` 任务（超过返回 400）。启动时清理无主/终态的 upload 临时文件。
- 路径只由服务端生成：`scoreId=web_…`、`jobId=job_…`；上传文件名先取 basename。静态只开放 `/web/`、`/dist/`。

## 1. 健康检查、模型与引擎就绪

```http
GET /api/v1/health
Accept: application/json
Authorization: Bearer <api key>          ; 仅在服务设置 token 时需要（或带登录 Cookie）
```

HTTP 200：

```json
{
  "ok": true,
  "serviceName": "sonora-local-bridge",
  "version": "0.8.0",
  "engineReady": true,
  "models": [
    { "id": "transkun-2+beat-this", "name": "Transkun 2 + Beat This!",
      "description": "Sonora 本地桥接服务：同一连接下提供钢琴独奏与吉他六线谱两种模式",
      "durationMode": "raw+pedal" }
  ],
  "transcriptionModes": [
    { "id": "piano", "name": "钢琴独奏", "badge": "默认 · 更精细",
      "engine": "Transkun 2 + Beat This!", "bestFor": "清晰的钢琴独奏录音",
      "description": "Transkun 2 识别钢琴音符，Beat This! 估计节拍；保留踏板与钢琴细节，量化到五线谱、卷帘与 MIDI。",
      "ready": true, "missing": [],
      "requirements": [
        { "kind": "package", "id": "torch", "label": "PyTorch", "ready": true },
        { "kind": "weight", "id": "transkun_weights", "label": "Transkun 2 权重", "ready": true, "bytes": 56408978 }
      ] },
    { "id": "guitar", "name": "吉他六线谱", "badge": "吉他 · 弦品对应",
      "engine": "HDEMUCS other 声部 + Guitar-tuned Basic Pitch ONNX + TabSampler 指法解码", "bestFor": "清晰的原声/电吉他独奏，或以吉他为主的伴奏录音",
      "description": "独奏保留原音频，混合录音取 HDEMUCS other 声部；Guitar-tuned Basic Pitch 识别音高，TabSampler 解码标准调弦六弦品位，出吉他卷帘、吉他五线谱与吉他简谱。",
      "ready": true, "missing": [],
      "requirements": [
        { "kind": "package", "id": "onnxruntime", "label": "ONNX Runtime", "ready": true },
        { "kind": "weight", "id": "hdemucs_weights", "label": "HDEMUCS 声部分离权重", "ready": true, "bytes": 334697255 }
      ] }
  ],
  "engineCache": {
    "label": "本地模型权重缓存", "totalBytes": 472394818,
    "items": [
      { "id": "transkun_weights", "label": "Transkun 2 权重", "location": "Transkun 包内默认权重",
        "present": true, "bytes": 56408978 }
    ]
  },
  "engineProbe": { "checkedAt": "2026-12-21T15:42:04",
                   "method": "local package + weight-file check (no inference started)" },
  "limits": { "maxUploadBytes": 335544320, "maxAudioSeconds": 900.0, "concurrency": 1,
              "maxActiveJobsPerUser": 3, "maxActiveJobsTotal": 12 },
  "features": ["accounts", "scores_sync", "audio_upload", "background_jobs",
               "job_cancel", "job_resume", "player_page", "midi_export",
               "guitar_transcription", "guitar_string_fret", "guitar_views",
               "environment_checkup", "engine_repair"],
  "activeJobs": 0,
  "authRequiredForJobs": true
}
```

- 前端要求 `ok:true`、HTTP 200，并在 `models` 非空时要求填写的模型 ID 在列表中；超时 6.5s。
- 另有 `GET /api/v1/models` → `{ok:true, models:[…]}`。
- `activeJobs` = 当前内存中 `queued` + `processing` 数量。
- `models` 仍只有服务连接 ID `transkun-2+beat-this`，它**不代表只能做钢琴**；真正的模式是 `transcriptionMode`（缺省 `piano`，兼容旧客户端）。两个模式共用同一个连接 ID、同一个 `/api/v1/jobs` 与 `model` 字段。
- `transcriptionModes` 稳定顺序为 `piano` → `guitar`，每项有 `ready`（布尔，非字符串）、`missing`（用户可读的缺项名数组）、`requirements`（`kind: package|weight`，`ready`，权重还带 `bytes`）、`engine/badge/bestFor/description`。实测完整环境：piano 7 个检查项、guitar 11 个（示例 JSON 为省略版）。
- 就绪检查由 `web/engine_status.py` 完成：只查已安装包与已知权重文件（Transkun 包内 `2.0.pt`、Beat This! Torch Hub 权重、HDEMUCS Torch Hub 权重、Basic Pitch 包内 ONNX），**不导入模型、不运行推理**。空 Torch Hub 或缺少权重时，`ready:false` 并把缺项写进 `missing`。
- `engineCache.totalBytes` 是当前存在的上述 4 类权重字节数之和；`items[].location` 只有相对位置标签，不返回本机绝对路径。`engineProbe.checkedAt` 是服务端本地时间（无时区）。
- `engineReady` = 任一模式的 `ready` 为 true；界面以每模式 `ready` 为准。若所有模式都未就绪，前端连接状态可为已连上服务，但工作台会在 `POST /api/v1/jobs` 前拦截并在引擎页说明缺项。

### 1.1 最近转谱日志

```http
GET /api/v1/engine/log
Cookie: sonora_session=…        ; 必须登录；不读取其他账号的记录
```

HTTP 200（从当前账号最近一条**有日志文件**的任务读取尾部最多 16 KB）：

```json
{ "ok": true, "jobId": "job_…", "scoreId": "web_…", "title": "曲名", "status": "ready",
  "logFile": "logs/web/jobs/web_….log", "sizeBytes": 11606, "truncated": false, "tail": "…" }
```

- 没登录 → 401；当前账号没有任务日志 → 404 `{"ok":false,"error":"还没有可查看的转谱日志。…"}`。
- 仅使用作业记录里由服务端生成的 `logFile`，并限制在 `logs/web/jobs/` 下；`tail` 以 UTF-8 replace 解码。前端通过模态框以文本转义显示，不执行日志里的 HTML。
- 这是本机诊断入口，不是完整的日志管理/归档 API；其他账号返回 404，不泄露任务名或路径。

### 1.2 环境体检（v0.6 新增，只读）

```http
GET /api/v1/checkup
Accept: application/json
Authorization: Bearer <api key>   ; 仅在服务设置 token 时需要（或带登录 Cookie）
```

- 与 health 一样免登录（若服务设了 `--token` 仍受 Bearer/Cookie 校验）；不写入、不启动推理、不下载权重。成功 HTTP 200，`version:"0.8.0"`，`ok:true`，`schemaVersion:1`，`generatedAt` 为服务端本地时间。
- 核心字段：

```json
{
  "ok": true, "schemaVersion": 1, "version": "0.8.0", "serviceName": "sonora-local-bridge",
  "summary": { "status": "ready", "title": "环境就绪，可以开始转谱", "detail": "…",
               "blocking": 0, "warnings": 0, "readyModes": 2, "totalModes": 2 },
  "environment": { "pythonVersion": "3.12.7", "pythonCompatible": true, "pythonRequirement": "3.12.x",
                   "projectVenv": true, "venvActive": true, "platform": "Windows", "machine": "AMD64",
                   "cpuCount": 32, "diskFreeBytes": 1378000000000,
                   "installerFiles": { "cmd": true, "powershell": true } },
  "checks": [
    { "id": "python", "label": "Python 版本", "status": "ok", "summary": "Python 3.12.7",
      "detail": "Sonora 需要 Python 3.12.x。", "fix": null },
    { "id": "venv", "label": "项目虚拟环境", "status": "ok", "summary": ".venv 正在使用", "fix": null },
    { "id": "disk", "label": "可用磁盘空间", "status": "ok", "summary": "1234.5 GB", "fix": null },
    { "id": "server", "label": "本地服务端口", "status": "ok", "summary": "127.0.0.1:8765 正在响应", "fix": null }
  ],
  "modes": [{ "id": "guitar", "name": "吉他六线谱", "ready": false,
              "requirements": [{ "kind": "package", "id": "onnxruntime", "label": "ONNX Runtime",
                                 "ready": false, "fix": "关闭正在运行的 Sonora 服务窗口，双击 … 安装Sonora.cmd …" }] }],
  "cache": { "label": "本地模型权重缓存", "totalBytes": 472394818, "cachedCount": 4, "totalCount": 4,
             "items": [{ "id": "hdemucs_weights", "label": "HDEMUCS 声部分离权重", "present": true, "bytes": 334697255 }] },
  "recommendations": ["直接回到工作台开始转谱；…"],
  "note": "只读检查：不会启动推理、下载模型权重或修改文件。"
}
```

- `summary.status`：`ready`（环境就绪）｜`attention`（可以继续，但有提醒；如仅缺首次自动下载的权重）｜`blocked`（缺依赖/不兼容，需要修复）。`blocking/warnings` 分别给出阻断项/提醒数，`readyModes/totalModes` 是两模式就绪统计。
- `environment` 不含绝对路径、用户名、邮箱或 token；`checks[].status` 为 `ok|warn|error`，非 ok 项和缺失的 `modes[].requirements[]` 都带中文 `fix`。缺失 weights 时按 id 区分：`beat_this_weights`/`hdemucs_weights` 可首次自动下载（提醒），`transkun_weights`/`basic_pitch_weights` 属于需修复安装（阻断）。`cache.cachedCount/totalCount` 只清点4类权重。
- 前端路由 `#/checkup`（导航“环境体检”，访客可看）自动/手动调用同源此接口；“重新体检”重新 GET。接口错误/旧版本返回非 JSON/404 时页面显示可读错误和重试入口。公开服务 `version:0.8.0`；此前0.5客户端可不识别 `environment_checkup` feature 而忽略。

### 1.3 模型权重补全（v0.8 新增，需登录）

自动补全的只有 Torch Hub 缓存的两个权重：Beat This! 节拍权重（81,058,141 B）与 HDEMUCS 声部分离权重（334,697,255 B）。不执行 pip、不改 `.venv`，不处理缺失的 Python 包或包内权重（这些仍请关闭服务后运行 `安装Sonora.cmd`）。

```http
GET /api/v1/engine/repair
Cookie: sonora_session=…       ; 必须登录

POST /api/v1/engine/repair      ; 无请求体；开始补全正在缺失的自动权重
Cookie: sonora_session=…
```

HTTP 200 / 202（`{"ok":true,"repair":{…}}`；POST 启动成功为 202）：

```json
{ "status": "running", "message": "正在准备下载缺失的模型权重…", "error": "",
  "phase": "preparing", "currentId": "", "currentLabel": "",
  "targets": [{ "id": "beat_this_weights", "label": "Beat This! 节拍权重", "bytes": 81058141 },
              { "id": "hdemucs_weights", "label": "HDEMUCS 声部分离权重", "bytes": 334697255 }],
  "completedBytes": 0, "totalBytes": 415755396,
  "startedAt": "2026-12-21T20:43:14", "finishedAt": null,
  "missingWeightIds": ["beat_this_weights", "hdemucs_weights"], "manualRequired": [] }
```

- `GET` 需要登录（未登录 401）；返回最近任务与 `missingWeightIds/manualRequired` 轻量提示，不触发下载。`status`: `idle|running|completed|failed|needs_installer|ready`。
- `POST` 也需登录和同源 Origin。如果只缺这两个自动权重：成功启动/已在运行 → 202，`repair.status="running"`，后台下载并在 `completedBytes/totalBytes` 上报进度；重复 POST 幂等。无缺失 → 200 `status="ready"`。缺包/包内权重/Transkun 包内权重 → 409 `{"ok":false,"error":"还缺少需要安装器处理的组件：… 请关闭 Sonora 服务窗口，再双击安装Sonora.cmd。","repair":{…status:"needs_installer"…}}`，**不会假装已修复**。
- 下载只走固定官方 URL；临时写 `.part`，支持 HTTP Range 续传，字节数必须等于预期、SHA-256 必须匹配才原子改名为缓存文件。已通过校验后 `_missing` 复查，两个模式都 ready 才置 `completed`；失败置 `failed`，保留可读 `error` 供重试。
- 前端转谱引擎页在已连接且报告缺失权重时显示“MODEL WEIGHT REPAIR”面板：列出缺失名称/大小、“一键补全 N 项权重”按钮、下载进度条；`running` 时按钮禁用，每 800ms 轮询 `GET`，完成后自动回到健康检查看到 `2/2 个模式已就绪`。需要安装器的缺项只给说明和环境体检入口。
- 权重目录使用 Torch Hub 同款缓存位置（尊重 `TORCH_HOME` / `XDG_CACHE_HOME` / `~/.cache/torch`），不返回绝对路径；服务重启不保留内存中的任务进度（磁盘上已完成的权重仍在）。

## 2. 账号 API（v0.3 新增，已实现）

### 2.1 注册

```http
POST /api/auth/register
Content-Type: application/json

{ "name": "林夏", "email": "you@example.com", "password": "至少8位" }
```

- 名字 2–40 字符；邮箱格式/长度检查、转小写；密码 8–128 位；重复邮箱 → 409。
- 成功 **201**：`{ "ok": true, "user": {id,name,email,plan,createdAt,colorA,colorB,accountType:"server"} }`，
  同时 `Set-Cookie: sonora_session=…; HttpOnly; SameSite=Lax; Path=/; Max-Age=2592000`（自动登录）。
- 口令只以 PBKDF2-HMAC-SHA256（310,000 次、16 字节随机盐、每用户随机 salt）摘要入库。

### 2.2 登录 / 当前用户 / 登出

```http
POST /api/auth/login      { "email": "...", "password": "..." }   → 200 + Cookie
GET  /api/auth/me                                                  → 200 {"ok":true,"user":{…}} | 401
POST /api/auth/logout                                              → 200 {"ok":true} + 过期 Cookie
```

- 错误邮箱/密码统一 401“邮箱或密码不正确。”，并做等价 PBKDF2 计算；不透露账号是否存在。
- **按邮箱限流**：5 次失败 / 5 分钟窗口；达到后第 6 次以及冷却期内正确密码也返回 429
  “登录尝试次数过多，请约 5 分钟后再试。”。限流在内存，重启清空；成功登录会清零该邮箱失败记录。
- 会话：256-bit 随机 token，DB 只有 SHA-256 哈希，30 天过期；`/me` 会更新 `last_seen_at`。
- 每条会话可单独 logout（删除 token_hash）；Cookie 过期 `Max-Age=0`。尚未做“退出所有设备”。

### 2.3 谱库（按用户隔离）

```http
GET    /api/scores                 → 200 {"ok":true,"scores":[<payload>, …]}
POST   /api/scores                 → 201 {"ok":true,"score":{…}}  （按 user_id,id upsert）
DELETE /api/scores/{id}            → 200 {"ok":true,"deleted":id} | 404
```

- 都需要登录；只能读写/删除自己的行。请求里的 `ownerEmail` 会被强制改成会话用户邮箱。
- POST body 是前端项目对象（`id,title,artist,durationSec,noteCount,measureCount,bpm,key,badge,status,createdAt,sourceType,link,midi,buildId`）。
- 校验：`id` 匹配 `[A-Za-z0-9_.-]{1,128}`，`title` 非空且 ≤200，`link` 必填 ≤1000，`midi` 可选 ≤1000；
  链接只允许相对路径或 `http(s)`，`javascript:` 等 → 400。整个 JSON body ≤256 KiB。
- 旧版浏览器本地已完成项目在登录时补传到服务器；`GET` 以 `created_at DESC, id DESC` 返回。
- 删除只删谱库记录，不删 `dist/jobs/` 或 `曲目/` 磁盘文件（目前没有“清磁盘产物”API）。

## 3. 转谱作业 API

### 3.1 新建（需登录）

```http
POST /api/v1/jobs
Content-Type: multipart/form-data
Accept: application/json
Cookie: sonora_session=…
```

| 字段 | 类型 | 说明 |
|---|---|---|
| `audio` | file，必填 | 音频。前端能 WebAudio 解码时先转 WAV（原始采样率、≤2 声道 PCM16）；不能解码时发送原文件 |
| `model` | string，可选 | 默认 `transkun-2+beat-this`；目前只支持这一个 |
| `transcriptionMode` | string，可选 | `piano`（默认，Transkun 2 钢琴）或 `guitar`（吉他六线谱：吉他聚焦音频 + Guitar-tuned Basic Pitch + TabSampler 弦品解码）；其他值 400。旧 `general` 值已不再接受 |
| `title` | string，可选 | 曲名，最长 80 字符；缺省为文件名去扩展名；前端可编辑后提交 |
| `originalFilename` | string，可选 | 展示用原始文件名，会取 basename |

响应 **202**：

```json
{
  "ok": true, "jobId": "job_20261220_004228_4a3257", "scoreId": "web_20261220_004228_d90e",
  "status": "queued", "progress": 0, "stage": "queued",
  "stageLabel": "已排队，等待转谱槽位", "model": "transkun-2+beat-this",
  "transcriptionMode": "piano", "createdAt": "2026-12-20T00:21:13"
}
```

- 上传先落 `logs/web/uploads/<jobId>.<ext>`，随后入队。成功后 worker 用新目录 `曲目/<scoreId>/`（不覆盖 clean01）。
- 缺少 `audio`、<100 B、模型不支持、multipart/格式问题、超过 body 上限 → 400 错误 JSON。
- `GET /api/v1/jobs` → `{ok:true,jobs:[…]}` 当前用户最近 20 条摘要（**不含完整 result**、按 created 倒序）。
- 新 `scoreId` 以 `web_` 开头；`jobId` 以 `job_` 开头；所有权按会话 user id（`ownerId`），旧记录有 `ownerEmail` 兼容。

### 3.2 查询作业（需登录，本人）

```http
GET /api/v1/jobs/{jobId}
```

- 非本人/不存在 → 404（不泄露别人的任务）。
- 排队/处理中示例：

```json
{
  "jobId": "job_20261220_004228_4a3257", "scoreId": "web_20261220_004228_d90e",
  "status": "processing", "progress": 22, "stage": "transkun",
  "stageLabel": "Transkun 正在识别钢琴音符", "title": "Bridge E2E 15s",
  "sourceFilename": "Bridge E2E 15s.wav", "model": "transkun-2+beat-this",
  "transcriptionMode": "piano",
  "ownerId": "u_lin", "ownerEmail": "demo@sonora.app",
  "createdAt": "2026-12-20T00:21:13", "updatedAt": "2026-12-20T00:21:23",
  "error": null, "result": null
}
```

实际阶段/进度（离散，不伪造连续百分比）：

| stage | progress | 含义 |
|---|---:|---|
| `queued` | 0 | 已入队 |
| `starting` | 2 | worker 开始 |
| `copy` | 3 | 保存源音频 |
| `preprocess` | 8 | soundfile 解码/重采样 44.1k WAV |
| `transkun` | 22 | Transkun 识别钢琴音高（耗时最长） |
| `separate` | 22 | 仅吉他模式：HDEMUCS 得到 drums/bass/other/vocals 源能量；以吉他为主（other ≥98% 且 drum <0.5%）时保留原音频，否则用 HDEMUCS `other` 声部 `30_guitar_focus.wav` 聚焦吉他 |
| `guitar` | 42 | 仅吉他模式：Guitar-tuned Basic Pitch ONNX → 置信度过滤 → TabSampler 可演奏性弦品解码；阈值 onset 0.70 / frame 0.40 / 最短 58 ms / 最低置信度 0.55 |
| `notes` | 58 | 读 MIDI → 音符和踏板 JSON |
| `beat` | 62 | Beat This! 估计节拍 |
| `structure` | 72 | 节拍/小节/调性；Beat This! 拍位不在1..2/3/4时回退近似4/4，`timeSignatureSource` 标注 irregular fallback（短片段/非钢琴可能发生） |
| `score` | 78 | 量化成谱面 PPQ 480 |
| `roll` | 82 | 钢琴模式生成 C 卷帘（原始时长 + 踏板延音）；吉他模式用 Basic Pitch 原始音符时长与推断弦品（`durationMode:"guitar-raw"`） |
| `staff` | 86 | Verovio 五线谱 SVG |
| `midi` | 92 | 谱面 MIDI |
| `page` | 95 | 单文件跟弹页 |
| `done` | 100 | 完成 |

**completed `status:"ready"`**：`result` 示例（实际本次为 95 音、12 小节、♩83.33、E minor；`buildId` 随运行变化）：

```json
{
  "scoreId": "web_20261220_004228_d90e", "title": "Bridge E2E 15s", "artist": "",
  "durationSec": 15.0, "noteCount": 95, "measureCount": 12, "bpm": 83.33,
  "key": "E minor", "keySig": "1=E (minor)",
  "playerUrl": "../dist/jobs/web_20261220_004228_d90e.html",
  "midiUrl": "../dist/jobs/web_20261220_004228_d90e.mid",
  "buildId": "f1f00de1da8b", "htmlBytes": 3017416, "midiBytes": 831,
  "createdAt": "2026-12-20T00:42:50", "durationMode": "raw+pedal",
  "transcriptionMode": "piano", "transcriptionEngine": "Transkun V2 (pip transkun 2.0.1 default checkpoint)",
  "stageSeconds": {"preprocess": 1.52, "transkun": 12.8, "notes": 1.02, "beat": 4.3, "staff": 1.01, "page": 0.25},
  "runtimeSeconds": 22.36,
  "log": "logs/web/jobs/web_20261220_004228_d90e.log"
}
```

吉他模式成功结果的 `transcriptionMode` 为 `"guitar"`，`transcriptionEngine` 为
`"Guitar-tuned Basic Pitch ONNX + TabSampler string/fret decoder"`，`durationMode` 为 `"guitar-raw"`，
并带 `guitar` 诊断：`drumEnergyShare`、`otherEnergyShare`、`separatedMix`（`30_guitar_harmonic.wav`）、
`guitarFocus`（`30_guitar_focus.wav`）、`selectedAudio`、`guitarFocusUsed`、`drumSeparationUsed`
（兼容别名）、`sourceEnergyShare`。`20_perf_primary.json` 的每个 note 多出 `string`（0=低E…5=高e）、
`fret`（0..22）、`stringNumber`（1=高e…6=低E）、`confidence`、`positionPosterior`、`alternatives`；
它是标准调弦吉他谱，不输出钢琴踏板（`pedal: []`）。`score.guitar.positions` 与 `score.code` 等长，
按 `eventId` 对齐，含 `eventId,string,fret,stringNumber,positionPosterior,confidence,alternatives`。
`positionPosterior` 是 Sonora 吉他预设下的未校准排序分数，不是概率置信度；同一音高的其它按法在
`alternatives`。吉他模式也兼容含 repeat 的同音高快速音：量化后若同音高重叠，会先裁短前音或保留
置信度较高者，并记录 `score.guitar.overlapTrimmed` / `overlapDropped`，不再让整任务失败。
中文/非 Latin-1 曲名在导出 `44_score_export.mid` 时改用 UTF-8 元数据；ASCII 曲名的文件保持原字节。

**结构化转谱报告**（成功结果带 `report`，schemaVersion 1；完整示例随真实任务落盘到 `job_result.json`）：

```json
"report": {
  "schemaVersion": 1, "mode": "guitar", "modeLabel": "吉他六线谱",
  "engine": "HDEMUCS other-stem + Guitar-tuned Basic Pitch + TabSampler", "engineDetail": "Guitar-tuned Basic Pitch ONNX + TabSampler string/fret decoder",
  "experimental": false, "sourceFilename": "GuitarSet_05_Jazz1_solo_probe.wav", "sourceFormat": "WAV",
  "inputAudio": {
    "selected": "00_audio.wav", "label": "原始预处理音频（00_audio.wav；检测为以吉他为主，未替换声部）",
    "drumSeparationUsed": false, "guitarFocusUsed": false, "guitarFocus": "30_guitar_focus.wav",
    "drumEnergyShare": 0.000004, "otherEnergyShare": 0.999652,
    "drumSeparationThreshold": 0.005, "sourceEnergyShare": {"drums": 0.000004, "other": 0.999652}
  },
  "audioDurationSec": 22.147, "runtimeSeconds": 20.14,
  "stageSeconds": {"preprocess": 0.52, "separate": 8.33, "guitar": 3.8, "notes": 0.0, "beat": 4.52, "staff": 1.02, "page": 0.27},
  "noteCount": 60, "measureCount": 9, "bpm": 103.45, "key": "D minor", "keySig": "1=D (minor)",
  "rhythm": {
    "status": "regular", "isRegular": true, "usedFallback4": false,
    "timeSignature": "2/4", "timeSignatureSource": "Beat This! beat positions 1..N repeating (N observed = 2)",
    "sourceModel": "Beat This! final0 (CPU, installed beat-this 1.1.0)",
    "observedBeatCount": 20, "inferredBeatCount": 3, "pickupBeats": 1,
    "extendedBeyondAudio": 1.62, "warnings": []
  },
  "limitations": ["吉他模式采用高精度阈值 … 很轻或很短的音可能漏检 …", "弦/品为推荐按法，不保证原演奏者按法 …", "仅支持标准调弦、无变调夹、≤22品 …", "混合录音用 HDEMUCS other 声部，仍可能含其它伴奏 …"]
}
```

- `report.rhythm.status` ∈ `regular` | `irregular_fallback_4_4` | `approximate_meter`。后两者 `isRegular:false`、`usedFallback4:true`，`warnings[]` 里带 `code/title/detail`（友好说明）；原始 `timeSignatureSource` 和 `sourceModel` 仍保留。`observedBeatCount`、`inferredBeatCount`（系统补的拍）与 `pickupBeats` 来自 `41_structure.json`。
- `report.inputAudio.guitarFocusUsed` 只在吉他模式给出；false 时 `selected` 为原始 `00_audio.wav`（以吉他为主），true 时为 HDEMUCS `other` 声部 `30_guitar_focus.wav`。`drumEnergyShare` / `otherEnergyShare` 是源能量占比（0..1），`drumSeparationThreshold` 为 0.005；`sourceEnergyShare` 是 HDEMUCS 源分离估计，不是准确率。`drumSeparationUsed` 是兼容别名，与 `guitarFocusUsed` 相同。
- `report` 会随成功谱项目保存到 `/api/scores` 的 payload（额外字段原样保存），另外项目顶层写入 `sourceJobId`；旧任务/旧谱可能没有 report，界面不伪造。
- `report.stageSeconds` 是本次实际子进程耗时（秒，可能随环境变化）；`runtimeSeconds` 是从保存输入到成谱的总墙钟。`noteCount/measureCount` 来自量化谱。

**失败 `status:"error"`**：

```json
{ "status": "error", "progress": 62, "stage": "error", "stageLabel": "转谱失败",
  "error": "…中文原因…", "result": null, "finishedAt": "…",
  "failure": { "code": "no_pitched_notes", "title": "没有识别到有音高的声部",
               "hint": "吉他模式会按高置信度阈值过滤泛音…换一段以吉他为主的 15–60 秒片段…可改用钢琴模式。",
               "stage": "guitar", "suggestedMode": "piano" } }
```

- `error` 保留原始可读原因；`failure` 是额外结构化诊断（不替代 error），含稳定 `code`、`title`、可执行的 `hint`、失败前最后阶段 `stage` 和可选的 `suggestedMode`（非钢琴模式失败且建议回退时可为 `piano`，界面显示“改用钢琴模式再试”）。没有匹配规则时给 `transcription_failed` 通用标题/建议。常见 code：`no_pitched_notes`、`separation_failed`、`guitar_pitch_failed`（旧 `general_pitch_failed` 仅作 legacy 兼容）、`piano_pitch_failed`、`beat_failed`、`audio_too_short`、`audio_too_long`、`unreadable_audio`、`quantize_empty`、`midi_export_failed`、`score_build_failed`、`internal_error`。
- 前端失败态显示 `failure.title` + 原始 `error` + `failure.hint`，并提供“再试一次”“改用钢琴模式再试”（若有建议）、查看最近转谱日志（当前账号最新日志）与收起保留草稿。仅失败的草稿才可重试；成功结果走报告里的服务端原音频复跑。
- 服务端不因单任务失败退出。
- 前端轮询每 1.2 秒；转谱中刷新从 `localStorage.activeJob` 恢复同 `jobId`。
- `ready` 后前端把 `result` 写入归属账号谱库（`POST /api/scores`）并删草稿 Blob。
- 重启恢复：启动读 `logs/web/jobs/<jobId>.json`：
  - `queued` 且 `uploadPath` 文件存在 → 重新入队，`stageLabel:"服务重启后已重新排队"`, `resumedAfterRestart:true`；
  - `queued` 上传找不到 → `error`（“找不到待处理的上传文件…”）；
  - `processing` → `error`（“转谱服务在任务运行时重启，任务已中断…”），`interrupted:true`；
  - `ready/error/cancelled` 保留；重启后相关 worker 已清空。
- 正常 Ctrl+C：当前子进程中止，队列中作业保持 `queued` 留给下次启动；`JobManager.stop()` 会 join worker。

### 3.3 取消（v0.3 新增，需登录，本人）

```http
POST /api/v1/jobs/{jobId}/cancel
```

- queued：立即 `status:"cancelled"`, stageLabel `已取消`，返回 200 + 状态字段；从队列取出时跳过。
- processing：设 `cancelRequestedAt`, stageLabel `正在取消…`，向 worker 发取消 Event；
  实际当前 subprocess 会被终止（transcribe_job `JobCancelled`），随后状态变
  `cancelled`, stage `cancelled`, stageLabel `已取消`, `result:null`, `finishedAt`。
- 已经终态（ready/error/cancelled）再取消 → **409**；其他账号或不存在 → **404**。
- 取消后临时上传清理；不发布 `dist/jobs/<scoreId>.html/.mid`；草稿留在浏览器可再试。
- 取消响应：`{"ok":true,"status":"cancelled"|"processing", "progress":…, "stage":…, "stageLabel":…}`。
  运行中收到时 status 仍可能是 `processing`（仅带取消请求），请继续轮询直到 `cancelled`。

### 3.4 用原音频复跑（v0.5 新增，需登录，仅本人）

```http
POST /api/v1/jobs/{jobId}/rerun
Content-Type: application/json
Cookie: sonora_session=…

{ "transcriptionMode": "piano" }
```

- 用于成功页“转谱报告 → 用钢琴模式再转一次”：不要求浏览器再上传音频，服务端从已完成任务所属的 `曲目/<scoreId>/` 读取已规范化的 `00_audio.wav`（缺失时尝试 `00_source.*`），以内置新 `jobId`/`scoreId` 和指定模式调用 `JobManager.create()`。
- 只有该任务属于当前会话用户、`status:"ready"` 且有 `result` 才允许；不存在/他人 → **404**，非终态/未成功 → **409**，模式不是 `piano/guitar` → **400**，音频缺失 → **409**。需登录（无会话 401）。原任务、原谱和报告不会被修改。
- 成功 **202** 的响应与新建作业相近，并额外包含：`title`、`sourceFilename`（保留原文件名）、`reusedAudio:"00_audio.wav"`、`rerunOf:<原 jobId>`、`transcriptionMode:"piano"`、新 `jobId`/`scoreId`。新任务记录 `rerunOf`、`reusedAudio`，并用新目录写产物；`sourceFormat:"WAV"`（被复用的规范化音频）。
- 同类重跑仍受每账号 3 个、整机 12 个 active 作业限制；会按普通 job 在界面轮询、可取消。仅 Sonora 本地桥接支持，自定义兼容 API 不保证实现。

## 4. 生成的文件与安全边界

每次成功任务新建：

```
曲目/<scoreId>/
  00_source.*                  上传的原始文件（若前端转 WAV，则为 00_source.wav）
  00_audio.wav                 44.1 kHz 立体声 PCM16
  00_meta.json                 源信息、裁剪/时长、内容摘要
  20_perf_primary.mid/.json    钢琴：Transkun 演奏 MIDI 与音符/踏板；吉他：Basic Pitch 音符 + string/fret + confidence/alternatives
  41_beats.txt / 41_structure.json    Beat This! 拍与小节
  42/43 MIDI、43_score_hands.musicxml、60_score_code.json、60_quantize_map.json
  60_roll_quantized_A.json / 61_roll_raw.json / 61_roll_pedal.json / 60_roll.json(=C)
  60_staff_pages.json / 44_score_export.mid / 60_export_log.json / job_result.json

dist/jobs/<scoreId>.html        新单文件跟弹页
dist/jobs/<scoreId>.mid         新谱面 MIDI
```

- **不写** `dist/跟弹学习页_v2.html`、`dist/跟弹学习页_v2.mid`、`docs/index.html`、`docs/跟弹学习页_v2.mid`、`曲目/clean01/`。
- 下载建议名：`Sonora_<scoreId>_score.mid`（`build_page.py --midi-filename`）。
- 吉他模式额外写出 `30_guitar_separation.json`（HDEMUCS 声源能量 + guitarFocus 元数据）、`30_guitar_harmonic.wav`（兼容保留的和声混音）、`30_guitar_focus.wav`（HDEMUCS `other` 声部）和 `20_guitar_tab.json`（包含每个音的 pitch/confidence/string/fret/positionPosterior/alternatives 与阈值、丢音统计）。`20_perf_primary.json.guitar.parameters` 记录 onset/frame/minNoteMs/minimumConfidence；`tuning` 是 `[40,45,50,55,59,64]`，`maxFret` 22，`stringLabels` 从低E到高e。
- 吉他模式的 `60_roll.json`、`60_roll_quantized_A.json`、`61_roll_raw.json`、`61_roll_pedal.json` 中每个 note 都有 `string`/`fret`/`stringNumber`（与 `60_score_code.json.guitar.positions[eventId]` 对齐），顶层有 `transcriptionMode:"guitar"` 与 `guitar` 元数据。`60_staff_pages.json` 是 **单个 Treble8vb 吉他高音谱号**：`clef:"Treble8vb"`, `writtenPitchOffsetSemitones:12`, `notesOnBottom:0`, `staffKind:"guitar_octave_transposing_treble"`；实际谱面音高比发声音高高一个八度，每个音带 MusicXML technical string/fret 与 `G2` 形式（弦名+品）的歌词标注。
- 吉他跟弹模板的三个视图共用同一份 `score.guitar.positions`：卷帘 6 列（左→右低E、A、D、G、B、高e），音块内写品位，底部 `#keys` Canvas 改画 6 弦 × 0..22 品吉他指板并在发声音上画金色点；`五线谱` tab 实际显示吉他高音谱号8vb单谱表与弦品小字；`简谱` tab 保留数字音级/时值并加金色弦品标签。`viewtabs` 文案为六线谱 / 吉他五线谱 / 吉他简谱；吉他模式隐藏钢琴左右手控件，试听仍使用现有 Salamander 钢琴采样（音高正确，不是真实吉他音色，界面和报告已说明）。
- 吉他模式不支持变调夹、降弦/特殊定弦、超过 22 品；非标准录音不保证准确。弦/品为可演奏性推荐，不是原演奏者指法的金标。
- 上传文件名取 basename；静态服务只允许 `/web/`、`/dist/` 白名单且检查 realpath 在根内；URL 路径需 `unquote` 后再判。
- 钢琴新歌卷帘使用 **C（raw Transkun 时长 + CC64 踏板）**；吉他模式卷帘用原始吉他音符时长（`guitar-raw`，无踏板）。五线谱/简谱/吉他弦品均来自 PPQ 480 量化谱。无人工校对，质量取决于模型与音频。
- 取消/失败的 `曲目/<scoreId>/` 可能留有部分临时文件（不生成正式 player 页面）；这是本地诊断产物。

## 5. 复用的现有工具流程

`web/transcribe_job.py` 按顺序 subprocess（工作目录=项目根目录，`.venv` Python）：

1. `tools/preprocess.py --id <id> --start 0 --end <duration> --fade-ms 10 --title … --artist … --why …`；
2. `.venv/Scripts/transkun.exe 00_audio.wav 20_perf_primary.mid --device cpu`；
3. `tools/midi_to_notes.py --id <id> --runtime-seconds … --device cpu`；
4. `.venv/Scripts/beat_this.exe 00_audio.wav --output 41_beats.txt --gpu -1`；
5. `tools/build_structure.py --id <id>`；
6. `tools/build_score.py --id <id>`；
7. `build_duration_variants.build_raw_roll/build_pedal_roll` → A/raw/C；正式 `60_roll.json`=C；
8. `tools/build_staff.py --id <id>`；9. `tools/export_midi.py --id <id>`；
10. `tools/build_page.py --id <id> --out dist/jobs/<id>.html --midi-filename Sonora_<id>_score.mid`。

- 每个 subprocess 有 1800s 上限和 0.25s poll；`cancel_event` 置位时 `terminate()`，3s 后 `kill()` → `JobCancelled`。
- 吉他模式顺序：`separate_stems.py --out 30_guitar_harmonic.wav --stats 30_guitar_separation.json --guitar-out 30_guitar_focus.wav`（HDEMUCS）→ `guitar_transcribe.py --audio <00_audio.wav 或 30_guitar_focus.wav>`（Basic Pitch + 置信度过滤 + TabSampler，写20_perf_primary.json/.mid）→ Beat This!/build_structure/build_score/build_staff/export_midi/build_page 同 piano。选音频规则：源能量中 drums<0.005 且 other≥0.98 时保留原音频；否则用 other 聚焦声部。吉他模式不运行 `midi_to_notes.py`（`guitar_transcribe.py` 已写带弦品的演奏 JSON），无钢琴踏板，`durationMode:"guitar-raw"`。
- `build_page.py --midi-filename` 与 `preprocess.py --why` 是可选参数，默认行为未变；官方 clean01 构建不变。
- 现有工具可能因平台/模型状态产生不同音数/耗时；不改写官方产物是硬约束。

## 6. 静态与运行约定

- `GET /` 或 `/web` → 302 `Location: /web/`；`GET /web/` → `index.html`；`/web/*`、`/dist/*` 从项目根读取。
- MIME：html/css/js/json/svg/png/jpg/wav/mp3/midi；Cache-Control: no-cache；安全响应头见 §0。
- 静态缺失 → 404（无 SPA fallback；hash 路由的页面访问只走 `/web/`）。
- `--host` 默认 `127.0.0.1`、`--port` 默认 8765、`--db` 默认 `logs/web/sonora.sqlite3`、`--no-static` 仅 API、
  `--token`/`SONORA_BRIDGE_TOKEN`、`--open` 自动开浏览器、`SONORA_ALLOWED_ORIGINS` 额外 CORS 来源。
- `threading` + `ThreadingHTTPServer` daemon 请求线程；worker 守护线程；单实例，无文件跨进程锁。

## 7. 已知未做 / 生产前必须补

- 没有公网部署/HTTPS 终止/正式域名 Cookie Secure；`Secure` 只在反代传 `X-Forwarded-Proto: https` 时加。
- 没有邮箱验证、找回密码、OAuth、二次验证、管理员、导出/注销账户、多设备会话管理 UI。
- 限流在内存（重启重置）；SQLite 与日志未加密，位于本地受信目录；本地用户应自己保护磁盘。
- 没有生产压力/长音频 soak、备份运维、审计、跨实例队列文件锁；不要直接暴露公网。
- `--token` 可选但默认未开；会话与原 4321 来源的 CORS 是本机边界，不是公网认证方案。

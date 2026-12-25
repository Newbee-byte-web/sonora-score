# Sonora 本机服务 API 约定 v0.12.4（已实现本地版）

> 实现：`web/bridge_server.py` + `web/auth_service.py` + `web/transcribe_job.py`。
> 默认 `http://127.0.0.1:8765`，只监听回环地址；**本机个人版，不是公网生产 API**。
> 同一个源同时提供 `/web/`、`/dist/` 静态文件、账号/谱库和转谱作业。
> 前端默认服务 ID：`transkun-2+beat-this`（标识整个本地桥接服务，不是界面上的类型选择；前端从 `/app/piano`、`/app/guitar` 两个固定工作区进入，作业提交仍带明确的 `transcriptionMode`）。
> 2026-12-25 v1.9.4 / API **0.12.4**（默认小更新）：health `version:"0.12.4"`/`SonoraApp/0.12.4`，features新增`piano_triplet_grace_quantization`。新转谱`score_code.quantization`为`piano-adaptive-triplet-grace-v194`（60/80tick自适应，tripletDetection/tripletBeatCount/tripletOnsetCount/tripletGridNoteCount/omitted...）；`ornaments`含eventId→grace/principalEventId/playbackSlotTicks，qmap每行gridKind/gridStepTicks/ornament；roll/pedal沿eventId保留。result与report新增`quantization{version,tripletBeatCount,tripletOnsetCount,graceCount,note}`。旧谱不受影响。
> 2026-12-25 v1.9.3 / API **0.12.3**（默认小更新）：health `version:"0.12.3"`/`SonoraApp/0.12.3`，features新增`piano_benchmark_suite`。仅评测/基准资产与追踪小更新，无模型/权重/API表单变动；基准不是运行时转谱功能。
> 2026-12-24 晚 v1.9.2 / API **0.12.2**（默认小更新）：health `version:"0.12.2"`/`SonoraApp/0.12.2`，features增`piano_hand_assignment`。钢琴量化后规则DP估计左右手（`handAssignment:{method:"rule-dp-v192",noteCount,leftCount,rightCount,leftPitchRange,rightPitchRange,...}`），每个code row hand∈{L,R}；guitar仍空。quantize/map/roll/pedal-roll/result/report沿eventId保留hand。MIDI `44_score_export.mid`/`43_score_hands.mid`右声道=通道1（0基0）、左=通道2（0基1），旧无手别MIDI字节不变。页面卷帘左手青绿/右手粉红并解锁单手过滤。仅建议手别，不是原演奏者真值，无新模型/权重。
> 2026-12-24 v1.9.1 / API **0.12.1**（默认小更新）：health `version:"0.12.1"` / `SonoraApp/0.12.1`，features增`piano_transcription_interval`,`public_domain_score_library`。`POST /api/v1/jobs`新增可选multipart秒数字段`startSeconds`,`endSeconds`（省略=整段；有限非负且end>start）；仅所选区间经`preprocess.py --start/--end`进入Transkun/BeatThis/五线谱等管线，区间须≥1s且≤600s（原音频可更长）。job及result `clip:{startSec,endSec,durationSec,sourceDurationSec}`，`result.durationSec`/`report.audioDurationSec`是选中总时长；谱库项目可带`clip`用于显示片段。内置`web/assets/public-scores`三首Mutopia公版MIDI/PDF/LilyPond（见SOURCES.json），只读内置卡不写DB。无新模型/权重；便携profile兼容以上端点。
> 2026-12-23 v1.9.0 / API **0.12.0**（交付大升级）：health `version:"0.12.0"` / `SonoraApp/0.12.0`。新增离线钢琴便携版 `Sonora-Piano-v1.9.0.zip`，并非新的转谱模型：自带Python312/依赖/Transkun/Beat This!权重，`Sonora.exe`双击启动即打开`#/app/piano`，不安装不补下载。便携进程环境`SONORA_PORTABLE_PROFILE=piano`时，`/api/v1/health`只暴露ready的`piano`模式与`transkun_weights`,`beat_this_weights`，features增`offline_piano_portable`,`no_setup_or_weight_download`；吉他任务被明确拒绝。源码完整版默认无该环境变量，仍暴露钢琴+吉他全部能力。模型/limit/数据格式未变。
> 2026-12-22 晚 v1.8.1 / API **0.11.1**（小更新）：`health.version="0.11.1"` / `SonoraApp/0.11.1`，features 增 `piano_long_audio_10min`、`piano_duration_refinement`、`piano_roll_rounded_visuals`；`limits.maxAudioSeconds=600.0`（10分钟）。修复长钢琴音频在五线谱构建阶段的 Verovio ASCII 字体缓存选择；导出的MIDI备注音时长改取实际/踏板卷帘并按MIDI tick取整（同音高再次起奏前截断），钢琴试听包络不再提前60ms淡出；钢琴卷帘用真圆弧圆角/描边/柔光。不改工作台模式结构、不改吉他转谱行为、无新权重。
> 2026-12-22 v1.8.0 / API **0.11.0**：`health.version="0.11.0"` / `SonoraApp/0.11`；features 增 `split_workbench`、`separate_piano_guitar_workspaces`、`guitar_demo_audio`。工作台 `/app` 改为三板块入口（钢琴转谱 `/app/piano`、吉他转谱 `/app/guitar`、敬请期待 `/app/upcoming`）；前端移除全局模式单选与 `state.transcriptionMode`，用 `state.activeJobs.{piano,guitar}` 分离两套任务轮询，草稿带 `mode`。转谱报告前端移除跨模式 `rerun-with-piano`；后台旧 `POST /api/v1/jobs/{id}/rerun` 保留向后兼容但不在界面暴露。公开示例新增 `assets/sonora-guitar-demo.wav`、`sample-sonora-guitar.html/.mid`。模式/权重/准确率说明同 v1.7：**请尽量找较纯净的钢琴或吉他曲目**，混合吉他仍是保守回退。版本规则：以后普通升级仅 `+0.0.1`；只有用户描述的大升级才 `+0.1.0`。
> 2026-12-22 晚 v1.7.0 / API **0.10.0**：health `version:"0.10.0"` / `SonoraApp/0.10`，features 增 `clean_guitar_synthtab`、`guitar_playback_samples`。guitar requirements 增 `synthtab_weights`（FP32 ONNX 52,567,478 B，SHA256 `52a81db…b308ae`，Torch Hub/guitar_models 缓存，一键补全）；guitar 检查项15，缓存5项245,150,785 B。六轨能量 guitar≥0.97（或非auto的纯吉他）→ SynthTab TabCNNx4 直接弦品，`guitar.transcriptionEngine="synthtab_clean_guitar"`，`guitar.synthtab` 带上游/权重哈希/解码/起音helper统计；出音用 Basic Pitch 仅切分同弦品重复拨弦。混音门槛仍 v1.6 回退，`transcriptionEngine="basic_pitch_tabsampler_mixed"`。吉他页试听嵌入26个 CC-BY3.0 原声吉他采样（不是钢琴），`data-audio-source="acoustic-guitar-samples"`；钢琴页仍 `grand-piano`。**请尽量用较纯净的钢琴/吉他曲目**；任意混音准确率仍有限。
> 2026-12-22 上午 v1.6.0 / API **0.9.0**：吉他模式改为 **Demucs HTDemucs_6s 六轨分离独立 guitar轨 + 其它五轨串音剔除**；六轨能量 guitar≥0.97 保留原音频，否则用 `30_guitar_isolated.wav` 与混音阈值。features 增 `guitar_mix_isolation`、`guitar_play_hints`；新增 `demucs6s_weights`（54,885,744 B，不再要求 HDEMUCS guitar权重），health version **0.9.0** / `SonoraApp/0.9`。吉他卷帘上方新增“现在怎么弹”cue（由同一 `score.guitar.positions` 派生）。
> 2026-12-22 凌晨 v1.5.0 / API **0.8.0**：多乐器 `general` 模式替换为 `guitar` 六线谱模式；health `transcriptionModes` 为 `piano` → `guitar`，features 增加 `guitar_transcription`、`guitar_string_fret`、`guitar_views`。`general` 不再是可提交的 `transcriptionMode`（旧的 `general` 报告仍可只读查看，旧通用谱页按原样保留）。钢琴模式与 Transkun 不变。下方 HDEMUCS-other 细节是 v0.8 历史样例；v0.9 的最新字段见 v1.6 注释、`job_result.json` 与 `GUITAR_MIXED_VALIDATION.md`。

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
- **上传/容量**：HTTP 请求体上限 320 MiB（`335,544,320 B`）；音频时长 ≤ 600 秒（10分钟）；一个 CPU worker 顺序执行；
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
        "version": "0.12.1",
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
    { "id": "guitar", "name": "吉他六线谱", "badge": "吉他 · 六线谱",
      "engine": "Demucs HTDemucs_6s 独立吉他轨 + Guitar-tuned Basic Pitch ONNX + TabSampler 指法解码", "bestFor": "清晰的原声/电吉他独奏，或以吉他为主/吉他可闻的混音",
      "description": "HTDemucs_6s 六轨分出 guitar 轨，混音以其它五轨同音高/起音证据剔除串音，≥97%纯独奏保留原音频；Basic Pitch 用吉他阈值，TabSampler 推断六弦品位；页面有“现在怎么弹”弦品/双手提示与吉他三视图。",
      "ready": true, "missing": [],
      "requirements": [
        { "kind": "package", "id": "demucs", "label": "Demucs HTDemucs_6s", "ready": true },
        { "kind": "weight", "id": "demucs6s_weights", "label": "HTDemucs_6s 吉他六轨分离权重", "ready": true, "bytes": 54885744 }
      ] }
  ],
  "engineCache": {
    "label": "本地模型权重缓存", "totalBytes": 192583307,
    "items": [
      { "id": "transkun_weights", "label": "Transkun 2 权重", "location": "Transkun 包内默认权重",
        "present": true, "bytes": 56408978 }
    ]
  },
  "engineProbe": { "checkedAt": "2026-12-21T15:42:04",
                   "method": "local package + weight-file check (no inference started)" },
  "limits": { "maxUploadBytes": 335544320, "maxAudioSeconds": 600.0, "concurrency": 1,
              "maxActiveJobsPerUser": 3, "maxActiveJobsTotal": 12 },
  "features": ["accounts", "scores_sync", "audio_upload", "background_jobs",
               "job_cancel", "job_resume", "player_page", "midi_export",
               "guitar_transcription", "guitar_string_fret", "guitar_views",
               "guitar_mix_isolation", "guitar_play_hints",
               "environment_checkup", "engine_repair",
               "split_workbench", "separate_piano_guitar_workspaces", "guitar_demo_audio",
               "piano_long_audio_10min", "piano_duration_refinement", "piano_roll_rounded_visuals"],
  "activeJobs": 0,
  "authRequiredForJobs": true
}
```

- 前端要求 `ok:true`、HTTP 200，并在 `models` 非空时要求填写的模型 ID 在列表中；超时 6.5s。
- 另有 `GET /api/v1/models` → `{ok:true, models:[…]}`。
- `activeJobs` = 当前内存中 `queued` + `processing` 数量。
- `models` 仍只有服务连接 ID `transkun-2+beat-this`，它**不代表只能做钢琴**；真正的模式是 `transcriptionMode`（缺省 `piano`，兼容旧客户端）。两个模式共用同一个连接 ID、同一个 `/api/v1/jobs` 与 `model` 字段。
- `transcriptionModes` 稳定顺序为 `piano` → `guitar`，每项有 `ready`（布尔，非字符串）、`missing`（用户可读的缺项名数组）、`requirements`（`kind: package|weight`，`ready`，权重还带 `bytes`）、`engine/badge/bestFor/description`。实测完整环境：piano 7 个检查项、guitar 14 个（示例 JSON 为省略版；新增 demucs/huggingface_hub/safetensors 与 demucs6s_weights，移除 hdemucs_weights）。
- 就绪检查由 `web/engine_status.py` 完成：只查已安装包与已知权重文件（Transkun 包内 `2.0.pt`、Beat This! Torch Hub 权重、HTDemucs_6s 的 `torch hub/demucs_hf/.../5c90dfd2.safetensors`、Basic Pitch 包内 ONNX），**不导入模型、不运行推理**。空 Torch Hub 或缺少权重时，`ready:false` 并把缺项写进 `missing`。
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

- 与 health 一样免登录（若服务设了 `--token` 仍受 Bearer/Cookie 校验）；不写入、不启动推理、不下载权重。成功 HTTP 200，`version:"0.12.1"`，`ok:true`，`schemaVersion:1`，`generatedAt` 为服务端本地时间。
- 核心字段：

```json
{
"ok": true, "schemaVersion": 1, "version": "0.12.1", "serviceName": "sonora-local-bridge",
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
  "cache": { "label": "本地模型权重缓存", "totalBytes": 192583307, "cachedCount": 4, "totalCount": 4,
             "items": [{ "id": "demucs6s_weights", "label": "HTDemucs_6s 吉他六轨分离权重", "present": true, "bytes": 54885744 }] },
  "recommendations": ["直接回到工作台开始转谱；…"],
  "note": "只读检查：不会启动推理、下载模型权重或修改文件。"
}
```

- `summary.status`：`ready`（环境就绪）｜`attention`（可以继续，但有提醒；如仅缺首次自动下载的权重）｜`blocked`（缺依赖/不兼容，需要修复）。`blocking/warnings` 分别给出阻断项/提醒数，`readyModes/totalModes` 是两模式就绪统计。
- `environment` 不含绝对路径、用户名、邮箱或 token；`checks[].status` 为 `ok|warn|error`，非 ok 项和缺失的 `modes[].requirements[]` 都带中文 `fix`。缺失 weights 时按 id 区分：`beat_this_weights`/`demucs6s_weights` 可由引擎页一键补全（提醒），`transkun_weights`/`basic_pitch_weights` 属于需修复安装（阻断）。`cache.cachedCount/totalCount` 只清点4类权重。
- 前端路由 `#/checkup`（导航“环境体检”，访客可看）自动/手动调用同源此接口；“重新体检”重新 GET。接口错误/旧版本返回非 JSON/404 时页面显示可读错误和重试入口。公开服务 `version:0.12.1`；此前0.5客户端可不识别 `environment_checkup` feature 而忽略。

### 1.3 模型权重补全（v0.8 新增，需登录）

自动补全的只有缓存的两个权重：Beat This! 节拍权重（81,058,141 B）与 HTDemucs_6s 吉他六轨分离权重（54,885,744 B；相对路径 `demucs_hf/models--adefossez--HTDemucs-6s/snapshots/3c5ee475be622df764938de97e4281a7b07ffa58/5c90dfd2.safetensors`）。不执行 pip、不改 `.venv`，不处理缺失的 Python 包或包内权重（这些仍请关闭服务后运行 `安装Sonora.cmd`）。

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
              { "id": "demucs6s_weights", "label": "HTDemucs_6s 吉他六轨分离权重", "bytes": 54885744 }],
  "completedBytes": 0, "totalBytes": 135943885,
  "startedAt": "2026-12-21T20:43:14", "finishedAt": null,
  "missingWeightIds": ["beat_this_weights", "demucs6s_weights"], "manualRequired": [] }
```

- `GET` 需要登录（未登录 401）；返回最近任务与 `missingWeightIds/manualRequired` 轻量提示，不触发下载。`status`: `idle|running|completed|failed|needs_installer|ready`。
- `POST` 也需登录和同源 Origin。如果只缺这两个自动权重：成功启动/已在运行 → 202，`repair.status="running"`，后台下载并在 `completedBytes/totalBytes` 上报进度；重复 POST 幂等。无缺失 → 200 `status="ready"`。缺包/包内权重/Transkun 包内权重 → 409 `{"ok":false,"error":"还缺少需要安装器处理的组件：… 请关闭 Sonora 服务窗口，再双击安装Sonora.cmd。","repair":{…status:"needs_installer"…}}`，**不会假装已修复**。
- 下载按固定 URL 列表（HTDemucs_6s 为 Hugging Face mirror + canonical host）并在连接/无进展时轮换；临时写 `.part`，支持 HTTP Range 续传，字节数必须等于预期、SHA-256（HTDemucs_6s 为 `d2a1745f0744721f6b8ca5bf469b67c651ea5ed1b52998cab033b2158609d411`）必须匹配才原子改名为缓存文件。已通过校验后 `_missing` 复查，两个模式都 ready 才置 `completed`；失败置 `failed`，保留可读 `error` 供重试。下一次吉他任务在本地 cache 写 `htdemucs_6s.yaml` 与 `refs/main`（pin revision）元数据，并用离线 HF 查找避免联网等待。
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
| `guitar` | 28 | 仅吉他模式的一整个子进程：HTDemucs_6s 六轨（3 shifts, seed0）→ guitar 能量≥.97 保留 `00_audio.wav` 用独奏阈值 onset .70/frame .40，否则 `30_guitar_isolated.wav` 用混音阈值 onset .60/frame .50；最短58ms/置信度≥.55；混音再用其它五轨同音高/同起音±.05s证据剔除（≥80% amplitude）→ TabSampler。旧的 `separate` stage 在 v0.9 不再发出；旧报告可能仍含它 |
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

吉他模式成功结果的 `transcriptionMode` 为 `"guitar"`，`durationMode` 为 `"guitar-raw"`。纯独奏自动分支的 `transcriptionEngine` 可为 `"Guitar-tuned Basic Pitch ONNX + TabSampler fingering decoder"`；混音分支为 `"HTDemucs_6s + guitar-tuned Basic Pitch ONNX + TabSampler fingering decoder"`，以实际 `result.transcriptionEngine` 为准。`result.guitar` 主要字段：

- `isolationUsed`（bool）、`guitarEnergyShare`（六轨 guitar 能量占比）、`selectedAudio`（`00_audio.wav` 或 `30_guitar_isolated.wav`）、`guitarFocus`（混音时 `30_guitar_isolated.wav`，独奏为 null）、`sourceEnergyShare`（`drums,bass,other,vocals,guitar,piano` 归一化能量）、`parameters`（实际 onsetThreshold/frameThreshold/minimumNoteMs/minimumConfidence）、`crossStemFilter`（enabled/ratio/onsetToleranceSec/guitarBefore/rejected/retained/safeguardFallback/rejectedNotes）。
- `isolation` 是完整模型/哈希/revision、shifts=3、randomSeed=0、separationSeconds、detectedGuitarStemNotes、confidenceKeptCount/placedNoteCount 和 purityThreshold .97 的诊断对象；也原样写入 `20_perf_primary.json.guitar.isolation` 与 `30_guitar_isolation.json`。
- `guitarFocusUsed`/`drumSeparationUsed` 仍给出且等于 `isolationUsed`（兼容旧读者）；`drumEnergyShare` 是六轨 drums 占比，`otherEnergyShare` 是除 guitar 外五轨合计（兼容名，不代表 HDEMUCS other）。v1.5 旧报告字段仍 readable：`selected`可能为 `30_guitar_focus.wav`，`drumSeparationThreshold` .005 等旧值只出现在旧报告，v0.9 新报告不再写该旧阈值。

`20_perf_primary.json` 的每个 note 多出 `string`（0=低E…5=高e）、`fret`（0..22）、`stringNumber`（1=高e…6=低E）、`confidence`、`positionPosterior`、`alternatives`；它是标准调弦吉他谱，不输出钢琴踏板（`pedal: []`）。`score.guitar.positions` 与 `score.code` 等长，按 `eventId` 对齐，含 `eventId,string,fret,stringNumber,positionPosterior,confidence,alternatives`。`positionPosterior` 是 Sonora 吉他预设下的未校准排序分数，不是概率置信度；同一音高的其它按法在 `alternatives`。吉他模式也兼容含 repeat 的同音高快速音：量化后若同音高重叠，会先裁短前音或保留置信度较高者，并记录 `score.guitar.overlapTrimmed` / `overlapDropped`，不再让整任务失败。中文/非 Latin-1 曲名在导出 `44_score_export.mid` 时改用 UTF-8 元数据；ASCII 曲名的文件保持原字节。

**结构化转谱报告**（成功结果带 `report`，schemaVersion 1；完整示例随真实任务落盘到 `job_result.json`）：

```json
"report": {
  "schemaVersion": 1, "mode": "guitar", "modeLabel": "吉他六线谱",
  "engine": "Demucs HTDemucs_6s guitar-stem + cross-stem bleed filter + Guitar-tuned Basic Pitch + TabSampler",
  "engineDetail": "HTDemucs_6s + guitar-tuned Basic Pitch ONNX + TabSampler fingering decoder",
  "experimental": false, "sourceFilename": "mixed_vocal_piano_drums_bass_guitar.wav", "sourceFormat": "WAV",
  "inputAudio": {
    "selected": "30_guitar_isolated.wav",
    "label": "Demucs HTDemucs_6s 独立 guitar 轨（30_guitar_isolated.wav；其它五轨不入谱，同音高/同起音串音会剔除）",
    "isolationUsed": true, "isolationModel": "Demucs HTDemucs_6s", "isolationPurityThreshold": 0.97,
    "guitarEnergyShare": 0.618801, "guitarFocusUsed": true, "guitarFocus": "30_guitar_isolated.wav",
    "drumSeparationUsed": true, "drumEnergyShare": 0.152062, "otherEnergyShare": 0.381199,
    "sourceEnergyShare": {"drums": 0.152062, "bass": 0.022758, "other": 0.090431,
                          "vocals": 0.104889, "guitar": 0.618801, "piano": 0.011059},
    "crossStemFilter": {"enabled": true, "ratio": 0.8, "onsetToleranceSec": 0.05,
                        "guitarBefore": 76, "rejected": 18, "retained": 58,
                        "safeguardFallback": false, "rejectedNotes": ["…最多30条…"]}
  },
  "audioDurationSec": 22.147, "runtimeSeconds": 48.81,
  "stageSeconds": {"preprocess": 1.02, "guitar": 35.92, "notes": 0.0, "beat": 6.55, "staff": 1.27, "page": 1.27},
  "noteCount": 58, "measureCount": 19, "bpm": 150.0, "key": "C major", "keySig": "1=C",
  "rhythm": {"status": "approximate_meter", "isRegular": false, "usedFallback4": true,
             "timeSignature": "3/4", "warnings": ["…模型估计/回退警告…"]},
  "limitations": ["吉他是从混音中识别的一个声部…先由 Demucs HTDemucs_6s 分出独立吉他轨…本次移除 18 个疑似串音候选…",
                  "吉他音高阈值 onset 0.60 / frame 0.50 / 最短 58 ms / 置信度 ≥ 0.55…",
                  "弦/品由标准调弦与可演奏性打分解码推荐，不保证是原演奏者实际按法…",
                  "仅支持标准调弦、无变调夹、≤22品…", "混音分离与串音剔除仍是统计模型，不能保证零误音…"]
}
```

- `report.rhythm.status` ∈ `regular` | `irregular_fallback_4_4` | `approximate_meter`。后两者 `isRegular:false`、`usedFallback4:true`，`warnings[]` 里带 `code/title/detail`（友好说明）；原始 `timeSignatureSource` 和 `sourceModel` 仍保留。`observedBeatCount`、`inferredBeatCount`（系统补的拍）与 `pickupBeats` 来自 `41_structure.json`。
- v0.9 的 `report.inputAudio`：`selected:"00_audio.wav"` + `isolationUsed:false` 仅在六轨 guitar 能量≥.97 的纯独奏保护分支；`selected:"30_guitar_isolated.wav"` + `isolationUsed:true` 表示混音实际用了独立吉他轨。`sourceEnergyShare` 是六个 HTDemucs_6s 源归一化能量估计（0..1），不是音高准确率；`crossStemFilter` 记录串音剔除的阈值/数量/样本；`guitarFocusUsed` / `drumSeparationUsed` 只是兼容别名，`guitarFocus` 在独奏为 `null`。v1.5 旧报告仍可读：如果 `guitarEnergyShare` 不存在，前端按旧 HDEMUCS-other 字段解释（`selected:"30_guitar_focus.wav"` 等）。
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
  20_perf_primary.mid/.json    钢琴：Transkun 演奏 MIDI 与音符/踏板；吉他：Basic Pitch 音符 + string/fret + confidence/alternatives + isolation 诊断
  30_guitar_isolated.wav       仅混音分支：HTDemucs_6s guitar stem（纯独奏保留原音频，不写/guitarFocus=null）
  30_guitar_isolation.json     HTDemucs_6s 六轨能量/份额/模型/purity/阈值/候选/串音剔除明细
  41_beats.txt / 41_structure.json    Beat This! 拍与小节
  42/43 MIDI、43_score_hands.musicxml、60_score_code.json、60_quantize_map.json
  60_roll_quantized_A.json / 61_roll_raw.json / 61_roll_pedal.json / 60_roll.json(=C)
  60_staff_pages.json / 44_score_export.mid / 60_export_log.json / job_result.json

dist/jobs/<scoreId>.html        新单文件跟弹页
dist/jobs/<scoreId>.mid         新谱面 MIDI
```

- **不写** `dist/跟弹学习页_v2.html`、`dist/跟弹学习页_v2.mid`、`docs/index.html`、`docs/跟弹学习页_v2.mid`、`曲目/clean01/`。
- 下载建议名：`Sonora_<scoreId>_score.mid`（`build_page.py --midi-filename`）。
- 吉他模式 v0.9 写出 `30_guitar_isolation.json`（HTDemucs_6s 模型repo/revision/权重路径约定、shifts=3/randomSeed=0、六轨 energy/share、guitarEnergyShare、purityThreshold .97、isolationUsed、selectedAudio、实际阈值、guitarStemRawDetected、confidenceKeptCount/placedNoteCount、crossStemFilter）和（仅混音分支）`30_guitar_isolated.wav`（44.1k PCM16 guitar stem）；纯独奏不产生新声部文件，`20_perf_primary.json.guitar.isolation.isolationUsed=false`。`20_guitar_tab.json` 包含每个音的 pitch/confidence/string/fret/positionPosterior/alternatives 与阈值、丢音统计。`20_perf_primary.json.guitar.parameters` 记录实际 onset/frame/minNoteMs/minimumConfidence；`tuning` 是 `[40,45,50,55,59,64]`，`maxFret` 22，`stringLabels` 从低E到高e。`30_guitar_focus.wav`/`30_guitar_separation.json` 是 v1.5 历史产物；新任务不再写或选择它们。
- 吉他模式的 `60_roll.json`、`60_roll_quantized_A.json`、`61_roll_raw.json`、`61_roll_pedal.json` 中每个 note 都有 `string`/`fret`/`stringNumber`（与 `60_score_code.json.guitar.positions[eventId]` 对齐），顶层有 `transcriptionMode:"guitar"` 与 `guitar` 元数据。`60_staff_pages.json` 是 **单个 Treble8vb 吉他高音谱号**：`clef:"Treble8vb"`, `writtenPitchOffsetSemitones:12`, `notesOnBottom:0`, `staffKind:"guitar_octave_transposing_treble"`；实际谱面音高比发声音高高一个八度，每个音带 MusicXML technical string/fret 与 `G2` 形式（弦名+品）的歌词标注。
- 吉他跟弹模板的三个视图共用同一份 `score.guitar.positions`：卷帘 6 列（左→右低E、A、D、G、B、高e），音块内写品位（0=空弦），底部 `#keys` Canvas 改画 6 弦 × 0..22 品吉他指板并在发声音上画金色点；`#guitarCue` 在卷帘上方随播放/seek 显示 `data-mode=next|current`、`data-positions="1:8,..."` 和中文双手指引（左手按哪弦哪品/空弦不用按、右手拨哪根、然后下一音）；只是对同一位置的文字解释，不新增/猜测手别。`五线谱` tab 实际显示吉他高音谱号8vb单谱表与弦品小字；`简谱` tab 保留数字音级/时值并加金色弦品标签。`viewtabs` 文案为六线谱 / 吉他五线谱 / 吉他简谱；吉他模式隐藏钢琴左右手控件，试听仍使用现有 Salamander 钢琴采样（音高正确，不是真实吉他音色，界面和报告已说明）。钢琴页该 cue 元素 `hidden`。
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
- 吉他模式 v0.9 顺序：`guitar_transcribe.py --id <id> --audio 00_audio.wav --auto-isolate`（一个子进程内 HTDemucs_6s 六轨 + guitar能量门槛/原始或独立轨道选择 + 六轨 Basic Pitch 候选 + 其它五轨串音剔除 + TabSampler，写20_perf_primary.json/.mid、30_guitar_isolation.json、混音时30_guitar_isolated.wav）→ Beat This!/build_structure/build_score/build_staff/export_midi/build_page 同 piano。`transcribe_job` 不再调用 `separate_stems.py`；它是旧普通/吉他 HDEMUCS 研究 helper，不能用于 v1.6 吉他任务。吉他模式不运行 `midi_to_notes.py`，无钢琴踏板，`durationMode:"guitar-raw"`。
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

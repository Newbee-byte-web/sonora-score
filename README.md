# Sonora 声谱

**把一段音乐，变成一张能听、能看、能跟弹、能下载 MIDI 的谱。**

Sonora 是一个在本机运行的深色音乐转谱工作台：注册账号、导入音频、实时查看转谱进度、把乐谱保存进个人谱库，再打开单文件跟弹页练习。它更适合“想马上看到一段音乐的谱面初稿”的日常使用，而不是替代专业制谱软件。

> **在线入口：** <https://newbee-byte-web.github.io/sonora-score/>  
> **GitHub 仓库：** <https://github.com/Newbee-byte-web/sonora-score>  
> **发布包：** <https://github.com/Newbee-byte-web/sonora-score/releases>

> ⚠️ 在线地址是**项目介绍页**。真正的转谱、账号和谱库只在本机运行：浏览器 → `127.0.0.1` 上的 Python 服务，不会把音频上传到云端。

![Sonora 工作台](docs/screenshots/workbench.png)

## 能做什么

- **真实音频 → 谱面**：支持 MP3 / WAV / FLAC / M4A / AAC / OGG / Opus / WMA / AIFF / AMR / WebM / MP4（能否解码取决于浏览器与 `soundfile`）。
- **两种转谱模式**（在工作台选择）：
  - **钢琴独奏**：Transkun 2 + Beat This!，保留踏板延音和钢琴细节，默认模式。
  - **多乐器 / 混合音乐（实验）**：HDEMUCS 先去鼓，再用 Basic Pitch ONNX 做乐器无关的音高识别，最后走同一套节拍、量化、五线谱、MIDI 和跟弹页流程。
- **转谱引擎页**：两种引擎各自显示真实的依赖/权重就绪状态、缺什么组件；测试连接后还能看 450.5 MB 模型缓存、重新检测、查看最近一条本地转谱日志。连接 ID 与转谱模式分开说明。
- **一键安装 + 环境体检**：双击 **`安装Sonora.cmd`** 自动检查 Python 3.12、创建 `.venv`、安装 CPU 依赖、检测模型缓存和端口，然后启动并打开中文 **环境体检** 页面。缺哪个组件、为什么缺、怎么修（重跑安装器 / 首次自动下载权重）会逐项说明；桌面与手机都能看。之后每次双击 `StartSonora.cmd` 即可。
- **转谱报告**：通用任务完成后可在谱库卡/最新完成卡查看“转谱报告”：模式、实际引擎、所选音频、是否触发去鼓、鼓能量占比与 0.5% 阈值、总耗时/各阶段耗时、音符/小节/速度/调性；**拍号规律的会直接说明，拍位不规则/回退近似 4/4 会显示醒目 warning**。报告固定提醒“钢琴缩谱初稿、不含鼓谱、复杂编曲可能失真”，并带“用钢琴模式再转一次”。
- **更明确的失败提示**：失败卡显示具体标题、原始原因与“下一步”建议（例如没有有音高声部→缩小片段/换钢琴模式；HDEMUCS 缺权重→看引擎页/日志），并提供再试一次、可选改用钢琴模式再试、查看最近转谱日志、收起保留草稿。报告里的“用钢琴模式再转一次”复用服务器上已处理的 `00_audio.wav` 另开新钢琴任务，不改原谱/原报告。
- **结果三视图**：下落卷帘、五线谱、简谱；带当前小节/当前音提示、可播放、可下载谱面 MIDI。
- **真实账号与谱库**：本地 SQLite、PBKDF2 密码哈希、HttpOnly Cookie；每个账号只看自己的谱库。
- **音乐工作台**：波形预览、草稿断点保存、可改谱名、阶段进度、取消任务、失败重试、最近生成的谱面。
- **本地优先**：没有外链字体/图片/构建工具，没有云上传；数据只在本机 `logs/web/`。
- **漂亮一点的细节**：首页 3D 翻卡改为**鼠标停在卡片上滚动滚轮翻面**（悬停不翻；下→结果面、上→正面；同向继续滚正常滚页）、工作台试听播放器 + 彩色音符飞出、响应式手机布局、`prefers-reduced-motion`。

## 快速开始（Windows）

需要 **Windows 11** 和能联网的电脑（下载依赖/模型权重时需要网络）。安装器会找 **Python 3.12**：如果没装，它会给出下载地址并打开 python.org；安装时记得勾选 **Add python.exe to PATH**。本仓库不包含 `.venv`、模型权重和你的音频/账号数据。

1. 在 GitHub 仓库点 **Code → Download ZIP**，或从 [Releases](https://github.com/Newbee-byte-web/sonora-score/releases/latest) 下载 `sonora-score-v1.3.0.zip`，解压到例如 `D:\Sonora`。
2. 双击解压目录里的 **`安装Sonora.cmd`**。窗口会依次显示：检查 Python 与端口 → 创建 `.venv` → 安装 CPU 版 PyTorch/torchaudio + 固定依赖 → 检测模型缓存 → 启动并打开页面。**无需手动敲 pip 命令**。
   - 端口 8765 被其他程序占用时自动选邻近空闲端口；Sonora 已在运行时会直接打开。坏掉的 `.venv` 会改名备份后重建。
   - 只想体检不改环境：`powershell -ExecutionPolicy Bypass -File .\InstallSonora.ps1 -CheckOnly -NoOpen`。
3. 首次启动会创建本地数据库和演示账号：**`demo@sonora.app` / `demo1234`**（也可以点登录页的“一键填入”）。
4. 浏览器打开 **环境体检** 页面：绿色“环境就绪”即可回工作台；黄色/红色会逐项列出缺什么和怎么修。缺少的 Beat This!/HDEMUCS 权重是正常的，首次转谱时自动下载。随后在登录页登录 → 右上角 **转谱引擎** → **测试连接**，确认两模式就绪 → 回 **工作台**。
5. 选择转谱模式 → 导入你有权使用的音频 → 改谱名 → **开始转谱**。完成后在“谱库”里打开跟弹页、下载 MIDI，或点 **转谱报告** 看清模型估计与边界；通用报告可一键“用钢琴模式再转一次”。
6. 之后每次启动直接双击 **`StartSonora.cmd`** 即可（它只负责启动，不再安装）。保持终端窗口打开；Ctrl+C 或关闭窗口即可停止服务。

> 第一次安装 CPU 依赖可能下载数百 MB；首次转谱时 Beat This! / HDEMUCS 可能再下载模型权重（约 77 MB / 319 MB）。通用模式还要先做鼓点分离，CPU 上比钢琴模式慢。

### 关于仓库里的演示素材

公开仓库**不包含**原曲录音、已生成的 One night 谱面/跟弹页、用户上传音频、SQLite 数据库、日志和 `.venv`。因此下载后的示例入口可能显示“缺少示例音频/页面”，这是版权与隐私边界的正常结果，**不影响你上传自己的音频转谱**。

如果你合法持有 One night 的录音并想恢复本机工作台的试听：

```powershell
Copy-Item '你的\One night.mp3' 'web\assets\one-night-preview.mp3'
```

也可以直接忽略这个示例，使用工作台里你自己上传的音频即可。

## 转谱能力与边界

| 模式 | 做了什么 | 适合 |
|---|---|---|
| 钢琴独奏（默认） | Transkun 2 识别钢琴；Beat This! 估拍；量化到 PPQ480；卷帘采用原始时长 + CC64 踏板延音 | 清晰、偏独奏的钢琴录音 |
| 多乐器 / 混合音乐（实验） | HDEMUCS 分离鼓点 → 若鼓能量 ≥0.5% 用去鼓和声混音，否则用原音频 → Basic Pitch ONNX 识别 → 同一套量化/谱面/页面 | 人声、吉他、弦乐、小号、乐队等包含非钢琴音色的音频 |

这是自动初稿，不是录音棚级记谱：

- 通用模式输出的是**钢琴缩谱**：有音高的声部可以进谱，**不输出鼓谱**，复杂编曲的节奏、和声和声部准确性不能保证。
- Beat This! 的拍号/小节/调性是估计；非常短或非钢琴音频若拍位不规则，会回退到近似 4/4，并在报告与结构元数据里标注（不是人工定谱，也不代表准确率评分）。
- 支持自动取消、失败重试与草稿保留；单机单 worker 一次跑一任务。
- 目前没有人工逐音校对、MusicXML/PDF 导出、公网账号系统或云端转谱服务。

## 验证与开发

本机开发时已跑过的验收（日志与截图只留在作者本机）：

- `web/workbench_section_test.py` **82/82**（真实通用模式 UI 作业、报告、节拍告警、piano rerun、中文标题、音频播放、移动端）
- `web/engine_section_test.py` **49/49**（真实双模式就绪、缺组件、缓存、日志边界、重新检测和作业前置拦截）
- `web/transcription_report_test.py` **26/26**（失败分类/拍位分类、rerun API 校验、失败卡建议与真实结构回退报告 UI）
- `web/environment_check_test.py` **48/48**（环境体检 ready/blocked/attention/错误态、API/无路径/版本、PowerShell CheckOnly、中文 cmd wrapper、requirements BOM 回归）
- `web/smoke_test.py` **83/83**、`web/home_section_test.py` **50/50**（含滚轮翻转/悬停不翻/reduced-motion）
- `web/bridge_smoke_test.py` **26/26**（真实钢琴模式 15s 端到端）
- `tools/check_midi_export.py` **24/24**、`web/transcription_general_test.py` **6/6**
- `web/job_manager_test.py` **12/12**、`web/ui_cancel_test.py` **8/8**

更详细的接口、设计和本地验证记录见 [web/README.md](web/README.md)、[web/API_CONTRACT.md](web/API_CONTRACT.md)、[web/PLAN.md](web/PLAN.md)。

### 目录

```text
web/                 Sonora 前端 + 本地桥接服务 + 账号/谱库 API + 验收脚本
web/assets/          页面图片（示例音频因版权未包含）
tools/               预处理、量化、五线谱、MIDI、页面构建、转谱辅助工具
assets/piano/        Salamander Grand Piano 采样（CC-BY 3.0）
60_page/             单文件跟弹页的 HTML 模板
docs/                GitHub Pages 介绍页与截图
requirements*.txt    已锁定的依赖
安装Sonora.cmd/.ps1  首次一键安装：Python/.venv/CPU 依赖/缓存/端口 → 自动启动并打开环境体检
StartSonora.cmd/.ps1 一键启动本地服务
```

## 隐私、版权与第三方

- 你的音频与生成的谱只保存在本机；账号在本地 SQLite，口令只存加盐哈希。
- 仓库公开的是**源代码、模板和可再分发的 CC-BY 钢琴采样**；不包含任何原曲录音、用户上传、转谱成品、日志或账号数据。
- 使用别人享有著作权的音乐前，请先确认你有权处理/分享该录音；本仓库不对上传内容的版权作授权。
- 第三方依赖与钢琴采样署名见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。本仓库暂未声明统一的开源许可证，请勿默认任意再分发；如需指定许可证可提交 Issue。

---

**Sonora 声谱** · 让练习有迹可循。

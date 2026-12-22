# Sonora 声谱

**把一段音乐，变成一张能听、能看、能跟弹、能下载 MIDI 的谱。**

Sonora 是一个在本机运行的深色音乐转谱工作台：注册账号、导入音频、实时查看转谱进度、把乐谱保存进个人谱库，再打开单文件跟弹页练习。它更适合“想马上看到一段音乐的谱面初稿”的日常使用，而不是替代专业制谱软件。

> **在线入口：** <https://newbee-byte-web.github.io/sonora-score/>  
> **GitHub 仓库：** <https://github.com/Newbee-byte-web/sonora-score>  
> **发布包：** <https://github.com/Newbee-byte-web/sonora-score/releases>

> ⚠️ 在线地址是**项目介绍页**。真正的转谱、账号和谱库只在本机运行：浏览器 → `127.0.0.1` 上的 Python 服务，不会把音频上传到云端。
>
> **🎧 请尽量找较纯净的钢琴或吉他曲目进行转谱（v1.7.0 重要建议）**：优先纯钢琴独奏、吉他独奏或吉他为主的清唱伴奏。包含明显人声、钢琴、鼓或其它乐器的歌曲仍可能转得很差，不能保证可以直接跟弹；自动混音不是通用高准确率方案。

![Sonora 工作台](docs/screenshots/workbench.png)

## 能做什么

- **真实音频 → 谱面**：支持 MP3 / WAV / FLAC / M4A / AAC / OGG / Opus / WMA / AIFF / AMR / WebM / MP4（能否解码取决于浏览器与 `soundfile`）。
- **两种转谱模式**（在工作台选择）：
  - **钢琴独奏（优先较纯净的钢琴独奏）**：Transkun 2 + Beat This!，保留踏板延音和钢琴细节，默认模式。
  - **转吉他谱（v1.7.0，API 0.10.0）**：请优先用较纯净的吉他录音。六轨能量显示吉他≥97% 时，官方 **SynthTab TabCNNx4 GuitarSet 微调模型**逐帧直接预测每根弦每品（0–19品），Basic Pitch 只补同音高重复拨弦起音。含明显人声/钢琴/鼓等的混音改走保守回退：**Demucs HTDemucs_6s 六轨分离**独立吉他轨 → 其它五轨同音高/起音的**串音剔除** → Guitar-tuned Basic Pitch → TabSampler 推断标准调弦弦/品；实测仍有限，不能保证任意混音准确。
- **原声吉他试听 + “现在怎么弹” + 吉他三视图**：v1.7 吉他页嵌入26个 CC-BY 3.0 真实原声吉他根音（Tone.js guitar-acoustic + FluidR3_GM acoustic steel，E2–D6），按钮写 **“▶ 播放（原声吉他）”**，不再是 Salamander 大钢琴；钢琴页仍用大钢琴。卷帘上方逐个显示“3弦·2品 / 1弦·空弦（0）”，并解释左手按哪里、右手拨哪根、然后下一音；0=空弦不用按。卷帘为六条弦列 + 块内品数 + 底部指板高亮；五线谱是**单个吉他高音谱号 8vb**；简谱保留音级/时值并加弦品小签。试听是用识别出的音高重新合成的吉他伴奏，不是原曲录音；仅标准调弦、无变调夹，弦/品是模型推荐按法。
- **转谱引擎页**：两种引擎各自显示真实的依赖/权重就绪状态、缺什么组件；测试连接后还能看约 233.8 MB 模型缓存（5项，含 SynthTab）、重新检测、查看最近一条本地转谱日志。连接 ID 与转谱模式分开说明。
- **缺失权重一键补全**：连接后若缺 Beat This! / HTDemucs_6s / SynthTab 可自动下载的权重，引擎页会直接出现“一键补全 N 项权重”按钮、下载进度条和大小清单；完成后自动重新检测到 `2/2 个模式已就绪`。支持断点续传和 SHA-256 校验。缺 Python 包/包内权重时仍会引导关闭服务并运行安装器，不会假装已修复。
- **一键安装 + 环境体检**：双击 **`安装Sonora.cmd`** 自动检查 Python 3.12、创建 `.venv`、安装 CPU 依赖、检测模型缓存和端口，然后启动并打开中文 **环境体检** 页面。缺哪个组件、为什么缺、怎么修（重跑安装器 / 首次自动下载权重）会逐项说明；桌面与手机都能看。之后每次双击 `StartSonora.cmd` 即可。
- **转谱报告**：吉他任务完成后可在谱库卡/最新完成卡查看“转谱报告”：模式、实际引擎、所选音频、六轨能量占比、是否使用独立吉他轨、独奏保护阈值97%、SynthTab的上游/ONNX权重哈希/帧阈值/起音helper统计或混音回退的串音剔除数、总耗时/各阶段耗时；**拍号规律的会直接说明，拍位不规则/回退近似 4/4 会显示醒目 warning**。报告首条提醒**请尽量用较纯净的钢琴或吉他曲目**、混音仍可能不准；同时提醒弦/品是推荐按法、标准调弦无变调夹、SynthTab直出范围0–19品、试听是模型重新演奏；并带“用钢琴模式再转一次”。旧版报告仍可只读查看。
- **更明确的失败提示**：失败卡显示具体标题、原始原因与“下一步”建议（例如没有有音高声部→缩小片段/换钢琴模式；HTDemucs_6s 缺权重→看引擎页/日志/一键补全），并提供再试一次、可选改用钢琴模式再试、查看最近转谱日志、收起保留草稿。报告里的“用钢琴模式再转一次”复用服务器上已处理的 `00_audio.wav` 另开新钢琴任务，不改原谱/原报告。
- **结果三视图**：下落卷帘、五线谱、简谱；带当前小节/当前音提示、可播放、可下载谱面 MIDI。
- **练琴体验（新生成的跟弹页）**：30–100% 速度滑条（5% 步进，上方有 30/50/70/85/100% 五个可点速度点；减速不改音高）、开始/继续前 **3-2-1 倒计时**（可关、倒计时中可取消）、可选 **节拍器**（按本谱拍点，第一拍重音）、**A-B 循环**（按当前时刻设点/清除，循环次数可见），以及**暂停后从当前音附近继续**（就近选实际音符起音并提示）。播放中调速度或切换练习模式会从当前时间重排，不会回到开头。
- **左右手练习的准确度边界**：左手 / 右手 / 双手模式**只在谱面带有完整可信的 L/R 标注时启用**；单手模式会真正过滤卷帘、键盘、声音调度、活跃计数和续播定位。当前自动转谱不输出可信手别（演奏 MIDI 单轨单通道、谱面手别字段为空），所以新页面会明确说明“手别未知”并锁定左/右按钮，**不会按音高猜左右手**。旧谱页也不会被自动改写；新转谱/重跑的新页面才带这个练琴面板。
- **真实账号与谱库**：本地 SQLite、PBKDF2 密码哈希、HttpOnly Cookie；每个账号只看自己的谱库。
- **随包可用的原创示例**：公开包带一首由仓库 CC-BY 钢琴采样合成的原创短句 **Sonora 示例练习**（11.8 秒、24 音）；工作台可直接试听/暂停，示例卡可打开带练琴面板的跟弹页并下载 MIDI。不再引用未发布的 One night 音频或旧谱页，所以换一台电脑也不会再出现示例 404。
- **音乐工作台**：波形预览、草稿断点保存、可改谱名、阶段进度、取消任务、失败重试、最近生成的谱面。
- **本地优先**：没有外链字体/图片/构建工具，没有云上传；数据只在本机 `logs/web/`。
- **漂亮一点的细节**：首页 3D 翻卡改为**鼠标停在卡片上滚动滚轮翻面**（悬停不翻；下→结果面、上→正面；同向继续滚正常滚页）、工作台试听播放器 + 彩色音符飞出、响应式手机布局、`prefers-reduced-motion`。

## 快速开始（Windows）

需要 **Windows 11** 和能联网的电脑（下载依赖/模型权重时需要网络）。安装器会找 **Python 3.12**：如果没装，它会给出下载地址并打开 python.org；安装时记得勾选 **Add python.exe to PATH**。本仓库不包含 `.venv`、模型权重和你的音频/账号数据。

1. 在 GitHub 仓库点 **Code → Download ZIP**，或从 [Releases](https://github.com/Newbee-byte-web/sonora-score/releases/latest) 下载 `sonora-score-v1.7.0.zip`，解压到例如 `D:\Sonora`。
2. 双击解压目录里的 **`安装Sonora.cmd`**。窗口会依次显示：检查 Python 与端口 → 创建 `.venv` → 安装 CPU 版 PyTorch/torchaudio + 固定依赖 → 检测模型缓存 → 启动并打开页面。**无需手动敲 pip 命令**。
   - 端口 8765 被其他程序占用时自动选邻近空闲端口；Sonora 已在运行时会直接打开。坏掉的 `.venv` 会改名备份后重建。
   - 只想体检不改环境：`powershell -ExecutionPolicy Bypass -File .\InstallSonora.ps1 -CheckOnly -NoOpen`。
3. 首次启动会创建本地数据库和演示账号：**`demo@sonora.app` / `demo1234`**（也可以点登录页的“一键填入”）。
4. 浏览器打开 **环境体检** 页面：绿色“环境就绪”即可回工作台；黄色/红色会逐项列出缺什么和怎么修。缺少 Beat This!/HTDemucs_6s/SynthTab 权重时，登录后到 **转谱引擎** 点 **测试连接**，在“模型权重修复”面板点 **一键补全**。随后确认 piano 与 guitar 两模式就绪 → 回 **工作台**。v1.6 升级者需新增下载 SynthTab 权重（约52.6MB）；更早版本仍可能缺 HTDemucs_6s。
5. 工作台左侧的 **Sonora 示例练习** 可以先试听（这份原创示例随包附带，不是原曲）；在 **谱库** 点“打开跟弹页”会打开同一份带练琴面板的示例。选择转谱模式 → 导入你有权使用的音频 → 改谱名 → **开始转谱**。完成后在“谱库”里打开**新生成的**跟弹页：可把速度滑到 30–100%、开 3-2-1 倒计时/节拍器、设 A-B 循环；暂停后继续会从附近音符起音。也可下载 MIDI，或点 **转谱报告** 看清模型估计与边界；吉他报告可一键“用钢琴模式再转一次”。
6. 之后每次启动直接双击 **`StartSonora.cmd`** 即可（它只负责启动，不再安装）。保持终端窗口打开；Ctrl+C 或关闭窗口即可停止服务。

> 第一次安装 CPU 依赖可能下载数百 MB；模型权重不在公开包里：Beat This! 约77.3MB、HTDemucs_6s约52.3MB、SynthTab约52.6MB，缺时请在引擎页一键补全（不再为吉他模式下载/使用 HDEMUCS 权重）。吉他模式每条任务先做六轨能量检查（3次位移平均），CPU 上比钢琴模式慢；22秒干净吉他最终工作台任务本机全流程约63秒（分离约33秒），较长歌曲会更久。**再次提醒：优先较纯净的钢琴或吉他录音，混合歌曲准确率仍有限。**

### 关于仓库里的演示素材

公开仓库**不包含**商业原曲录音、已生成的 One night 谱面/跟弹页、用户上传音频、SQLite 数据库、日志和 `.venv`。**但内置的 `Sonora 示例练习` 完整随包发布**：`web/assets/sonora-demo.wav`、`sample-sonora.html`（最新练琴面板）、`sample-sonora.mid`；它由 `tools/build_public_demo_audio.py` 用 CC-BY Salamander 钢琴采样合成原创短句，再经真实 Transkun 流水线得到 24 音初稿，不含任何商业录音。旧版 localStorage 里的 One night 示例卡会自动替换为新示例。你仍然可以上传自己的音频，不依赖任何示例。

## 转谱能力与边界

| 模式 | 做了什么 | 适合 |
|---|---|---|
| 钢琴独奏（默认） | Transkun 2 识别钢琴；Beat This! 估拍；量化到 PPQ480；卷帘采用原始时长 + CC64 踏板延音；试听为 Salamander 大钢琴 | **优先较纯净的钢琴独奏**；没有鼓/人声/其它乐器 |
| 转吉他谱（`guitar`） | guitar≥97%（或手动纯吉他）→ SynthTab TabCNNx4 直接逐弦逐品，Basic Pitch仅切重复起音；否则 → Demucs HTDemucs_6s 独立吉他轨→串音剔除→Basic Pitch→TabSampler 回退；试听为真实原声吉他采样 | **优先较纯净的吉他独奏/吉他为主的清唱伴奏**；混音仍不保证，标准调弦无变调夹；SynthTab直出0–19品 |

这是自动初稿，不是录音棚级记谱：

- 吉他模式输出的是**吉他六线谱初稿**：音高/节奏/弦品都是模型估计，不是人工定谱；**不输出鼓谱**。**请尽量用较纯净的钢琴或吉他曲目**：混音仍有较高误差。v1.7 六首公开 GuitarSet 实录的本地非正式QA：旧 BasicPitch路线P/R/F1 .909/.756/.816、匹配弦品恰合56.5% → SynthTab干净路线 **.938/.935/.936**、弦品恰合**99.6%**；原05探针F1 .915→**.974**。这是按重建split的本地QA，**不是正式盲测/不是你的歌曲/不是泛化保证**。混音A/B仍用v1.6回退（F1 .828/.732）；直接把SynthTab用于分离后的混音更差，所以不声称任意混音已解决。弦/品是推荐按法，可能漏很轻/极短音，不支持特殊定弦/变调夹。详见 [`logs/web/GUITAR_V170_VALIDATION.md`](logs/web/GUITAR_V170_VALIDATION.md) 与旧版 [`GUITAR_MIXED_VALIDATION.md`](logs/web/GUITAR_MIXED_VALIDATION.md)。
- Beat This! 的拍号/小节/调性是估计；非常短或非钢琴音频若拍位不规则，会回退到近似 4/4，并在报告与结构元数据里标注（不是人工定谱，也不代表准确率评分）。
- 自动转谱**不提供可信左右手判定**：当前演奏 MIDI 单轨单通道，量化谱面手别为空，也没有手别金标；因此左/右练习按钮保持锁定，不会按音高猜。只有后续接入并验证了完整的 L/R 标注，单手练习才可解锁。其它练琴功能（速度、倒计时、节拍器、A-B、暂停续播）不受此限制。
- 支持自动取消、失败重试与草稿保留；单机单 worker 一次跑一任务。
- 目前没有人工逐音校对、MusicXML/PDF 导出、公网账号系统或云端转谱服务。

## 验证与开发

本机开发时已跑过的验收（日志与截图只留在作者本机）：

- `web/workbench_section_test.py` **83/83**（v1.7真实SynthTab纯吉他作业：UI全曲上传/报告/三视图/piano rerun/中文标题/移动端；最终隔离freshDB耗时约63秒）
- `tools/guitar_page_test.py` **35/35**（原声吉他按钮/credit/26采样解码/实际采样调度零振荡器/暂停 + now/next/空弦提示 + 三视图一致1440/390/320）
- 重建双模式模板后 `tools/browser_smoke.py` **105/105**、`tools/practice_page_test.py` **84/84**
- `web/engine_section_test.py` **50/50**（真实双模式就绪、SynthTab权重、5项缓存、缺组件、日志边界、重新检测和作业前置拦截）
- `web/transcription_report_test.py` **26/26**（失败分类/拍位分类、rerun API 校验、失败卡建议与真实结构回退报告 UI）
- `web/environment_check_test.py` **48/48**（环境体检 ready/blocked/attention/错误态、API/无路径/版本、PowerShell CheckOnly、中文 cmd wrapper、requirements BOM 回归）
- `web/smoke_test.py` **83/83**、`web/home_section_test.py` **50/50**（含滚轮翻转/悬停不翻/reduced-motion）
- `web/bridge_smoke_test.py` **26/26**（真实钢琴模式 15s 端到端）
- `tools/check_midi_export.py` **24/24**、`web/transcription_general_test.py` **6/6**
- `web/job_manager_test.py` **12/12**、`web/ui_cancel_test.py` **8/8**
- `tools/practice_page_test.py` **84/84**（真实UI速度/倒计时/节拍器/A-B/暂停续播、响应式、完整与部分手别门禁）；`tools/browser_smoke.py` 新旧模板各 **105/105**
- `web/engine_repair_test.py` **23/23**（三权重补全/Range续传/坏SHA/安装器分支）；`web/public_portability_test.py` **30/30**（内置示例/链接、一键补全含SynthTab进度和自动2/2）。最终公开ZIP解压后的freshDB `workbench_section_test.py` **83/83**、guitar_page **34/34**（该纯吉他预测没有空弦音，条件式的空弦分项自动跳过；根机混音探针页完整 **35/35**）、portability **30/30**（见 `logs/web/GUITAR_V170_VALIDATION.md` 与 Release notes）。

更详细的接口、设计和本地验证记录见 [web/README.md](web/README.md)、[web/API_CONTRACT.md](web/API_CONTRACT.md)、[web/PLAN.md](web/PLAN.md)。

### 目录

```text
web/                 Sonora 前端 + 本地桥接服务 + 账号/谱库 API + 验收脚本
web/assets/          页面图片（示例音频因版权未包含）
tools/               预处理、量化、五线谱、MIDI、页面构建、转谱辅助工具
assets/piano/        Salamander Grand Piano 采样（CC-BY 3.0；仅钢琴页）
assets/guitar/       26个CC-BY 3.0原声吉他采样（仅吉他页；Tone.js guitar-acoustic + FluidR3_GM）
60_page/             单文件跟弹页的 HTML 模板
docs/                GitHub Pages 介绍页与截图
requirements*.txt    已锁定的依赖
安装Sonora.cmd/.ps1  首次一键安装：Python/.venv/CPU 依赖/缓存/端口 → 自动启动并打开环境体检
StartSonora.cmd/.ps1 一键启动本地服务
```

## 隐私、版权与第三方

- 你的音频与生成的谱只保存在本机；账号在本地 SQLite，口令只存加盐哈希。
- 仓库公开的是**源代码、模板和可再分发的 CC-BY 钢琴/吉他采样**；不包含任何原曲录音、用户上传、转谱成品、日志或账号数据。
- 使用别人享有著作权的音乐前，请先确认你有权处理/分享该录音；本仓库不对上传内容的版权作授权。
- 第三方依赖与钢琴采样署名见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。本仓库暂未声明统一的开源许可证，请勿默认任意再分发；如需指定许可证可提交 Issue。

---

**Sonora 声谱** · 让练习有迹可循。

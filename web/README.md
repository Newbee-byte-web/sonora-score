# Sonora 声谱 · 独立网页（M6–M9 本地版）

Sonora 的独立入口：**落地页 / 真实账号 / 音频导入与草稿 / 模型连接 / 真实转谱作业 / 谱库同步 / 单文件跟弹页**。

一个本地服务即可运行：浏览器 → `web/bridge_server.py`（静态文件 + SQLite 账号/谱库 + 转谱 API）→
Transkun + Beat This! → 量化谱面 → 卷帘 / 五线谱 / 简谱 → 保存进该账号谱库 → 打开跟弹页。
页面不依赖外部网络、字体或构建工具。路线见 [PLAN.md](PLAN.md)，接口见 [API_CONTRACT.md](API_CONTRACT.md)。

> 当前是**本机使用版**，没有公网部署，没有 HTTPS 终止、邮件验证、找回密码或 OAuth；不要把服务直接暴露到公网。

## v1.9.4 / API 0.12.4（2026-12-25，默认小更新）：三连音/装饰音量化

- `tools/quantize_piano.py`自适应60tick二进制 vs80tick十六分三连音网格（逐拍、相位容忍的onset残差证据，覆盖八/十六分三连音；不做全曲升级）；时长按所选网格量化；短倚音候选标grace，MusicXML真实grace note，tuplets由music21写出；roll/MIDI/page/result/report保留ornament/quantization信息。不新增模型/权重。
- health features新增`piano_triplet_grace_quantization`。`tools/quantize_piano_test.py`19/19、集成14/14、浏览器6/6、piano_v181 26/26；v194复评MAESTRO/公版基准详`logs/web/QUANTIZATION_V194_REPORT.md`，全事件notation onset下降来自grace记谱性质，paired measured-only .9942；限制32分三连音/其他连音/装饰类型及候选非真值见报告。

## v1.9.3 / API 0.12.3（2026-12-25，默认小更新）：钢琴基准数据与关键指标

- health `version:"0.12.3"`、`SonoraApp/0.12.3`，features新增`piano_benchmark_suite`；本机械更新仅给评测/发布追踪，无界面/模型/权重变动。
- `eval/piano_benchmark_v1/` 3首公版Mutopia MIDI本地Salamander根音合成FLAC + gold逐音hand/onset/offset/velocity/beats/downbeats/tempo/meter/key，dev2/test1冻结；原MAESTRO真实录音基准保留并今日复核。
- `tools/piano_benchmark.py`复用mir_eval onset/offset，加入手别acc@匹配音、tempo相对误差、beat/downbeat F1(70ms)、meter/key、notation onset F1；首基线onsetF1 .9951 / onset+offset .7909 / hand acc .9669 / beatF1 .9557 / downbeatF1 .45 / meter1of3 / key3of3 / notation onsetF1 .9951。报告`logs/web/PIANO_BENCHMARK_V193_REPORT.md`。基准是合成、公版、小样本，不能称真人通用准确率。

## v1.9.2 / API 0.12.2（2026-12-24 晚，默认小更新）：自动左右手建议 + 卷帘双色 + 单手练习

- **规则手别**：`tools/assign_hands.py` `rule-dp-v192`在量化音符上按onset分组束搜索（24状态），组内音高单调分L/R；代价为C4软音区、手跨度、手位移动连续性与休止衰减；全部piano音符恰有L/R，guitar仍空。不是演奏者真值/无新权重。`build_score`把`handAssignment`及每行hand写入`60_score_code.json`/qmap，经roll/pedal-roll/result/report传至页面；新页MIDI通道1右、2左。
- **跟弹页**：左手青绿 `#43e0cb`、右手粉红 `#ff7eaa`，深浅键盘/活跃音同色系，legend显示L/R数量；完整手别解锁双手/左手/右手；单手过滤卷帘/键盘/声音/续播；五线谱/简谱仍完整参考。旧谱无手别保持禁用不猜；内置`assets/sample-sonora.html/.mid`已重建9青/15粉；新测试`web/hand_assignment_v192_test.py`23/23。

## v1.9.1 / API 0.12.1（2026-12-24，默认小更新）：钢琴区间转谱 + 公版曲库 + 轻量更新

- **区间转谱**：钢琴工作台导入音频后显示 `TRANSCRIPTION RANGE`：两枚滑块（step 0.1s）、波形亮区/暗区、实时起止时间与时长。默认整段，若源长≥600s则先选前600s；所选<1s或>600s时开始按钮禁用并解释；可一键恢复整段/前10分钟。区间与音频/谱名一样存IndexedDB草稿并在恢复时带回。完整版与便携版共用此UI/后端。
- **后端**：`POST /api/v1/jobs`新增可选multipart字段`startSeconds`,`endSeconds`。`transcribe_job.transcribe_new_audio(...,start_seconds=None,end_seconds=None)`以原文件时长校验范围；只让所选区间参与`preprocess.py --start/--end`和后续全部步骤，原音频可超过10分钟（只限制所选区间≤600s）。返回`clip`及report同名字段；项目卡显示片段。`build_staff`修正短片段高/低音谱表尾小节分别缺失导致失败：两谱表统一补到max(score measures, top实际, bottom实际)。
- **公版曲库**：`web/assets/public-scores/`新增3首Mutopia Project明确Public Domain的钢琴小步舞曲（BWV Anh.118/120/121）的PDF、原始MIDI、.ly与`SOURCES.json`；`PUBLIC_PIANO_SCORES`只读内置卡片显示“公版曲谱·Mutopia”，链接本地PDF/原始MIDI/来源页，刷新与服务同步后仍存在且不重复，不计“我的生成谱”。
- **下载/升级**：Release同时提供本次小增量update ZIP与完整便携包；见根README、`logs/web/UPDATE_V191_VALIDATION.md`。

## v1.9.0 / API 0.12.0（2026-12-23）：离线钢琴便携版，下载解压双击即用

- **为解决换机下载/启动/补下载门槛**，交付 `Sonora-Piano-v1.9.0.zip`：自带可移动的CPython312（`runtime/python`）、裁剪后的钢琴依赖（torch/torchaudio/transkun/beat_this/music21/verovio等）、Transkun与Beat This!权重、本地应用。无需Python/pip/权重下载/安装器。该ZIP约1GB未压缩，详见发布记录。
- **无配置启动**：根目录`Sonora.exe` → `StartSonora.ps1` 检测到`runtime/python/python.exe`时设 `SONORA_PORTABLE_PROFILE=piano`、`TORCH_HOME=runtime/models`、离线环境变量、自动端口8765起、打开`#/app/piano`。同机再次点会复用已有服务；端口被别的程序占用会自动换下一个。
- **便携profile**：`web/bridge_server.py` 的health在profile=piano时只返回ready的钢琴模式与已内置2权重（137,467,119B），features含`offline_piano_portable`、`no_setup_or_weight_download`；拒绝吉他任务。`web/app.js` 的便携标记（只注入便携包`web/index.html`，源码默认不开）把工作台文案改为离线钢琴版、吉他卡显示“不含此引擎”且不是链接；`/app/guitar`无上传器；`/connect`与`/checkup`显示无需设置/下载；启动自动连接同源`/api/v1/health`，导入→开始转谱不需先点连接。
- **可重定位工具调用**：`transcribe_job._tool_command`在便携profile用 `sys.executable -c`调用`transkun.transcribe:main`/`beat_this.cli:main`，不依赖pip生成的写死绝对路径`.venv\Scripts\*.exe`。`build_staff`增加PUBLIC/PROGRAMDATA ASCII缓存候选，照顾中文Windows用户名。没有新模型/算法。
- **完整版保留**：`sonora-score-v1.9.0.zip`源码/完整模式仍三板块、吉他可用；源码venv和开发测试不随便携包。便携测试 `web/portable_v190_test.py` 22/22（真实15s钢琴任务、页面本地请求、无下载）；详见 `logs/web/OFFLINE_PORTABLE_V190_VALIDATION.md`。

## v1.8.1 / API 0.11.1（2026-12-22 晚）：专注钢琴·10分钟长音频、音长精度、圆角卷帘（小更新）

- **只做小更新**：普通修复沿用版本规则 v1.8.0→**v1.8.1** / API **0.11.1**（`SonoraApp/0.11.1`）；新增 features `piano_long_audio_10min`、`piano_duration_refinement`、`piano_roll_rounded_visuals`。没有新权重/新依赖；三板块、独立工作区、示例、报告/草稿隔离均保持。
- **长音频**：`MAX_DURATION_SECONDS`/health `limits.maxAudioSeconds` **600 秒（10分钟）**，上传提示和超限失败文案同步。修复 `tools/build_staff.py` 的 Verovio 字体缓存：只使用可写 ASCII TEMP/TMP/LOCALAPPDATA（可 `SONORA_VEROVIO_DATA_DIR` 指定），完整检查2680个资源、临时目录复制后原子替换。根因是系统 temp 不可写时 `tempfile.gettempdir()` 回退到含中文的项目目录导致字体加载失败；修复后原先失败的181s/228s五线谱构建分别8.7s/22.3s成功。真实 **597.8s** 钢琴QA输入（原创公开示例循环拼接，不入包）完成全流程：1175音/245小节，**174.75s**本机CPU（Transkun154.78s、staff5.27s，计时非保证）。任意长混音的准确率仍未解决。
- **音长**：试听包络不再于 note-off 前60ms淡出：保持音体至结束前12ms，结束后最多18ms消噪收尾（`data-playback-duration-refinement=full-body-short-release-v181`）。`tools/export_midi.py` 的音符时长改由同一份实际/踏板卷帘 `61_roll_pedal.json` 的毫秒值按MIDI tick取整，onset/pitch/velocity仍是量化谱，同音高再次起奏会截断；clean01的1513音中1310音在半个tick内，203音为同音高截断。`build_score.py` 钢琴量化时值改为从已吸附 onset 只对相对时长取整，qmap/score记录前后误差。吉他分支不改；共享MIDI/模板变化经过吉他页35/35回归。
- **圆角卷帘**：钢琴音量块真圆弧 `roundedBlockPath`/`arcTo`，半径最高8px、圆角描边、当前音柔光+浅色高光、车道对比增强、半秒细网格。`web/assets/sample-sonora.html`、官方 `dist/跟弹学习页_v2.html` 已重建；截图`logs/web/v181_piano_roll_rounded.png`。
- **回归**：`web/piano_v181_test.py` **26/26**、`tools/browser_smoke.py` **110/110**、`tools/check_midi_export.py` **29/29**、`tools/practice_page_test.py` **84/84**、`tools/guitar_page_test.py` **35/35**；详见 `logs/web/PIANO_PATCH_V181_VALIDATION.md`。

## v1.8.0 / API 0.11.0（2026-12-22）：三板块工作台 + 独立钢琴/吉他工作区 + 原创吉他示例

- **版本规则**：按用户指示，此后普通升级仅 `+0.0.1`；只有用户描述的大升级才 `+0.1.0`。本次是用户描述的结构性大升级，v1.7.0 → **v1.8.0**，API 0.10.0 → **0.11.0**。以后普通发布为 v1.8.1/v1.8.2…，不自动升 minor。
- **入口**：`#/app` 登录后可看到三个板块 `workspace-choice` → **钢琴转谱** `/app/piano`、**吉他转谱** `/app/guitar`、**敬请期待** `/app/upcoming`。前两者进入固定模式，第三个仅预告不提供上传/播放器/任务。导航“工作台”保持指向入口，不再直接进入上传器。
- **不互通**：删除 `transcriptionMode` 单选和 `state.transcriptionMode`；`data-workspace` 与路由决定类型。钢琴/吉他两个固定工作区各用自己 `workspace-mode-lock`、示例播放器、统计、最近谱面、草稿。`state.activeJobs={piano,guitar}` 两套独立轮询；IndexedDB draft 记录和 state metadata 带 `mode`（旧草稿迁移默认 piano）。每个工作区只轮询/显示自己的任务，互不抢占；谱库 `/library?mode=piano|guitar` 页签与从工作区进入时自动过滤，`/library` 无参数可全局查看。移除前端 `rerun-with-piano` / `retry-with-piano` 入口与提示（后台旧 `/rerun` API 保留兼容，但界面不暴露）。
- **两套原创示例**：钢琴仍是 `assets/sonora-demo.wav` + `sample-sonora.html`，吉他新增 `assets/sonora-guitar-demo.wav`（`tools/build_guitar_demo_audio.py`，CC-BY吉他采样原创4小节指弹，80BPM、34拨弦、14.2s）+ `sample-sonora-guitar.html` / `.mid`（真实SynthTab流程 `test_guitar_demo_002`，108音、7小节、81.08BPM、C major）。卡片 class `recent-player guitar-sample|piano-sample`，`data-sample-mode`，分别只在自己的工作区出现。吉他示例页面播放仍为真实原声吉他采样。
- **示例流程 bug**：吉他量化发生同音高 onset-collision drop 时，`build_duration_variants.build_raw_roll` 不再要求 sourceIndex 全排列，只映射 score 保留音；`build_score` stats 记录 overlapTrimmed/overlapDropped，`check_score` 对应审计。避免真实重复拨弦吉他谱在 raw roll 阶段整单失败。
- **API**：`SERVICE_VERSION="0.11.0"` / `SonoraApp/0.11`，features 增 `split_workbench`、`separate_piano_guitar_workspaces`、`guitar_demo_audio`。无新权重/新运行依赖；model ID仍 `transkun-2+beat-this` 仅作连接 ID（UI提示与两个独立工作区区分）。引擎页两模式仅诊断，不标记当前选择。
- **验收**：新 `web/workbench_section_test.py` 覆盖三板块、无单选、两套示例解码/播放、种子/草稿/任务/谱库隔离、真实吉他任务运行期间切钢琴再返回继续、报告无跨模式按钮、390px移动与reduced-motion。更新 engine_section/environment_check/public_portability/smoke/bridge_smoke/ui_cancel/transcription_report 断言。证据 `logs/web/WORKBENCH_SPLIT_V180_VALIDATION.md`。

## v1.7.0 / API 0.10.0（2026-12-22 晚）：真实原声吉他试听 + SynthTab 干净吉他直接弦品

- **请尽量找较纯净的钢琴或吉他曲目**：工作台模式提示、引擎卡、转谱报告、README 与 Release 都明确写。干净的吉他独奏/清唱伴奏优先；以人声/钢琴/鼓为主、吉他不可闻的歌曲不应期待可用吉他谱。混音仍可能显著不准，**本版不声称解决任意混音**。
- **吉他试听改为真实原声吉他**：26 个 CC-BY 3.0 采样根音（Tone.js guitar-acoustic 12 + FluidR3_GM acoustic_guitar_steel 14；范围 E2–D6，2,369,934 B，逐文件 hash 在 `assets/guitar/manifest.json`）。只嵌吉他页；钢琴页仍用 Salamander 大钢琴30根。按钮“▶ 播放（原声吉他）”、音色 credit、`data-audio-source="acoustic-guitar-samples"`；Chrome 实际解码26根并调度样本缓冲，零振荡器回退。不能再把吉他页声音/按钮当大钢琴。
- **准确率路径彻底改**：新增 `tools/synthtab_guitar.py`。六轨能量显示吉他 ≥97%（或手动纯吉他）→ 官方 SynthTab TabCNNx4 GuitarSet 微调模型，逐帧直接预测六弦×（0–19品或静音）→ 解码音符/弦品。13,141,374参数；FP32 ONNX 权重52,567,478 B（SHA256 `52a81db…b308ae`）不随包，新增 `synthtab_weights` 一键补全。Basic Pitch仅补同音高同弦品重复拨弦起音切分（不改音高/弦品）。混音能量门槛继续走 v1.6 HTDemucs_6s+串音剔除+Basic Pitch+TabSampler 回退，因为 SynthTab 在分离后混音更差。
- **真实录音本地QA（非用户原曲/非正式盲测）**：六首 GuitarSet 实录（3 comp+3 solo，真实弹奏；含重复扫弦）P/R/F1 .909/.756/.816 → **.938/.935/.936**，匹配弦品恰合56.5%→**99.6%**；原05探针F1 .915→.974。上游split依赖文件系统顺序，本QA的六首按两种可复现目录排序重建均在末两chunk；不能当作上游盲测/任意歌保证。完整表/限制：`logs/web/GUITAR_V170_VALIDATION.md`、`guitar_v170_validation_metrics.json`。
- **接口/结果**：health `0.10.0`/`SonoraApp/0.10`，features `clean_guitar_synthtab`,`guitar_playback_samples`；guitar requirements15个含`synthtab_weights`，缓存5权重245,150,785B（233.8 MB）。`20_perf_primary.json.guitar` 增 `transcriptionEngine="synthtab_clean_guitar"`, `synthtab{upstreamRepo,revision,weight SHA256/bytes, decode, onsetHelper, frame stats}`；报告新引擎名/解码阈值/干净输入醒目提醒。原 v1.6 mixed 报告字段仍兼容。
- **验收**：`tools/guitar_page_test.py` **35/35**（含26采样解码/原声吉他按钮/credit/真实播放调度/暂停）；隔离freshDB `workbench_section_test.py` **83/83**（真实API纯吉他作业 `web_20261222_163053_6616` 59音/全流程62.83s本机CPU；报告→三视图→钢琴复跑→移动/reduced motion）；engine50/50、environment48/48、repair23/23、portability30/30。重建后的官方钢琴页仍走Salamander；回归见发布记录。模型来源/许可见 `assets/guitar/README.md` 与验证报告（上游仓库CC BY4.0；数据集另标CC BY-NC4.0，商业使用请核对）。

## v1.6.0 / API 0.9.0（2026-12-22 上午）：混音吉他六轨隔离 + “现在怎么弹”

- 针对 v1.5 反馈：吉他任务不再用 HDEMUCS `other`。`tools/guitar_isolate.py` 调 Demucs 4.1.0 HTDemucs_6s（CPU，shifts=3/seed0，权重54,885,744 B，不在包）；六轨能量 guitar≥.97 时保留 `00_audio.wav` 并沿用独奏阈值，否则将独立 guitar 轨写 `30_guitar_isolated.wav`，以混音阈值 onset.60/frame.50/min58ms/conf.55识别。对六个 stem 都跑 Basic Pitch；其他轨同 pitch、起音差≤.05s且置信度≥吉他候选80%的候选作为串音剔除（剔18/76 on final QA mix；安全回退有标志）。能量份额/门槛/阈值/剔除细节在 `30_guitar_isolation.json` 和 `20_perf_primary.json.guitar.isolation`，报告/API有字段。
- 准确率（本地可控合成混音，非用户原曲/非留出泛化）：同一GuitarSet 58参考音分别叠加人声/钢琴/鼓/贝斯；v1.5 HDEMUCS-other→v1.6 P/R/F1 从 .507/.638/.565 到 **.828/.828/.828**；更难B .433/.448/.441→**.759/.707/.732**。纯独奏自动分支保留原音频，仍 .900/.931/.915。混音弦/品匹配音恰合约73%，是推荐非原指法；数字是压力探针，不保证任意歌曲。证据 `logs/web/GUITAR_MIXED_VALIDATION.md`、`logs/web/guitar_v160_mixed_metrics.json`。
- 吉他卷帘上方新增显眼 `#guitarCue`：随 seek/播放逐音显示“3弦·2品 / 1弦·空弦（0）”，明确左手按哪弦哪品（靠近品丝）/空弦不用按、右手拨哪根、然后下一音；同时发声按≤55ms onset群组一起列出。钢琴页隐藏cue。试听仍钢琴采样并披露。
- `engine_status`/`engine_repair` 现在要求并一键补全 `demucs6s_weights`（不再要求 HDEMUCS guitar 权重）；依赖锁新增 Demucs 4.1.0。API **0.9.0** `SonoraApp/0.9`，features增 `guitar_mix_isolation`、`guitar_play_hints`，guitar检查项14个。三视图弦品/量化/TabSampler/标准调弦无变调夹边界不变；`tools/guitar_page_test.py`31/31、workbench82/82、piano browser105/105、practice84/84。

## v1.5.0 / API 0.8.0（2026-12-22 凌晨）：模式「多乐器」→「转吉他谱」

- 工作台第二模式从 `general` 换成 `guitar`：独奏保留原音频，混音由 HDEMUCS 仅取 `other` 声部；Guitar-tuned Basic Pitch 高置信度识别音高，TabSampler（MIT，`tools/tabsampler`）解码标准调弦六弦品位。旧 `general` 报告仍可读，但旧 `general` 值不能提交新任务。
- 新生成的吉他页三视图全用同一份弦品数据：六弦列 + 块内品位的卷帘 + 底部 6×23 指板；单个 Treble8vb 吉他高音谱号（谱面高写八度，每音标弦名+品）；吉他简谱音级/时值 + 弦品小签。钢琴左右手控件隐藏；试听仍是钢琴采样并明示不是吉他音色。仅标准调弦、无变调夹、≤22品；弦/品是推荐按法，非原手别/指法金标。
- 音高阈值 onset 0.70 / frame 0.40 / 最短 58 ms / 音符置信度 ≥0.55。一条公开授权 GuitarSet 轨的本地探针：pitch P/R/F1 = 0.900/0.931/0.915，匹配54音的恰合弦品 41/54；按法预设同轨调过，非留出泛化保证。详见 `logs/web/GUITAR_MODE_VALIDATION.md`、`logs/web/guitar_accuracy_metrics.json`。
- 验收：`tools/guitar_page_test.py` 26/26，`web/workbench_section_test.py` 82/82（真实全曲吉他上传/报告/三视图/钢琴复跑/移动端），engine 49/49、environment 48/48、report 26/26（legacy general 兼容）、general_regression 6/6、job_manager 12/12、fresh DB smoke 83/83；重建双模式模板后的 piano `browser_smoke.py` 105/105、`practice_page_test.py` 84/84。`API_CONTRACT.md` 更新完整吉他数据契约。

## v1.4.1 / API 0.7.0（2026-12-21 晚）：另一个电脑上的公开包可用性修复

从公开 v1.4.0 ZIP 在隔离目录启动后复现了用户报告：①工作台示例仍指向作者本机的 One night，音频 404 后按钮禁用；②示例/主页/谱库多处链接到未随公开包发布的 `dist/跟弹学习页_v2.html`、`dist/跟弹学习页_v2.mid`，点击 404；③已安装依赖但没有 Torch Hub 权重时连接显示 0/2、缺 Beat This! + HDEMUCS，却只能看不能修。

- **公开包内置一个真正可用的原创示例**：新增 `tools/build_public_demo_audio.py`（4 小节、100 BPM 的原创 C 大调短句，使用仓库内的 CC-BY Salamander 钢琴采样合成，不含原曲录音）；经真实钢琴转谱流水线得到 24 音/5 小节/11.8 秒（拍号是近似估计，和所有自动初稿一样）。公开资产同时带 `web/assets/sonora-demo.wav`（1,040,804 B）、`web/assets/sample-sonora.html`（2,907,621 B，走最新练琴模板）、`web/assets/sample-sonora.mid`（338 B）。`web/assets/sample-roll.png` 也换成这张新示例页截图。`SAMPLE_PROJECT` 改为“Sonora 示例练习 / Sonora 原创示例”，**旧的 localStorage 示例卡自动迁移为新的内置示例**；工作台、谱库、主页按钮/计数和 `authStory` 全部去掉 One night 的失效链接与硬编码。
- **模型权重一键补全**：新增需登录的 `GET/POST /api/v1/engine/repair`（API **0.7.0**, `SonoraApp/0.7`；health features 增加 `engine_repair`）。只补 Torch Hub 的两个自动权重：Beat This! 81,058,141 B + HDEMUCS 334,697,255 B；后台线程用固定官方 URL 下载，`.part` 原子落盘，支持 HTTP Range，校验字节数与 SHA-256，进度 `completedBytes/totalBytes/currentLabel/phase` 可轮询。若缺包/包内权重或 Transkun 权重 → 409 `needs_installer`，仍只给安装器指引，不伪装已修复。前端引擎页新增 “MODEL WEIGHT REPAIR” 面板：缺失名称/大小、一键补全按钮、进度条；完成自动重新检测并显示 `2/2 个模式已就绪`。环境体检里的相关 fix 也补充“可在转谱引擎页点‘一键补全’”。
- **验证**：`web/engine_repair_test.py` **23/23**（伪造大文件、本地 HTTP Range、中断 `.part` 续传、坏 SHA 不落盘、手动修复分支、已就绪 no-op）；`web/public_portability_test.py` **30/30**（真实示例音频可播/暂停、无旧链接、示例 HTML/MIDI/音频200并有练琴面板；路由模拟缺失权重→一键按钮→进度→完成→自动2/2；登录边界）。真实空 Torch 缓存下的一键下载与最终 2/2 见 `logs/web/ITERATION4_1_PUBLIC_PORTABILITY_VALIDATION.md`。回归 `web/engine_section_test.py`、`web/environment_check_test.py`、`web/workbench_section_test.py`、`web/home_section_test.py`、`web/smoke_test.py` 通过结果见同报告。
- **边界**：服务 API 升 0.7.0，模板语法未变；公开包仍不含 One night 原录音/成品、用户数据、日志或模型权重（自动权重由用户同意后下载到本机 Torch Hub 缓存）。作者本机的 `web/assets/one-night-preview.mp3` 保留但不再是内置示例，也不在公开发布包中。

## 迭代 4（2026-12-21 晚）：练琴体验——变速、倒计时、节拍器、A-B 循环、就近续播

- **练琴设置面板**（`60_page/跟弹学习页_v2.html`）：顶部播放控制下方新增一块三栏面板。速度滑条 **30–100%**、5% 步进，上方五个可点速度点 **30/50/70/85/100%**；只改播放速度，不改音高。WebAudio 调度、倒计时后的走时与节拍器使用同一速度换算，播放中改速会从当前歌曲时间重排而非回零。滑条可拖到 35% 这类中间值，显示当前百分比。
- **3-2-1 倒计时**默认开启（可关）：大号居中遮罩显示 3→2→1→开始，期间时间不走，开始/继续都先倒数；倒计时中再按播放可取消并保留原续播点。A-B 回跳不会重新倒计时。**节拍器**可选、默认关：按本谱 `beatTimes` 轻响、`beatPositions===1` 重音；开关会重新调度。**A-B 循环**：按当前位置设 A 点/B 点或清除；须先设 A，B 至少晚于 A 0.2 秒，否则显示中文提示；到 B 回 A 继续并显示循环次数，音频/节拍器只调度到 B，清除后立即恢复全程。**暂停续播**：暂停时在所选练习模式内找 ±1.25 秒内最近的实际音符起音并提示，继续时从该起音开始；初次播放仍从 0，拖动进度条按用户所选位置。
- **左右手模式（准确度优先，不猜）**：审查发现当前转谱的演奏 MIDI 单轨单通道、`20_perf_primary.json` 无手别字段、`60_score_code.json` 的 `split:null`/`handNote` 声明未知/`code` 手别全空，`eval/gold` 也没有手别金标，因此不能确认左右手，不采用音高阈值等猜测。新模板明确显示“练习模式 双手/左手/右手”、并说明“手别未知 / 不会按音高猜测”，左/右按钮锁定。底层只对**全部音符都有 L/R（无缺口）**的谱面解锁：单手模式会过滤卷帘、键盘、声音调度、活跃计数与续播锚点；部分标注仍锁定。合成全量/部分手别副本已验证 1/5/6 活跃计数、11/84 音分别调度、左手续播锚点 2283ms 而非右手 1226ms；该合成只用于测试，不是识别模型。五线谱/简谱保留完整参考。
- **验收**：新增 `tools/practice_page_test.py` **84/84 PASS**（真实UI倒计时与取消、暂停续播、100%=1.00x/50%=0.51x/35%中间档、无回零重排、节拍器21拍/11重音、A-B重复与清除、1440/820/390/320无横溢、手别门禁与合成单手过滤）。`tools/browser_smoke.py` 现兼容新旧模板（`--id` 可测本地副本）：新模板 clean01 副本 **105/105**、未改的旧正式页 **105/105**。`web/workbench_section_test.py` **82/82 PASS**（隔离 8877 新库，真实 general 任务完成并输出新版页面）。`node --check` / `py_compile` PASS。截图 `logs/web/66-practice-desktop.png` … `73-practice-real-general.png`；报告 `logs/web/ITERATION4_PRACTICE_VALIDATION.md`。
- **边界**：本轮纯模板/测试/文档，不改服务接口，仍 **0.6.0**；受保护正式成品 `dist/跟弹学习页_v2.html`/`docs/index.html` 原字节保持不动，旧谱页不会被改写，**新转谱/重跑的页面**使用新模板。本地新模板演示页为 `dist/练琴体验演示_v1.4.html`（从 clean01 数据副本构建，仅本地）。

## 迭代 3（2026-12-21 晚）：一键安装 + 中文环境体检

- **一键安装**：项目根目录新增 **`安装Sonora.cmd`**（调用带 BOM 的 `InstallSonora.ps1`，兼容 Windows PowerShell 5.1）。流程：检查 Python 3.12（找不到会说明并打开 python.org）→ 创建/修复 `.venv`（损坏旧环境改名 `.venv.broken-*` 备份）→ 安装 CPU 版 `torch==2.4.1+cpu` / `torchaudio==2.4.1+cpu` → `pip install --no-deps -r requirements.lock.txt` → 只读检测模型缓存与端口 → 自动启动并打开 `#/checkup`。如果 Sonora 已在运行，安装器直接打开页面；默认端口被其他程序占用时自动改选邻近空闲端口；`-CheckOnly -NoOpen -NoPause` 只体检不改环境，`-Port` 可选端口。
- **安装器真实阻断修复**：`requirements.lock.txt` 第 88 行开头有隐藏 U+FEFF（`absl-py==2.5.1`），会让 `pip install --no-deps -r` 报 `Invalid requirement`，在第三步中断。已移除 BOM 并新增回归断言。另修复服务控制台 “Open” 提示写死 8765 的问题，现在显示真实端口。
- **环境体检页** 路由 `#/checkup`，导航第五项 **环境体检**（公开，访客也可看），只读调用同源 `GET /api/v1/checkup`：
  - 顶部中文状态 `ready`（环境就绪，可以开始转谱）/ `attention`（可以继续，但还有提醒）/ `blocked`（还缺运行组件，先按提示修复），并显示模式就绪数、权重缓存数/大小、提醒数。
  - 基础环境：Python 版本（要求3.12.x）、项目 `.venv`、可用磁盘、本地服务端口；每项中文状态、详情与“怎么修”。
  - 两种转谱模式分别列出全部 `requirements`（包与权重）；缺失项自动展开，逐条附 **“怎么修”**：缺依赖→关闭服务后跑 `安装Sonora.cmd`；缺 Beat This!/HDEMUCS 权重→首次使用自动下载约77/319 MB；缺 Transkun/Basic Pitch 包内权重→修复安装。
  - 模型缓存清单、下一步建议、页脚的一键安装说明，以及双处“重新体检”按钮（每次都会重新请求 API）。
  - 只读：不启动推理、不下载权重、不修改文件；API 失败/旧服务返回可读错误而非白屏。桌面 1440、手机 390、320、900 等宽度无横溢。
- **`GET /api/v1/checkup`**（v0.6 新增，免登录；仍受可选 Bearer 限制）返回 `summary`、`environment`（版本/venv/平台/CPU/磁盘/安装器存在；无绝对路径）、`checks[]`、`modes[].requirements[].fix`、`cache`、`recommendations`、`note`。服务版本 **0.6.0**（`SonoraApp/0.6`），health 的 `features` 加 `environment_checkup`。纯逻辑在 `web/environment_check.py`，CLI `python web\environment_check.py --json`。
- 验收：新增 `web/environment_check_test.py` **48/48 PASS**（真 API/无路径/版本、ready页、刷新请求、390、模拟缺 ONNX+HDEMUCS 的 blocked UI与fix、attention-only、503错误、`InstallSonora.ps1 -CheckOnly`、`安装Sonora.cmd` wrapper、已运行幂等、requirements BOM）；回归 `engine_section_test.py` **49/49**、`home_section_test.py` **50/50**、`transcription_report_test.py` **26/26**、`workbench_section_test.py` **82/82**、`smoke_test.py` **83/83**、`job_manager_test.py` **12/12**、`transcription_general_test.py` **6/6**。另实际运行 `安装Sonora.cmd -Port 8899 -NoOpen -NoPause`：五步走完并启动0.6.0，health/checkup=ready 2/2、4/4，随后停止测试实例（该路径已有`.venv`与torch，未重新下载大包）。截图 `logs/web/60-environment-checkup-desktop.png`、`61-environment-checkup-missing.png`、`62-environment-checkup-mobile.png`，报告 `logs/web/ITERATION3_INSTALL_CHECKUP_VALIDATION.md`。

## 迭代 2（2026-12-21 晚）：首页滚轮翻转 + 通用转谱报告 / 失败指引

- **首页 Hero 翻转触发改为滚轮**：鼠标停在 `.hero-deck` 上时，向下滚轮翻到“一束声音，三种读法”的结果面，向上滚轮翻回正面；悬停本身不再翻。使用累计阈值 48 与 480ms 锁定，防止触控板小抖动/连续翻面；**只有会改变当前朝向的滚轮才 `preventDefault`**，显示背面后继续同向滚动会正常滚页面。移出卡片不会自动翻回；`prefers-reduced-motion` 下不旋转，而是瞬时切换正/反面可见性。首页文案增加了“鼠标停在卡片上，滚动滚轮翻到结果面”的提示。`home_section_test.py` 更新并扩到 **50/50**。
- **通用转谱报告**：成功结果新增结构化 `result.report`（schemaVersion 1）：模式/引擎、实际选择的音频（`00_audio.wav` 或去鼓的 `30_general_mix.wav`）、是否去鼓、鼓能量占比与阈值、源能量估计、总耗时/各阶段耗时、音符/小节、BPM/调性、`rhythm`（`regular` / `irregular_fallback_4_4` / `approximate_meter`、原始 `timeSignatureSource`、观测/推断/弱起拍数、友好 warnings）及固定限制。`finishJob` 把 report 随谱项目存到服务器；谱库卡与首页最新完成卡都有 **“转谱报告”** 按钮。
- **报告弹窗**（可访问、自动聚焦报告标题而非底部按钮）：顶部固定提醒“实验模式：输出的是钢琴缩谱初稿，不包含鼓谱”；把拍位/回退 4/4 警告放在数据事实之前；显示 10 项关键事实、可展开的阶段耗时/HDEMUCS 源能量/原始拍号说明。通用报告含 **“用钢琴模式再转一次”**；桌面 1440 与手机 390 均验证。
- **更明确的失败提示**：`transcribe_job.explain_job_failure()` 把异常映射为 `failure{code,title,hint,stage,suggestedMode}`，保留原始 `error`。常见分别：没有有音高声部→换清晰短片段/钢琴模式；HDEMUCS 失败→检查通用模式权重与日志；音频太短/太长/无法读取；MIDI 导出/结构/量化等。`jobPanelHtml` 显示具体标题、原始信息、下一步建议；“再试一次”、可选“改用钢琴模式再试”（切换模式后复用草稿）、“查看最近转谱日志”、“收起任务，保留草稿”。前端提交/轮询的 401/404/断连也写入结构化 failure。
- **用钢琴模式再转一次**：新 `POST /api/v1/jobs/{jobId}/rerun {transcriptionMode:"piano"}`；服务端只允许本人已完成任务，复用 `曲目/<scoreId>/00_audio.wav`（无则 `00_source.*`）创建**新 task/新 score**，保留原任务/报告。前端在报告里点它→回到工作台，activeJob 为 piano，显示 `Transkun 识别钢琴` 的进度并照常轮询/取消。当时接口版本 **0.5.0**，`server_version=SonoraApp/0.5`（迭代3后为0.6.0/0.6）。
- 验收：`web/workbench_section_test.py` **82/82**（真实 general 作业产出报告、弹窗 10 facts/节拍 warnings、真实 piano rerun 并取消）、`web/home_section_test.py` **50/50**、新增 `web/transcription_report_test.py` **26/26**（分类单元 + API 校验 + 失败指引 UI + 真实 41_structure 的拍位回退告警 UI）、`web/engine_section_test.py` **49/49**、`web/smoke_test.py` **83/83**、`web/job_manager_test.py` **12/12**、`web/transcription_general_test.py` **6/6**。截图 `logs/web/53-general-transcription-report.png`、`55-general-transcription-report-mobile.png`、`56-general-failure-guidance.png`、`54-piano-rerun-from-report.png`、`57-general-rhythm-fallback-report.png`。详见 `logs/web/ITERATION2_REPORT_AND_WHEEL_VALIDATION.md`。

## 转谱引擎页（2026-12-21 下午，迭代 1）

- 原“模型连接”入口升级为 **「转谱引擎」**（路由仍是 `#/connect`）：页面同时展示**钢琴独奏**与**多乐器 / 混合音乐（实验）**两张引擎卡，标明当前工作台模式、各引擎的模型/适用音频与关键依赖。
- `GET /api/v1/health` 的 `transcriptionModes` 不再是只写文案：现在报告每个模式的 `ready` / `missing` / `requirements`，并新增 `engineCache`（4 类模型权重的文件就绪情况与字节数）和 `engineProbe` 检测时间。检测通过 `web/engine_status.py` 查已安装的包 + 已知权重文件，**不启动推理、不伪造在线**；空缓存或缺少权重时对应模式明确显示“缺少组件”。
- “测试连接”仍只发一个真实健康检查；成功后逐模式显示 **已就绪 / 缺少组件 / 待检测**，结果写进 `state.connection.modes`。按钮在已连接后变为“重新检测”，状态显示服务版本、上次检测时间和 **450.5 MB / 4 个权重文件**（本机实测）。
- 下方“模型缓存与本地诊断”列出 Transkun 2、Beat This!、HDEMUCS、Basic Pitch ONNX 各自的大小和位置标签（不回传本机绝对路径）；“查看最近转谱日志”通过需登录的 `GET /api/v1/engine/log` 打开当前账号最近一条有日志任务的尾部 16 KB。
- 安全/边界：日志接口按当前账号过滤，别的账号仍返回 404；`startTranscription` 若发现当前工作台模式 `ready:false`，会在发 `POST /api/v1/jobs` 之前阻止并说明缺的组件，保留草稿并引导到转谱引擎页。`transcriptionMode` 仍是工作台的选择；`model` 固定 ID `transkun-2+beat-this` 作为整个本地服务的连接 ID，两个模式共用。
- 模型连接页的旧文案“只用 Transkun / 账号后端尚未接入”已移除；`PROVIDERS`、服务 `/api/v1/models` 和页面提示统一说明现在是双模式服务。当时接口版本 **0.5.0**，`server_version=SonoraApp/0.5`（迭代3后为0.6.0/0.6）。
- 验收：新增 `web/engine_section_test.py` **49/49 PASS**（隔离 8877）：真实 health 两模式就绪 + 空缓存缺组件、零外露绝对路径、未登录日志 401、新账号日志 404、未检测→已就绪、重新检测、模式标记跟随、日志弹窗、390 单列、缺组件状态与作业前置拦截。回归 `smoke_test.py` **83/83**、`home_section_test.py` **50/50**、`workbench_section_test.py` **82/82**、`job_manager_test.py` **12/12**。
  截图：`logs/web/49-engine-section-before-test.png`、`50-engine-section-ready.png`、`51-engine-section-mobile.png`；详见 `logs/web/ITERATION1_ENGINE_ROOM_VALIDATION.md`。

## 首页板块精修（2026-12-20）

- 顶部导航整体略放大：高度 74→82px，品牌/导航字号与头像同步上调，桌面与 390px 仍无横溢。
- 首页 Hero 是 **3D 翻转卡**：正面是 One night 跟弹页，背面是“一束声音，三种读法”的结果面
  （1513 NOTES / 83 MEASURES / 480 PPQ / MIDI READY）。**不自动循环**；当前触发见上面“迭代 2”——鼠标停在卡片上滚动滚轮翻面（不是悬停），
  翻转过渡 0.95s；`prefers-reduced-motion` 下不旋转，改为瞬时换面。
- 头像菜单新增 **“我的谱子”**（带本人生成数量；访客菜单也有，登录后自动回跳）。新路由 `#/my-scores`
  只显示当前用户生成并保存的谱子，不含样例与草稿；带计数条、空态引导、打开跟弹页/MIDI/删除。
- 验收：`web/home_section_test.py` **50/50 PASS**（隔离服务，含滚轮翻转）；`web/smoke_test.py` 回归 **83/83 PASS**。
  详情与截图见 `logs/web/HOME_SECTION_VALIDATION.md`。

## 工作台板块精修（2026-12-21）

- **三块顶部卡片对齐**：导入音频主面板与右侧 `TRANSCRIPTION ENGINE` / `YOUR SOUND` 整列的上下沿对齐；右侧两卡等高等宽；
  主面板、侧栏卡片用 stretch 布局填充，错误/取消任务卡片变高时侧栏同样拉齐。1440 与 390 无横溢。
- **「最近的谱面」重排**：左卡改为 One night 试听播放器（大圆形播放键、进度条、时间、5 段均衡条）；
  点击真实播放 `web/assets/one-night-preview.mp3`（原 clean01 的 `00_source.mp3` 副本，SHA 未变），
  同时缓慢喷出 20+ 个随机颜色/大小/方向的 `.flying-note` 音符（3.6–6.7s，随后轻量持续喷出）；暂停/离开路由会 stop 音频、
  清理定时器；`prefers-reduced-motion` 只播放音频、不生成音符。右卡只显示当前账号**最新生成**的谱面（按日期最新在前），
  无生成谱时显示空态；样例不再作为普通近期卡片重复出现。
- **转谱模式**（工作台「选择转谱模式」）：默认 `piano` = Transkun 2 + Beat This!；
  `general` = torchaudio HDEMUCS（去鼓）→ Basic Pitch 0.4 ONNX（乐器件无关）→ 现有 Beat This! / 量化 / 卷帘 / 五线谱 / MIDI / 跟弹页。
  若 HDEMUCS 判定的鼓能量占比 <0.5%，`general` 直接用原音频（避免给独奏乐器引入分离染色）；否则用 `30_general_mix.wav`
  （bass+other+vocals，去鼓）识别。通用模式无踏板（`pedal: []`），结果写 `durationMode:"general-raw"` 与 `result.general` 诊断。
  它是**实验性的钢琴缩谱初稿**：人声/吉他/弦乐等的音高可以进谱，复杂编曲的鼓谱不输出，节奏/声部不保证逐音正确。
  真实小号 5.33s 曾暴露 Beat This! 不规则拍位 `1,1,1,1,2,3,4,5` 使 `build_structure.py` 在 72% 中止；
  现在回退近似 4/4 并在 `timeSignatureSource` 明确标注 approximate，小号作业完成 12 音/4 小节。
- **修复转谱失败根因**：mido 默认用 Latin-1 写 MIDI `track_name` 元数据，中文曲名在 92%「MIDI 导出」抛
  `UnicodeEncodeError`。`tools/export_midi.py` 现在仅在需要时改用 `MidiFile.charset='utf-8'` 重试；ASCII/Latin-1 曲名导出字节不变。
  旧失败曲目（`风吹心散   梦恋`）的 `44_score_export.mid` 与 `dist/jobs/web_20261220_115104_467a.html` 已重新生成验证。
- 依赖：`basic-pitch==0.4.0`（`--no-deps`，仅 ONNX 后端，不装 TensorFlow）、`onnxruntime==1.32.0`、`librosa==1.0.1`、
  `resampy==0.4.3`、`scikit-learn==1.10.0`；`torchaudio` 2.4.1 的 HDEMUCS 权重首次使用会下载约 319 MB 到 torchaudio 缓存。
- 验收：`web/workbench_section_test.py` **82/82 PASS**（隔离 8877 + 真实通用模式 UI 作业/报告/piano rerun；含中文标题、播放/暂停/音符/移动端/reduced-motion）；
  `web/smoke_test.py` **83/83**、`web/home_section_test.py` **50/50**、`web/bridge_smoke_test.py` **26/26**（上一轮钢琴模式真实 15s 证据，本轮不冒充重跑），
  `tools/check_midi_export.py` **24/24**（新增中文标题回归）、`web/transcription_general_test.py` **6/6**（不规则拍位回退/模式校验）。
  详见 `logs/web/WORKBENCH_SECTION_VALIDATION.md`。

## 启动（一个进程）

**首次使用**：双击项目根目录的 **`安装Sonora.cmd`**。它会检查 Python 3.12、创建 `.venv`、安装 CPU 依赖、检测模型缓存和端口，并自动启动浏览器打开环境体检页；如没有 Python 会说明去哪下载。只检查不改环境：`安装Sonora.cmd -CheckOnly -NoOpen -NoPause`。

**以后每次**推荐双击桌面上的 **“Sonora 声谱”快捷方式**，或项目根目录的 **`StartSonora.cmd`**（`StartSonora.ps1` 会先检查 8765 是否已运行：已运行就只打开页面；缺 `.venv` 会提示先运行安装器；端口被占会给出提示）。旧的 `启动Sonora.cmd` 仍保留，但首次使用也应先运行 `安装Sonora.cmd`。也可以在项目根目录：

```powershell
$env:PYTHONUTF8='1'
.\.venv\Scripts\python.exe web\bridge_server.py --open
```

浏览器会打开 **http://127.0.0.1:8765/web/**（`--open` 可省略，再手动打开这个地址）。
按 `Ctrl+C` 或关闭终端即可停止；当前任务会被中止，排队任务留到下次启动。

可选参数：

```powershell
# 换端口 / 换数据库（隔离测试时有用）
.\.venv\Scripts\python.exe web\bridge_server.py --port 8877 --db logs\web\test_smoke.sqlite3
# 只开 API、不托管静态页面（兼容旧桥接用法）
.\.venv\Scripts\python.exe web\bridge_server.py --no-static
# 可选 API 密钥（前端在“转谱引擎 → 访问密钥”里填同一个值）
.\.venv\Scripts\python.exe web\bridge_server.py --token <key>
```

旧的“静态 4321 + 桥接 8765”仍可用（已保留本地跨源与 CSP 兼容）：静态页通过
`http://127.0.0.1:4321/web/` 打开，账号请求会发往同地的 8765 服务。根目录的一键启动不再需要两个终端。

**演示账号**：`demo@sonora.app` / `demo1234`（林夏，u_lin）、`mira@sonora.app` / `mira1234`（Mira，u_mira）。
登录页可“一键填入”。注册账号写入本机 SQLite；账号与验证码之类的外部服务不存在。

## 已经走通的真实路径

1. 落地页 → 头像菜单 → 登录 / 创建账号；受保护页面自动回跳登录，登录后回到原目的地。
2. **真实账号**：`/api/auth/register|login|me|logout`；浏览器只拿 `HttpOnly; SameSite=Lax; Path=/` 的 `sonora_session` Cookie（30 天），不把口令或会话 token 写进 localStorage。
   切换账号会先退出旧会话，再到登录页输入目标邮箱密码；不会无密码切换。
3. **谱库同步**：已完成转谱存入该账号的服务器谱表；换浏览器/清浏览器存储后再登录仍能取回。登录时也会把旧版留在浏览器里的本人完成谱补传到服务器。
4. **导入音频**：点击/回车/拖放。接受 MP3 / WAV / FLAC / M4A / AAC / OGG / OGA / Opus / WMA / AIFF / AIF / AMR / WebM / MP4，上传上限 250 MB（服务 HTTP 上限 320 MB）。
   浏览器 WebAudio 能解码时显示时长、采样率、声道、波形与试听；提交前整理为 WAV。不能解码时保留原文件，服务用 `soundfile` 尝试。
5. **草稿**：原始 Blob 进 IndexedDB，元数据进 localStorage；可改**谱名**，标题随草稿保存/恢复、也随上传表单发送。刷新后在谱库“继续转谱”。
6. **转谱引擎**：默认 `Sonora 本地转谱服务` / `http://127.0.0.1:8765` / `transkun-2+beat-this`（这是服务连接 ID，不是模式）。测试连接发真实 `GET /api/v1/health`，逐模式显示 `ready`；密钥只在当前标签页 `sessionStorage['sonora.apiKey']`。
7. **转谱**：`POST /api/v1/jobs`（需登录账号 Cookie）→ 真实阶段：准备 → Transkun → Beat This! → 结构/量化 → 卷帘 → 五线谱 → MIDI → 页面。进度面板刷新后续跟同一 `jobId`。
   - **取消**：正在跑或已排队的任务都能从面板“取消转谱 → 确认取消”；正在跑的模型子进程会被中止，不发布 player/MIDI，草稿保留。
   - **失败**：显示可读原因 + “再试一次 / 收起并保留草稿”。401/404 有单独提示（登录过期或作业记录丢失）。
   - **完成**：新谱同步进服务器谱库，原始草稿移除；可打开跟弹页、下载 MIDI；谱库卡片可“删除”（只删账号谱库记录，不删磁盘产物）。
8. **新谱产物**只放 `dist/jobs/<scoreId>.html` / `.mid` 与 `曲目/web_*`；**绝不修改 clean01 / 正式 dist 页 / docs 副本**。
   新歌卷帘仍用用户选定的 **C：Transkun 原始时长 + CC64 踏板延音**；五线谱/简谱用 PPQ 480 量化谱。

## 服务端与边界

- **`web/bridge_server.py`**：Python 标准库 `ThreadingHTTPServer`；静态 `/web/` `/dist/` 白名单；`/api/auth/*`、`/api/scores`、`/api/v1/*`；一个后台 worker 顺序执行 CPU 任务。
- **`web/auth_service.py`**：stdlib `sqlite3`。口令 PBKDF2-HMAC-SHA256（310,000 次 + 16 字节随机盐）；session token 256 位随机，仅存 SHA-256 摘要；30 天过期；按邮箱 5 次失败 / 5 分钟内存限流；`scores` 按 `(user_id, id)` 隔离，服务端强制 `ownerEmail` 为当前会话用户。链接只允许相对路径或 http(s)，拒 `javascript:`。
- **鉴权边界**：jobs 与 scores 的读写需要登录会话；不能读取/取消/删除别的账号的记录（按 owner id 过滤）。可选 `--token` 作为额外 API 层；登录会话也可通过它。
- **Cookie/跨源**：`credentials: include`；CORS 只回显同源、本机回环同端口与旧静态 4321 来源，其他来源 `Origin` 的写请求 403。`SONORA_ALLOWED_ORIGINS`（逗号分隔）可追加明确的来源。
- **安全响应**：`X-Content-Type-Options: nosniff`、`Referrer-Policy: no-referrer`、`X-Frame-Options: DENY`、API `Cache-Control: no-store`；`web/index.html` 有约束脚本/连接的 CSP meta（无 `unsafe-eval`）。
- **作业恢复**：作业状态落盘 `logs/web/jobs/<jobId>.json`，无 `result` 的列表接口不返回结果细节。
  - 启动时：`queued` 且原上传还在 → 重新排队（`resumedAfterRestart=true`）；`processing` → 标为 `error`（中断，需从草稿再试）；`ready/error/cancelled` 保留。
  - 正常 `Ctrl+C` 停止：当前子进程被中止，排队任务保留在磁盘等下回启动。
  - 取消：queued 立即 `cancelled`；processing 置取消标志并终止子进程，得到 `cancelled`、`result=null`，临时上传清掉，草稿保留。
- **上限**：上传 320 MB / 15 分钟音频 / 单 worker；每账号最多同时 3 个排队/转谱中任务，整机 12 个（超额 POST → 400 可读原因）。CPU 上 15 秒 WAV 最近实测 22.36 秒（本机负载不同，本轮此前 58.17 / 122 秒），30 秒样例约 96.5 秒。一次只跑一个任务。
- **没做的**：公网部署与 HTTPS、邮件验证/找回密码、OAuth、管理员后台、账号导出/注销、多实例共享同一 jobs 目录的锁。SQLite 数据本身未加密；适合受信的个人本机环境。新谱是模型初稿，不宣称准确率，也没做人工逐音校对。

## 文件

| 文件 | 作用 |
|---|---|
| [index.html](index.html) | 页面骨架 + CSP meta；无 inline script |
| [styles.css](styles.css) | 设计系统、响应式、reduced-motion、焦点与新增控件 |
| [app.js](app.js) | hash 路由、账号、音频解码、草稿/标题、API 连接、转谱模式、作业轮询/取消、谱库同步/删除、首页翻转卡、内置原创示例试听、“我的谱子”、转谱报告、环境体检页、模型权重补全状态 |
| [auth_service.py](auth_service.py) | SQLite 账号、PBKDF2、哈希会话、按用户谱库、限流与输入校验 |
| [bridge_server.py](bridge_server.py) | 同源静态 + 账号/谱库 API + 转谱 API + job 恢复/取消/优雅停止 + `/api/v1/checkup` + 需登录的 `/api/v1/engine/repair`（0.7.0） |
| [engine_repair.py](engine_repair.py) | 单一后台权重补全：Beat This! + HTDemucs_6s（mirror/canonical URL fallback）、Range 续传、字节+SHA256校验、进度、自动/手动分类；v1.6不再下载HDEMUCS |
| [engine_status.py](engine_status.py) | 不导入模型的就绪探测：已安装包 + Transkun/Beat This!/HTDemucs_6s/Basic Pitch权重文件；guitar 14项检查，输出每模式 `ready/missing/requirements` 与缓存字节数(192,583,307 B) |
| [environment_check.py](environment_check.py) | 只读环境体检：Python/.venv/磁盘/端口 + 每模式缺失项中文“怎么修”、模型缓存与下一步建议；CLI `--json`/文本 |
| [transcribe_job.py](transcribe_job.py) | 真实转谱流水线与新曲目产物（不覆盖 clean01 / 正式页） |
| [smoke_test.py](smoke_test.py) | 浏览器 UI 全流程（模拟转谱 API，真实账号/核验/同步/删除）；最近 **83/83** |
| [home_section_test.py](home_section_test.py) | 首页板块验收：滚轮翻转（阈值/锁定/页面滚动/悬停不触发）、reduced-motion 瞬时换面、“我的谱子”空态/同步/删除/移动；**50/50** |
| [workbench_section_test.py](workbench_section_test.py) | 工作台验收：三块对齐、试听播放与飞音符、最新生成谱、真实通用作业（中文标题）、结构化报告/告警/节拍、piano rerun、390/reduced-motion；**82/82** |
| [engine_section_test.py](engine_section_test.py) | 转谱引擎页验收：真实 health 就绪、空缓存缺权重、缓存占用、未登录/无日志边界、详情/重新检测、日志弹窗、模式拦截、390；**49/49** |
| [transcription_report_test.py](transcription_report_test.py) | 迭代2报告与失败验收：失败分类/拍位回退单元、rerun API 校验、失败卡标题/建议/钢琴后备 UI、真实结构拍位回退告警渲染；**26/26** |
| [environment_check_test.py](environment_check_test.py) | 迭代3一键安装/环境体检验收：API/ready/blocked/attention/错误态页面、390、PowerShell CheckOnly、中文 cmd wrapper、幂等、requirements BOM；**48/48** |
| [engine_repair_test.py](engine_repair_test.py) | 迭代4.1权重补全单测/本地 HTTP 集成：启动/进度/完成、Range `.part` 续传、坏 SHA 拒绝、needs_installer、ready no-op；**23/23** |
| [public_portability_test.py](public_portability_test.py) | 公开包可用性 UI：内置示例音频真实播放、示例页/MIDI 200、无旧死链；模拟缺失权重的一键补全→进度→完成→自动2/2；**30/30** |
| [../tools/practice_page_test.py](../tools/practice_page_test.py) | 迭代4练琴页验收：真实UI速度/倒计时/节拍器/A-B/暂停续播、响应式、全量与部分手别门禁；**84/84** |
| [../60_page/跟弹学习页_v2.html](../60_page/跟弹学习页_v2.html) | 单文件跟弹页模板（迭代4新增练琴设置、倒计时遮罩与练习模式手别门禁） |
| [transcription_general_test.py](transcription_general_test.py) | 通用转谱鲁棒性：短片段不规则 Beat This! 拍位→近似4/4回退、正常拍位路径、未知模式拒绝；**6/6** |
| [bridge_smoke_test.py](bridge_smoke_test.py) | 真实浏览器→账号→桥接→Transkun→新 player 端到端；最近 **26/26** |
| [auth_smoke_test.py](auth_smoke_test.py) | SQLite/API 安全与多用户隔离、Hash 落库、限流；最近 **34/34** |
| [cancel_smoke_test.py](cancel_smoke_test.py) | 真实排队/运行中取消、跨账号拒绝、清理；最近 **16/16** |
| [ui_cancel_test.py](ui_cancel_test.py) | 浏览器点击取消→确认→取消态的 UI 验收；最近 **8/8** |
| [job_manager_test.py](job_manager_test.py) | 重启恢复/队列重排/中断标记/优雅停止保留队列的快速单测；最近 **12/12** |
| [PLAN.md](PLAN.md) / [API_CONTRACT.md](API_CONTRACT.md) | 里程碑与接口约定 |
| [assets/sample-roll.png](assets/sample-roll.png) | 首页跟弹页真实截图 |
| [../启动Sonora.cmd](../启动Sonora.cmd) | 双击启动并打开 `http://127.0.0.1:8765/web/` |
| [../StartSonora.cmd](../StartSonora.cmd) / [../StartSonora.ps1](../StartSonora.ps1) | 新版启动器：重复启动检测、缺环境/端口占用提示；支持 `-Port`、`-NoOpen` |
| [../安装Sonora.cmd](../安装Sonora.cmd) / [../InstallSonora.ps1](../InstallSonora.ps1) | 迭代3 一键安装器：Python 3.12 检查、.venv、CPU 依赖、缓存/端口检测、自动启动并打开环境体检；支持 `-CheckOnly`、`-Port`、`-NoOpen` |

## 验收

先启动服务（默认 8765），然后在项目根目录：

```powershell
$env:PYTHONUTF8='1'
node --check web\app.js
.\.venv\Scripts\python.exe -m py_compile web\auth_service.py web\bridge_server.py web\transcribe_job.py

.\.venv\Scripts\python.exe web\job_manager_test.py      # 秒级，不需要服务
.\.venv\Scripts\python.exe web\smoke_test.py            # ~1 分钟；真实账号，转谱 API 用 Playwright 路由模拟
.\.venv\Scripts\python.exe web\home_section_test.py     # ~15 秒；首页/头像“我的谱子”板块（用隔离服务时设 SONORA_BASE）
.\.venv\Scripts\python.exe web\engine_section_test.py   # 转谱引擎就绪/缓存/日志；需要服务
.\.venv\Scripts\python.exe web\transcription_report_test.py     # 报告/失败分类/rerun API/失败提示 UI
.\.venv\Scripts\python.exe web\environment_check_test.py        # 环境体检页/API + 安装器只读验收
.\.venv\Scripts\python.exe web\engine_repair_test.py             # 无网络：权重补全/续传/坏校验/安装器分支
.\.venv\Scripts\python.exe web\public_portability_test.py        # 公开包示例/链接/一键补全 UI（SONORA_BASE）
.\.venv\Scripts\python.exe web\workbench_section_test.py         # ~1–3 分钟；真实通用作业 + 报告 + piano rerun
.\.venv\Scripts\python.exe web\bridge_smoke_test.py     # ~2 分钟；真实 CPU 模型，15s 音频
.\.venv\Scripts\python.exe web\auth_smoke_test.py --db logs\web\sonora.sqlite3
.\.venv\Scripts\python.exe web\cancel_smoke_test.py    # ~10–20s；真实排队/运行中取消
.\.venv\Scripts\python.exe web\ui_cancel_test.py       # ~15–60s；真实 UI 取消
```

- 隔离建议：另起 `--port 8877 --db logs\web\test_smoke.sqlite3`，测试时设 `SONORA_BASE=http://127.0.0.1:8877/web/`；
  `auth_smoke_test.py` 用 `--base http://127.0.0.1:8877 --db logs\web\test_smoke.sqlite3`，其余用 `--base`/环境。
- Playwright 脚本设置 `bypass_csp=True` 只为让测试的 `page.evaluate` 能运行；正常浏览器仍强制 CSP。
  已另用不带 bypass 的 Chrome 验证页面在 CSP 下正常启动、无 CSP violation。
- 测试都用全新的浏览器 context，不动用户的真实浏览器 profile；`job_manager_test.py` 用临时目录和 stub，不跑模型、不动 clean01。
- 最近验收日志：`logs/web/smoke_test.txt`、`bridge_smoke_test.txt`、`auth_smoke_test.txt`、`cancel_smoke_test.txt`、`ui_cancel_test.txt`、`job_manager_test.txt`、`home_section_test.txt`。
  截图 `logs/web/01-landing.png` … `20-ui-job-cancelled.png`；`17`/`18`/`19` 是真实 15s 转谱结果，`20` 是真实取消后的 UI；
  `22`/`23` 是首页翻转正反面，`24` 是头像“我的谱子”菜单，`29`/`30`/`31` 是手机“我的谱子”/桌面空态/桌面有谱。
- 汇总：`logs/web/FINAL_M6_M9_VALIDATION.md`（M6–M9 后端/转谱）、`logs/web/HOME_SECTION_VALIDATION.md`（首页板块精修）、
  `logs/web/WORKBENCH_SECTION_VALIDATION.md`（工作台板块精修）、`logs/web/ITERATION1_ENGINE_ROOM_VALIDATION.md`、
  `logs/web/ITERATION2_REPORT_AND_WHEEL_VALIDATION.md`、`logs/web/ITERATION3_INSTALL_CHECKUP_VALIDATION.md`、
  `logs/web/ITERATION4_PRACTICE_VALIDATION.md`（本轮）。
- 受保护产物（正式 `dist/跟弹学习页_v2.html`、`dist/跟弹学习页_v2.mid`、`docs/index.html` 与 `.mid`、`曲目/clean01` 的 roll/export/logs）在真实端到端测试后再次核验 SHA 未变；测试日志里有记录。

## 已知边界与后续

- 这是**本地个人版**：账号没有邮箱验证、密码找回、OAuth、二次验证；不要当公网生产认证系统用。若要上线，至少需要 HTTPS、正式域名/Cookie `Secure`、真实限流与备份运维。
- 会话 Cookie 在本地 HTTP 下无 `Secure`（HTTPS 反向代理传 `X-Forwarded-Proto: https` 时会自动加）；密码哈希/会话哈希在 SQLite；数据未加密。
- 一个本地实例一次一个 CPU 任务；多个实例共享同一 `logs/web/jobs` 没有文件锁，不建议同时启动。
- 浏览器解码与波形依赖 WebAudio；上传转码前的格式仍要受 `soundfile` 支持。钢琴模式针对独奏钢琴；通用模式是实验性的钢琴缩谱初稿，
  不输出鼓谱，复杂编曲的准确率无保证。两种模式输出都是自动初稿。
- 可做的下一步（不属于本次）：人工校对/修订谱面、导出 MusicXML/PDF、更多账户安全设置、后台队列与云端部署。

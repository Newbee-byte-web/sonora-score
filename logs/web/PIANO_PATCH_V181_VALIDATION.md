# v1.8.1 小更新验收：钢琴长音频、音长精度、圆角卷帘

- 版本规则：用户明确这是“小更新”，所以 **v1.8.0 → v1.8.1 / API 0.11.1**（`SonoraApp/0.11.1`），只加 `0.0.1`。没有升级工作台结构或吉他功能，没有新模型权重/新依赖。
- 聚焦范围：钢琴转谱（10分钟上限及真实长音频失败修复）、音符时长、钢琴卷帘的清晰度/圆角。三板块、独立工作区、示例、草稿/任务/谱库隔离保持。
- 机器汇总：`logs/web/piano_patch_v181_metrics.json`；最终截图 `logs/web/v181_piano_roll_rounded.png`（235,338 B）与 `v181_piano_roll_closeup.png`（80,087 B）。

## 1. 长音频：找到真实失败点并在相同曲目上复验

- 用户最近4条失败钢琴任务：`job_20261222_203501_5a9188`（181.160s，2177音，101小节）、`job_20261222_202830_96909e`（227.906s，1707音，174小节），以及两条较早同曲重试。Transkun/Beat This!/结构/量化/卷帘都成功，均在 **86% 五线谱构建**失败（`exit 1` 或原生崩溃 `3221225477`）。
- 根因：`tools/build_staff.py::_verovio_resource_path()` 用 `tempfile.gettempdir()` 选择字体缓存。系统 temp 在当前受限进程不可写时，Python 会退回到 `E:\音乐\跟弹学习页_v2`，Verovio 从含中文的目录加载字体失败（最小复现：`setResourcePath(...) == False`，报 Bravura/Leipzig/text 字体加载错误）。即使目录内文件完整也不可用。
- 修复：只选择纯 ASCII 且有写权限的 `TEMP` / `TMP` / `LOCALAPPDATA/Sonora/cache`（可用 `SONORA_VEROVIO_DATA_DIR` 显式指定）；校验源/目标全部 **2680** 个字体数据文件与大小；在临时目录复制完整后原子替换；失败时抛明确的缓存准备错误。不再仅凭 `Bravura.xml` 是否存在就认为缓存完整。
- 复验原失败曲目：181s 的五线谱构建 **8.7s/17页**成功；228s **22.3s/17页**成功。日志 `v181_staff_181s_fixed.log`、`v181_staff_228s_fixed.log`；这些用户音频仅在本地 QA，不进公开包。
- **上限设为10分钟**：`web/transcribe_job.py MAX_DURATION_SECONDS=600.0`；health `/api/v1/health limits.maxAudioSeconds=600.0`；上传提示“音频最长 10 分钟（600 秒）”；超限错误 `audio_too_long` 同步。之前代码里写900s但真实任务3分钟就失败，现在承诺和可完成的长测一致。
- **真实597.8秒钢琴长测**：使用公开原创 `web/assets/sonora-demo.wav` 循环+静音间隔合成的QA输入 `logs/web/v181_long_piano_600s_qa.wav`（仅本地验证，不发布）。`transcribe_new_audio(... score_id=test_long_piano_600s_qa, mode=piano)` 完整通过：**1175音、245小节、50 BPM、C major、15页五线谱、页面6,796,805B、MIDI9,387B**。本机CPU **174.75s**：preprocess1.77s、Transkun154.78s、notes0.27s、Beat This!10.78s、staff5.27s、page0.52s（单次，计时随CPU/负载变化）。日志 `v181_long10_transcribe.log`。
- Chrome 实测长页：加载 **1.81s**，1175个简谱音/15个五线谱页，seek max=597800ms，0 JS错误/0失败请求/无横溢；`data-piano-note-shape=rounded-arc`。日志 `v181_long10_browser_probe.log`、截图 `v181_long10_roll_probe.png`。

## 2. 音长：从听到的淡出和导出的 MIDI 两处修正

- **试听包络 BUG**：模板旧代码在 `t0+dur-0.06` 就开始指数淡出，每个音在记谱结束前已明显变小，属于系统性偏短。现在保持音体到 `t0+dur-0.012`，在 `t0+dur+0.018` 平滑到近零（12ms lead + 18ms tail，仅消爆音）。`data-playback-duration-refinement=full-body-short-release-v181`；采样与合成回退使用同一时序规则。这是试听修正，不改音量/音高。
- **量化谱时值**：`tools/build_score.py` 钢琴分支不再独立吸附 note-off；保持 onsets 不变，从已吸附 onset 对原始相对时长取整到32分网格；验证无新增同音高重叠。`60_score_code.json.durationRefinement` 与 `60_quantize_map.json.stats` 记录前后平均绝对 tick 误差。228s 真实曲目：**17.636 → 14.454 ticks（约−18%）**；clean01：15.933→15.377 ticks（−3.5%）；吉他分支未改。这是较小但真实的改善，不夸大。
- **导出MIDI保留演奏长度**：`tools/export_midi.py` 的 onset/pitch/velocity仍来自量化谱；每个 note-off 改由与页面同源的 `61_roll_pedal.json`（吉他则 `60_roll.json`）实际毫秒时长换算到最近 MIDI tick，并在同音高下次起奏处截断。相比旧版“独立吸附且不含踏板延音”，clean01 **1310/1513（86.58%）** 的导出时值误差≤半个 tick（BPM83.33，tick≈1.5ms，半 tick≈0.75ms），**中位绝对误差0.48ms**；剩余 **203** 音是同音高重叠截断（保留物理上不能同时延响两个同音高的规则），所以均值22.73ms、最大1545.9ms由这些有意截断贡献。旧量化谱网格对比同份演奏/踏板卷帘的均值549.41ms、中位349.99ms（含其未保留的踏板延音）。`check_midi_export.py` 29项逐音验证；`midiDurationMode=performance-roll-to-ticks-v181` 写入导出日志。
- 未改 Transkun 模型权重/帧率/音符阈值。这里修的是可直接验证的播放/时值映射与试听淡出，不宣称达到专业人工制谱的逐音 ground truth。

## 3. 钢琴卷帘更清晰、真圆角

- 新 `roundedBlockPath(ctx,...r)` 使用4段 `ctx.arcTo`，钢琴音块半径最高 **8px**（旧 `roundRect` 圆角上限3px，观感偏方）；所有音都有圆角细描边，当前音为柔光黄块+圆角浅色描边+内部高光。
- 背景黑白键车道对比提高；新增半秒细网格（整秒/5秒亮线保留）；长音圆润成胶囊，短音仍保留轮廓。`data-piano-note-shape=rounded-arc`、`data-piano-note-outline=rounded-glow`、`data-piano-grid=half-second`。未扩展吉他视觉。
- 重建产物：`60_page/跟弹学习页_v2.html`（85,553 B，SHA256 `a78fd631…a8bd7`）→ 官方 `dist/跟弹学习页_v2.html`/`docs/index.html`（6,130,129 B，`build=c3a686dbec68`，SHA256 `baceaf44…224c5`）；公开钢琴示例 `web/assets/sample-sonora.html`（2,929,591 B，build `93ff311d7101`，SHA256 `1f64c305…7a3c`）与 `sample-sonora.mid`（359 B，SHA256 `43f2ccc3…ece2b`）；共享模板/导出器的吉他示例也重建并回归 `sample-sonora-guitar.html` 3,614,128 B / `.mid` 967 B。

## 4. 验证汇总（最终代码）

| 测试 | 结果 |
|---|---:|
| `web/piano_v181_test.py`（新） | **26/26** |
| `tools/browser_smoke.py`（新圆角/半秒/包络断言） | **110/110** |
| `tools/check_midi_export.py`（新逐音时长、同音高截断、MIDI对账） | **29/29** |
| `tools/check_duration_variants.py` | **35/35** |
| `tools/check_score.py` / `tools/check_html.py` | PASS / PASS |
| `tools/practice_page_test.py` | **84/84** |
| `tools/guitar_page_test.py`（公开吉他示例重建后） | **35/35** |
| `web/workbench_section_test.py`（真实吉他UI任务+隔离，完整） | **78/78** |
| `web/engine_section_test.py` / `environment_check_test.py` | **50/50** / **48/48** |
| `web/public_portability_test.py` / `transcription_report_test.py` | **35/35** / **26/26** |
| `web/engine_repair_test.py` / `transcription_general_test.py` / `job_manager_test.py` | **23/23** / **6/6** / **12/12** |
| `web/smoke_test.py` / `bridge_smoke_test.py`（真实钢琴E2E） | **83/83** / **26/26** |
| `web/ui_cancel_test.py` / `home_section_test.py` | **8/8** / **50/50** |

说明：最终 guitar/workbench 回归在 `TORCH_HOME=logs/web/v181_torch_home`（从已验证缓存完整复制的只读源镜像）下运行，避免测试沙箱不能写用户缓存 `refs/main` 的权限噪声；复制的 SynthTab/HTDemucs/BeatThis 权重字节相同，产品代码未改模型或缓存路径。源/示例页面为重建后的最终文件。日志全部在 `logs/web/v181_*.log`。

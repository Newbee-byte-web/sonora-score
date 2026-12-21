# 60_page · 单文件 HTML 模板

- `跟弹学习页_v2.html`：三视图跟弹页（卷帘 / 五线谱 / 简谱），模板里不放曲目数据
- 占位符：`__SONG_JSON__`（卷帘）、`__SCORE_JSON__`（量化谱码）、`__STAFF_PAGES_JSON__`（五线谱 SVG 页）、`__SCORE_SHA256__`、`__BUILD_ID__`、`__PIANO_SAMPLES_JSON__`、`__MIDI_BASE64__`、`__MIDI_FILENAME__`
- 构建：`.\.venv\Scripts\python.exe tools\build_page.py --id clean01`
- 产物：`dist/跟弹学习页_v2.html`、`docs/index.html`（同字节），以及 `dist/跟弹学习页_v2.mid`、`docs/跟弹学习页_v2.mid`（同字节）

模板无外链/CDN/远程字体；字体用系统字体。30 个 Salamander Grand Piano V2 根音 MP3 由 `build_page.py`
以 base64 注入 `<script id="piano-samples">`，页面用 WebAudio `AudioBufferSourceNode` 采样器播放。
`pianoState=ready` 时按钮“▶ 播放（大钢琴）”；解码失败则回退合成（“▶ 播放（合成）”）。**不再用原曲 `<audio>`**。

## 练琴设置（迭代 4，2026-12-21）

- `#practicePanel` 三栏面板：**速度** `#speedRange` 30–100、step 5；`data-speed-preset` 五点为 30/50/70/85/100；`#speedValue` 与 `data-speed` 同步。时间映射 `nowTime()/scheduleFrom()` 乘以 `state.speed`；减速不改音高（采样 `playbackRate` 仍只做音高变换）。播放中改速重排当前时刻，不重置。
- **倒计时** `#countdownToggle` 默认 checked，`#countdownOverlay` 显示 3→2→1（`data-countdown-state=running|run|idle`），期间时间不走；倒计时中再按播放取消；开始/继续均倒计时，A-B 回跳不重倒计时。**节拍器** `#metronomeToggle` 默认关；按 `score.beatTimes` 调度短音，`beatPositions===1` 重音；`data-metronome-scheduled`/`data-metronome-accents` 为真实调度数。**A-B**：`#setABtn/#setBBtn/#clearABBtn`、`#loopInfo`、`data-loop-a/loop-b/loop-active/loop-count`；B≤A+0.2 拒绝；到 B 回 A 并重排；清除即恢复全程。**续播**：暂停后取所选练习模式下 ±1.25 秒内最近音符起音，`data-resume-anchor-ms` + `#resumeHint`；初次播放仍0，seek 用户位置不走锚点。
- **手别门禁**：`data-hand-data=missing|partial|full`、`data-hand-coverage`。仅当全部音符都有 `L`/`R` 才解锁 L/R（旧逻辑“有一条手别即显示”已提升为全量可信门槛）。单手会过滤卷帘、键盘、声音调度、活跃计数、续播锚点；五线谱/简谱保留完整参考。手别未知时明确显示原因，绝不按音高猜。测试 `tools/practice_page_test.py` 用合成手别副本验证这些路径；真实自动转谱没有手别数据，始终是双手。

当前三个标签：卷帘 / 五线谱 / 简谱。五线谱由 `build_staff.py` 生成的 Verovio SVG 内联；
简谱由内嵌 `60_score_code.json` 在浏览器里生成（83 小节=1 拍弱起+82 整小节、1513 音、13 页五线谱）。

- 卷帘：横轴=88 键音高，上方=未来、下方=现在；键盘紧贴卷帘底部。
  待弹方块按琴键分色：**白键淡青（原色 `rgba(90,222,198,α)`）、黑键深青 `rgba(24,120,115,.95)`**；
  正在响方块和琴键仍是黄色。下方原先的“待弹音符 / 正在响”图例文字已删除。
- 五线谱：当前小节金色框 + 小节内纵向指针；简谱：当前小节高亮 + 当前音组描边；
  两视图各有 `#staffNow/#jianpuNow` 的“▶ 第 N 小节”，并各自在 `max-height:72vh` 滚动框里跟随。
- 左右手组改为“练习模式（双手/左手/右手）”，始终可见；无完整 L/R 数据时左/右按钮锁定并显示“手别未知”的原因（迭代4前是整组隐藏）。
- **页面校对已按用户要求撤除**：无 `data-view="verify"`、无 `verifyView`、无编辑器 JS/CSS/帮助；
  `?view=verify` 回退卷帘。底层 `tools/apply_edits.py` 仅作开发工具保留。
- **MIDI 下载**：顶部 `#midiBtn`（“下载 MIDI”）；点击 `downloadMidiFile()` 从
  `<script id="midi-data" type="application/octet-stream" data-filename="One-night_clean01_score.mid">`
  解 base64 并下载 `.mid`。MIDI 由 `tools/export_midi.py` 从量化谱面生成，不是 C 演奏时长。

2026-12-19 文案精简：正常页面只保留用户需要的信息；`?diag=1` 才显示诊断面板，去掉了
P5/Transkun/Verovio/PPQ 480 等开发说明和页脚长句。
2026-12-19 大钢琴采样：`data-audio-source=grand-piano`、`data-piano-sample-count=30`；
`data-piano-scheduled` 记录本次调度的样本节点数（合成 fallback 时为0）。弱起：
`SCORE_PICKUP_TICKS=score.pickupTicks`；简谱/位置标记按 [弱起, 完整小节…] 分段；`score.totalTicks` 优先于 measureCount×小节。
2026-12-19 下落卷帘：`data-roll-direction=falling`；`drawRoll()` 用 `keyGeometry/keyCenter/keyWidth`
与 `drawKeys()` 共用同一几何。

改动模板后必须先 `tools/export_midi.py --id clean01`，再重跑 `build_page.py`、`check_html.py`、
`check_midi_export.py`、`browser_smoke.py`。

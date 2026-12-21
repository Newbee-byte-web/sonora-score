# 60_page · 单文件 HTML 模板

- `跟弹学习页_v2.html`：三视图跟弹页（卷帘 / 五线谱 / 简谱），模板里不放曲目数据
- 占位符：`__SONG_JSON__`（卷帘）、`__SCORE_JSON__`（量化谱码）、`__STAFF_PAGES_JSON__`（五线谱 SVG 页）、`__SCORE_SHA256__`、`__BUILD_ID__`、`__PIANO_SAMPLES_JSON__`、`__MIDI_BASE64__`、`__MIDI_FILENAME__`
- 构建：`.\.venv\Scripts\python.exe tools\build_page.py --id clean01`
- 产物：`dist/跟弹学习页_v2.html`、`docs/index.html`（同字节），以及 `dist/跟弹学习页_v2.mid`、`docs/跟弹学习页_v2.mid`（同字节）

模板无外链/CDN/远程字体；字体用系统字体。30 个 Salamander Grand Piano V2 根音 MP3 由 `build_page.py`
以 base64 注入 `<script id="piano-samples">`，页面用 WebAudio `AudioBufferSourceNode` 采样器播放。
`pianoState=ready` 时按钮“▶ 播放（大钢琴）”；解码失败则回退合成（“▶ 播放（合成）”）。**不再用原曲 `<audio>`**。

当前三个标签：卷帘 / 五线谱 / 简谱。五线谱由 `build_staff.py` 生成的 Verovio SVG 内联；
简谱由内嵌 `60_score_code.json` 在浏览器里生成（83 小节=1 拍弱起+82 整小节、1513 音、13 页五线谱）。

- 卷帘：横轴=88 键音高，上方=未来、下方=现在；键盘紧贴卷帘底部。
  待弹方块按琴键分色：**白键淡青（原色 `rgba(90,222,198,α)`）、黑键深青 `rgba(24,120,115,.95)`**；
  正在响方块和琴键仍是黄色。下方原先的“待弹音符 / 正在响”图例文字已删除。
- 五线谱：当前小节金色框 + 小节内纵向指针；简谱：当前小节高亮 + 当前音组描边；
  两视图各有 `#staffNow/#jianpuNow` 的“▶ 第 N 小节”，并各自在 `max-height:72vh` 滚动框里跟随。
- 无手别数据时整个左右手筛选组隐藏；有 L/R 数据时自动显示，筛选会真正过滤。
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

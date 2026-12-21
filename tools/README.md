# tools · Python 小工具

## 约定

- 在项目根目录运行：
  ```powershell
  .\.venv\Scripts\python.exe tools\<脚本名>.py
  ```
- 脚本用 `Path(__file__).resolve().parents[1]` 找项目根目录；不要写死绝对路径。
- 不要在这里放模型权重、音频或生成物。

## 已有脚本（P5）

| 脚本 | 用途 |
|---|---|
| `check_env.py` | P0 Gate：Python/依赖/WAV/MIDI 回环/mir_eval/目录 |
| `preprocess.py` | 从 `00_source.*` 选一段（可为整曲）→ `00_audio.wav` + `00_meta.json` |
| `eval.py` | 评测：mir_eval 的 onset / onset+offset P/R/F1；`--self-test` 8 项；`--split dev/test` |
| `midi_to_notes.py` | `20_perf_primary.mid` → `20_perf_primary.json`（notes + CC64 pedal，秒） |
| `build_roll.py` | `20_perf_primary.json` → `60_roll.json`（毫秒时间轴，P2） |
| `build_structure.py` | `41_beats.txt` + notes → `41_structure.json`（Beat This! 拍、4/4、BPM、调性估计） |
| `build_score.py` | structure + performance → `42/43` MIDI + `60_score_code.json`（PPQ 480）+ `60_quantize_map.json` |
| `check_score.py` | 反解 `60_score_code` 与 `43_score_hands.mid` 对账（G22b，0 差异）；edited 状态会跳过旧 qmap 的覆盖检查 |
| `build_staff.py` | `60_score_code` → MusicXML（music21）→ Verovio SVG `60_staff_pages.json`（当前 13 页） |
| `check_staff.py` | 合并 MusicXML tie 后与 score code 逐音对账（当前 972+541=1513） |
| **`apply_edits.py`** | 开发工具（页面校对已取消，普通用户入口无）：校验旧 diff → 备份 → 改 `60_score_code` → 重建 |
| `build_page.py` | 注入 3 份数据 + 30 个采样 + 内嵌 MIDI → `dist/跟弹学习页_v2.html`、`docs/index.html`、同目录 `.mid`、`60_export_log.json` |
| `export_midi.py` | 读 `60_score_code.json` → `44_score_export.mid`：Type1/PPQ480/1513音/1拍弱起→4/4/♩=83.33/调G（谱面版） |
| `check_midi_export.py` | MIDI 逐音对账 score、拍号、速度、dist/docs 副本、export log（21项） |
| `check_html.py` | 静态对账：3 份嵌入数据、MIDI base64/按钮、三标签、校对入口移除、图例、配色、外链、hash、docs 副本（96项） |
| `browser_smoke.py` | 无头 Chrome 真跑：3 视图、105 项、实际点击 MIDI 下载并对账字节、下落卷帘+接入琴键、staff/jianpu 当前标记、30 个采样解码、离线、手别筛选、无报错 |
| `build_duration_variants.py` | 历史试验重建：从归档 A 数据生成 B/C 到 `logs/p5/duration_variants_archive/`；不改正式页 |
| `check_duration_variants.py` | 校验归档 A/B/C、C 同音不重叠，并确认正式 `60_roll.json` 就是 C（35项） |

## 常用流程

```powershell
# P2 转谱（2026-12-19 已对完整 251.565 s 重跑：Transkun 74.6 s，结果 1513 音）
.\.venv\Scripts\transkun.exe 曲目\clean01\00_audio.wav 曲目\clean01\20_perf_primary.mid --device cpu
.\.venv\Scripts\python.exe tools\midi_to_notes.py --id clean01 --runtime-seconds 74.6 --device cpu
# 全曲的 roll 在 build_score 后从 score 重建；不要再用旧的 build_roll（它会读旧 perf 时间轴）。

# P3 结构 → 量化 → 五线谱 → 页面
.\.venv\Scripts\beat_this.exe 曲目\clean01\00_audio.wav --output 曲目\clean01\41_beats.txt --gpu -1
.\.venv\Scripts\python.exe tools\build_structure.py --id clean01
.\.venv\Scripts\python.exe tools\build_score.py --id clean01
.\.venv\Scripts\python.exe tools\check_score.py --id clean01
.\.venv\Scripts\python.exe tools\build_staff.py --id clean01
.\.venv\Scripts\python.exe tools\check_staff.py --id clean01
.\.venv\Scripts\python.exe tools\build_page.py --id clean01
.\.venv\Scripts\python.exe tools\check_html.py --id clean01
.\.venv\Scripts\python.exe tools\browser_smoke.py

# 历史开发工具（页面校对已取消；仅在已有 diff 时给开发者用）
.\.venv\Scripts\python.exe tools\apply_edits.py --id clean01 --edits 50_user_edits.json --dry-run
.\.venv\Scripts\python.exe tools\apply_edits.py --id clean01 --edits 50_user_edits.json
```

`browser_smoke.py` 使用本机已装的 Chrome（Playwright 的 `channel="chrome"`），不需要下载浏览器。
旧的 P5 测试 diff 在 `logs/p5/p5_smoke_user_edits.json`；最终交付一直是 rev0，页面校对现已取消。

2026-12-19 全曲版（弱起修复前）：`build_structure.py` 会把拍网格延长到音频末尾（+13 个推断拍，328 拍/82 小节）；
`build_score.py` 使用 32 分（60 tick）网格，避免 1/16 网格下的 5 个同音冲突；`build_staff.py` 会补
makeNotation 丢掉的末尾空小节。roll 由 `apply_edits.rebuild_score_derivatives()` 的共享逻辑从新 score 重建。
旧 59.3 s 全套在 `logs/p5/archive_before_full_audio/clean01/`。

2026-12-19 大钢琴：`build_page.py` 把 `assets/piano/salamander/` 的30个 MP3 以 base64 注入
`__PIANO_SAMPLES_JSON__`，采样 payload 计入 buildId；当时 `check_html.py` 90项、`browser_smoke.py` 131/131。
原曲 `<audio>` 已撤；采样解码失败才回退合成（页面状态 `pianoState=synth`）。
弱起：`build_structure.py` 补 `pickupBeats=1`（0.12–0.84s），`build_score.py` 写 `pickupTicks=480`/`totalTicks=157920`/
`measureCount=83`，`build_staff.py` 第一小节写 1/4 后再写4/4；`check_score.py` 17项；`check_staff.py` 10项。

2026-12-19 卷帘改下落式：`drawRoll()` 横轴按88键几何定位、纵轴上方未来/下方现在，方块下缘在 `t=n.on` 到
`hitY`（`#roll` 底部）时变黄，琴键就接在 `#roll` 下面（`#keysWrap` 并入 `#rollView`）；同一个几何函数
`keyGeometry/keyCenter/keyWidth` 给卷帘方块和琴键共用，所以落点对得上。`drawKeys()` 只画当前时间对应的活动键。
Staff/Jianpu：`scoreTickAtTime()` + `scoreMeasureIndex()` 得到当前小节；`updateScoreCursor()` 每帧调用，
staff 给当前 `g.measure` 金色框+小节内纵向指针，jianpu 给 `.jp-measure.current` + `.jp-group.current`；
两视图各自在 `overflow:auto; max-height:72vh` 的宿主内跟随当前小节，有 `#staffNow`/`#jianpuNow` 标签。
`data-roll-direction="falling"` 在 drawRoll 成功时写入。当时 `browser_smoke.py` 131/131。

2026-12-19 晚微调：滚向下方的图例 DOM/CSS（“待弹音符 / 正在响”）删除；待弹方块按琴键分色，
白键用原淡青 `rgba(90,222,198,α)`、黑键用深青 `rgba(24,120,115,.95)`，正在响仍金黄。
按用户要求取消页面校对：移除标签、verifyView、编辑器 JS/CSS；`?view=verify` 回退 roll；diag 页面标识改为
`v2 三视图 · 下落卷帘`、`stage` 同步；`check_score`17 / `check_staff`10 / `check_html`84 / `browser_smoke`100/100。

2026-12-19 时值对比与采用 C：试验脚本从 `20_perf_primary.json` + `60_quantize_map.json` 生成
`61_roll_raw.json`（B）和 `61_roll_pedal.json`（C）。C 的规则：key-up时踏板仍踩着→延到抬踏板；
同音再次起奏→前一音截到新起音；合并踏板区间。用户选定 C 后，正式 `60_roll.json` = C，原 A 量化
roll 保存为 `60_roll_quantized_A.json`；A/B/C 三个试听 HTML 与重建脚本现在指向
`logs/p5/duration_variants_archive/`，不再写 dist/docs。`check_duration_variants.py` 更新为 35/35，
验证正式页嵌入 C、官方 hash、归档 A/B/C 和试验统计。使用记录：`docs/时长对比试用.md`。

2026-12-19 新增 MIDI 输出：`export_midi.py` 从 score code 生成 `44_score_export.mid`；`build_page.py`
把它的 base64 注入 `<script id="midi-data">`，页面顶部 `#midiBtn` 点击后下载 `One-night_clean01_score.mid`；
同时把 MIDI 写到 `dist/跟弹学习页_v2.mid` 与 `docs/跟弹学习页_v2.mid`。这是**谱面 MIDI**（固定♩=83.33、
弱起1/4后4/4、约236.89s），不是 C 的卷帘演奏时长。`check_html.py` 现在96项，browser_smoke105/105
（新增实际 download 的文件/字节检查），`check_midi_export.py`21/21；说明见 `docs/MIDI导出说明.md`。

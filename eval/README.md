# eval · 评测与金标

P1 小标尺已就绪（2026-12-18 冻结，在任何模型预测之前）。执行主线见 `流程/计划/00_总览与执行顺序.md`。

## 当前小标尺（3 段，均来自 MAESTRO v3.0.0，CC BY-NC-SA 4.0）

| id | split | 曲目 | 音频 | 金标 |
|---|---|---|---|---|
| `maestro_val_liszt_a` | dev | Liszt, Transcendental Etude No. 1 “Preludio” | 46.160 s | 629 notes（MIDI） |
| `maestro_val_liszt_b` | dev | Liszt, Transcendental Etude No. 1 “Prelude” | 55.253 s | 636 notes（MIDI） |
| `maestro_test_scarlatti` | test | Scarlatti, Sonata K. 525 | 前 60.000 s | 795 notes（JSON，按 60s 裁口） |
| `clean01` | exploratory | 加賀谷玲《One night》 | 251.565 s（2026-12-19 改回完整音频；旧 59.3 s 在 logs/p5/archive_before_full_audio/） | **无 gold**，不计入 P1 标尺 |

- `gold_manifest.json`：每条音频、金标、split、许可、预测路径
- `splits.json`：`frozen: true`。dev 调参；**test 只在验收时跑**
- `maestro_selection.json`：MAESTRO 来源、许可、原始文件名、哈希
- 口径与容差在项目根目录 `kpi.yaml`；P2 已有第一份真实 baseline（见下），阈值仍未定

## 文件

- `gold/`：表演层金标（MIDI / 音符 JSON）；**还没有记谱层 gold**（P3 初版的输入/输出是 clean01，而它没有 gold）
- `report.json`、`report.csv`：`tools/eval.py` 的 dev 报告副本（另有 `report_dev.*`、`report_test.*`）
- `gold_manifest.json`、`splits.json`、`maestro_selection.json`

## 三条规则

1. **dev 可以调参，test 只用于验收**；不要用 test 挑阈值。
2. 公开数据按各自许可使用：MAESTRO 是 CC BY-NC-SA 4.0，**只本地评测，不上传音频/金标到仓库**。
3. 没有 test 结果就不对外报「准确率」；文献数字不是我们的成绩。

评测命令：`.\.venv\Scripts\python.exe tools\eval.py --self-test`（已 PASS）、`--split dev` / `--split test`。
P1 首个试验口径：**不对踏板做 offset 扩展**，直接使用 MAESTRO MIDI 的 note-on/note-off。

## 第一份真实 baseline（2026-12-18，Transkun 2.0.1 默认权重，CPU）

| split | 段数 | onset F1 | onset+offset F1 | 备注 |
|---|---:|---:|---:|---|
| dev | 2 | 0.9828（P 0.9967 / R 0.9692） | 0.7887（P 0.8001 / R 0.7777） | 两段 Liszt |
| test | 1 | 0.9873（P 1.0000 / R 0.9748） | 0.9363（P 0.9484 / R 0.9245） | Scarlatti K.525 前60s |

- 报告：`report_dev.json/.csv`、`report_test.json/.csv`；`report.json/.csv` 是 dev 的副本
- 样本很少（dev 2 段、test 1 段），**不能当通用准确率**；test 不要用于调参。
- 未做踏板 offset 扩展；与论文数字不是同一条件，不能直接对比。
- 明细（逐段）：dev 的 a 0.9880 / 0.7486，b 0.9776 / 0.8288。

## P3 记谱初版（没有记谱分数）

- `clean01` 没有记谱 gold，因此**没有准确率可以报**；不能把工具对账 PASS 当成准确率。
- P3 的检查是结构/谱码/MIDI/HTML 的对账：`tools/check_score.py`、`tools/check_staff.py`、
  `tools/check_html.py`、`tools/browser_smoke.py`；结果见 `logs/p3/`。
- 公开标尺的记谱层 gold 还没有；如果以后要做记谱评测，需要先补 gold 和记谱口径。

## v1.9.3 新增：可再分发公版合成钢琴基准（2026-12-25）

- `piano_benchmark_v1/`：3首Mutopia Public Domain MIDI（BWV Anh.118/120/121）用随包CC-BY Salamander根音本地合成干净独奏FLAC，539音；逐音gold含pitch/onset/offset/velocity/hand（upper=R/lower=L版本轨）+ tempo/3:4/beat/downbeat/key。dev={118,120}，test={121}，冻结说明见`piano_benchmark_v1/README.md`。可随源码/便携分发，非真人录音。
- 指标工具`tools/piano_benchmark.py`：mir_eval onset和onset+offset（沿用本目录口径）＋手别acc/per-handPRF@onset匹配音＋tempo误差/beat/downbeat F1@70ms/拍号/调性/最终量化notation onset F1。runner：`tools/run_piano_benchmark.py`；数据构建：`tools/build_piano_benchmark_data.py`；完整性：`tools/piano_benchmark_test.py`。
- 初基线报告：`logs/web/PIANO_BENCHMARK_V193_REPORT.md`、`logs/web/piano_benchmark_v193.json`、`logs/web/piano_benchmark_v193_overall.json`。真实MAESTRO原基线（本目录report*.json）仍只本地、未上传音频；今日复核数字相同。两组不可混算，均非通用准确率；当前3首仅小样本，不设阈值。
- 本轮基准发现：拍点/tempo强但小节拍号/强拍弱（downbeatF1 .45，拍号1/3）；offset F1 .791显著低于onset .995；手别合成版本参考acc .9669（非真手别 gold）；无记谱语义金标。不要用test调参。

## v1.9.4 量化复评（2026-12-25）

- `logs/web/piano_benchmark_v194.json/.md`：用新自适应60/80tick量化器重算同3首已有raw预测。raw的onset/offset/hand/beat指标不变；BWV121源LilyPond真有2处三连音，新检测找到，三连音匹配音onset MAE旧60tick16.376ms→新7.521ms；118/120无误检三连音。
- 新`notation.onset_measured_excluding_grace`配对口径：grace是装饰音建议，不保留实测onset；全事件notation F1 .9951→.9808不能当实测节奏退化，paired measured-only .9950。别把旧v193报告覆盖，两版并存；v1.9.4也保留legacy 60tick比较与候选计数。细则`logs/web/QUANTIZATION_V194_REPORT.md`。

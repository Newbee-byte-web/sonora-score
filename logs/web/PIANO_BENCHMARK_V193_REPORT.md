# 钢琴转谱基准与关键指标（v1.9.3 / API 0.12.3，2026-12-25）

## 结论先说

这次没有继续改模型或增加权重，而是把“有没有变好”做成可重复的数字。

1. **已有真实录音基准**：项目原先的 3 段 MAESTRO（2 dev + 1 test）继续使用。今天重跑 `tools/eval.py`，raw 预测结果与 P1 冻结基线完全一致：onset F1 dev **0.9828** / test **0.9873**；但 onset+offset F1 只有 **0.7887 / 0.9363**。
2. **新增可再分发的公版合成基准**：3 首 Mutopia 公版钢琴 MIDI，用随包 Salamander 根音合成干净独奏，共 **539 音**（225/165/149）；金标含逐音 pitch/onset/offset/velocity/**hand L/R**、tempo/拍号/拍点/小节头/调性。它补上了旧 MAESTRO 基准没有的手别、节拍、调性、记谱层起音金标；但它是**合成数据、不是真人录音，不能当通用准确率**。
3. 当前流水线首次三项基线（宏平均）：onset F1 **0.9951**，onset+offset F1 **0.7909**，手别准确率 **0.9669**（微平均 522/539=**0.9685**），tempo 相对误差 **0.703%**，beat F1 **0.9557**，downbeat F1 **0.4500**，拍号精确命中 **1/3**，调性 **3/3**，notation onset F1 **0.9951**。
4. **最明确的两个短板**：① **小节拍号/强拍相位推断**（拍点本身很准，但两首 dev 把 3/4 猜成 2/4、4/4，强拍 F1 仅 0.45）；② **音符结束/时值/踏板**（offset 指标明显低于 onset）。这两项比继续提高已近天花板的干净合成 onset 更值得做。
5. **运行稳定性观察**：test clip `mutopia_bwv_anh121` 首次 Beat This! 阶段卡住到 30 分钟超时；手动单独重试成功，之后完整重跑成功（最终 runtime 80.52s）。指标来自成功重跑；这个偶发卡住应另开问题跟踪，不能用平均 runtime 藏起来。

## 一、基准数据

### A. 旧有真实录音性能基准（不可再分发，仅本地）

来源：`eval/gold_manifest.json`，MAESTRO v3.0.0，CC BY-NC-SA 4.0，只本地评测、不上传音频/金标。它是 **performance-note gold**（MAESTRO MIDI），**没有**手别、拍号/节拍或记谱层金标。

| id | split | 曲目 | 44–60s | 参考音符 | onset F1 | onset+offset F1 |
|---|---|---|---:|---:|---:|---:|
| maestro_val_liszt_a | dev | Liszt, Transcendental Etude No.1 “Preludio” | 46.16s | 629 | 0.9880 | 0.7486 |
| maestro_val_liszt_b | dev | Liszt, Transcendental Etude No.1 “Prelude” | 55.25s | 636 | 0.9776 | 0.8288 |
| maestro_test_scarlatti | test | Scarlatti, Sonata K.525（前60s） | 60.00s | 795 | 0.9873 | 0.9363 |

分 split 宏平均（`tools/eval.py` 原口径）：dev onset P/R/F1 **0.9967/0.9692/0.9828**，onset+offset **0.8001/0.7777/0.7887**；test onset **1.0000/0.9748/0.9873**，onset+offset **0.9484/0.9245/0.9363**。样本仅3段，不是通用准确率；test 不要拿来调参。

### B. 新增 Sonora Piano Benchmark v1（可再分发）

路径 `eval/piano_benchmark_v1/`，约3.5MiB，全部本地生成：只取 `web/assets/public-scores/` 已有的3首 Mutopia **Public Domain** MIDI；用随包 **Salamander Grand Piano V2（CC BY 3.0）** 根音本地合成为44.1kHz PCM16 FLAC；不是原录音，也不含新版权素材。

| id | split | 曲目 | 时长 | 音符（L/R） | MIDI tempo | 拍号 / 调性参考 |
|---|---|---|---:|---:|---:|---|
| mutopia_bwv_anh118 | dev | Minuet in B-flat major, BWV Anh.118 | 78.00s | 225（123/102） | 60 | 3/4 / B-flat major |
| mutopia_bwv_anh120 | dev | Minuet in A minor, BWV Anh.120 | 63.75s | 165（81/84） | 80 | 3/4 / A minor |
| mutopia_bwv_anh121 | test | Minuet in C minor, BWV Anh.121 | 40.00s | 149（69/80） | 108 | 3/4 / C minor |

- 逐音金标：`notes[{pitch,onset_s,offset_s,velocity,hand}]`。手别参考来自 Mutopia 源 MIDI 的 **upper轨=右 / lower轨=左（版本分轨标签）**，不是原演奏者实测手别，也不是 Sonora 预测。
- `gold`还含 `beats/downbeats/tempo_bpm/timeSignature/key`；由源 MIDI tick 精确换算。
- **冻结**：2026-12-25 划为 dev2首（118/120）与 test1首（121）；只调 dev，test 留验收，本轮是首次统一记录。合成条件：常数速度、无踏板、无rubato、无噪声、无真人再演奏。
- 清单与哈希：`eval/piano_benchmark_v1/manifest.json`；说明：`eval/piano_benchmark_v1/README.md`；预测独立存 `曲目/test_pianobench_v193_<id>/`，不改用户主库或 clean01。

## 二、关键指标定义

| 指标 | 定义 | 不能误读成 |
|---|---|---|
| onset P/R/F1 | 同音高(±50 cents，整数MIDI必须同音)+`abs(onset误差)≤50ms`，offset不计；`mir_eval.transcription.match_notes` **一对一最大匹配** | 不是最终谱面语义准确率 |
| onset+offset F1 | 再加 `abs(offset误差)≤max(50ms,20%参考时值)` | 不是踏板/时值完全正确 |
| 手别准确率 | 仅在 onset 一对一匹配上的音比较 `pred L/R == reference upper/lower`；另报L/R的P/R/F1与覆盖率 | 漏音不计手别分母；必须配合note recall看；不是真人演奏者真值 |
| tempo相对误差 / beat F1 / downbeat F1 | BPM相对误差；预测`41_structure.beatTimes/downbeats`与参考恒定拍点/小节头做绝对±70ms一对一匹配 | 合成曲恒定速度，不能代表rubato/现场真人 |
| time signature / key match | 字符串精确命中；B- major与B-flat major做同音名归一 | 仅3首的分类命中，不是通用调性模型准确率 |
| notation onset F1 | 取最终 `60_score_code` 其 onset 经预测`beatTimes`换回秒，与参考MIDI onset±50ms/同音高一对一匹配 | 不是MusicXML正确率；没有和弦/调号/时值语义金标 |

## 三、v1.9.3 基线结果（新公版合成基准，当前流水线）

| clip | split | 参考/预测音符 | onset F1 | onset+offset F1 | 手别正确/可评 | 手别acc | tempo误差 | beat F1 | downbeat F1 | 预测拍号 | 预测调性 | notation onset F1 | runtime |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---:|---:|
| mutopia_bwv_anh118 | dev | 225/226 | 0.9978 | 0.9091 | 221/225 | 0.9822 | 0.000% | 0.9937 | 0.4179 | 2/4 ✗ | B- major ✓ | 0.9978 | 72.47s |
| mutopia_bwv_anh120 | dev | 165/168 | 0.9910 | 0.7748 | 156/165 | 0.9455 | 1.312% | 0.9765 | 0.2800 | 4/4 ✗ | A minor ✓ | 0.9910 | 28.39s |
| mutopia_bwv_anh121 | test | 149/150 | 0.9967 | 0.6890 | 145/149 | 0.9732 | 0.796% | 0.8971 | 0.6522 | 3/4 ✓ | C minor ✓ | 0.9967 | 80.52s |
| **宏平均（3）** | | | **0.9951** | **0.7909** | **522/539=0.9685** | **0.9669** | **0.703%** | **0.9557** | **0.4500** | **1/3** | **3/3** | **0.9951** | **60.46s** |

注：手别acc为每clip宏平均；`522/539`为微平均。逐clip手别预测L/R计数：118 125/101（参考123/102），120 72/96（参考81/84），121 73/77（参考69/80）。所有预测均带手别（coverage100%）；手别准确率只覆盖匹配上的音符，漏音会降低 recall。

### 这次基线直接暴露的迭代顺序

1. **先修小节/拍号与强拍相位**（最高优先）：beat F1均值0.956、tempo误差<1.4%，说明拍点能跟；但118→2/4、120→4/4，只有121命中3/4；downbeat F1仅0.450。谱面即使起音准，小节会被分错，影响五线谱/简谱和小节编号。下一轮应做拍号候选（3/4、4/4、6/8…）+强拍模式/终止式证据，不先急着抬 onset。
2. **再修 offset/时值/踏板**：合成onset+offset F1比onset低约20个百分点（0.791 vs0.995），MAESTRO dev也类似（0.789 vs0.983）。下一步看 release/踏板延续、重合音、最短时值/量化时值，不要只优化 note on。
3. **手别**：在当前3首、干净合成、版本分轨参考上宏平均0.9669，是可用起点；但120把左手判少（72 vs81）且Rprecision/F1低，说明音区/跨度权重在右手偏多织体上会偏。下一步用dev看错误对，不要拿test调参；真人手别 gold仍需补。
4. **三连音/装饰音暂不是当前第一瓶颈**：这份简单常数速度基准上，最终量化后的notation onset F1仍0.995，没看到起音丢失。但样本没有三连音/装饰音/自由速度，所以这不是它们“没问题”的证据，只是排在拍号/offset之后。
5. **稳定性**：记录一次Beat This!卡死30分钟超时并重试成功的经历；后续可为推理子进程做短周期健康检查/自动重试，但本轮不把它当准确率结果，也不把它静默删掉。

## 四、可复现工具与本轮验收

- `tools/build_piano_benchmark_data.py`：仅从公版源MIDI/随包根音生成 FLAC与前缀金标、声明哈希；`--force`可重建。
- `tools/run_piano_benchmark.py`：当前流水线在3首基准运行，输出独立`test_` id目录。
- `tools/piano_benchmark.py`：复用 `tools/eval.py`（mir_eval）算onset/offset，并新增手别、tempo/beat/downbeat/meter/key、notation onset；写JSON/Markdown；`--self-test` **7/7 PASS**（包括70ms节拍容差边界、手别标签、B-flat归一）。
- `tools/piano_benchmark_test.py` **34/34 PASS**：manifest/音频/gold哈希、split冻结、音符数和手别计数、范围、时间单调、拍点/强拍、基线含三clip与全手别覆盖率。
- 原`tools/eval.py --self-test` PASS；2026-12-25重跑现有MAESTRO dev/test数字与旧报告一致（`logs/web/v193_eval_dev_current.json`, `v193_eval_test_current.json`）。
- 基准数据/CLI/报告文件清单见`logs/web/piano_benchmark_v193_overall.json`。基线数值是初始参照，不设“通过线”；3首干净合成曲不足以定产品准确率保证或模型更换。

## 五、限制（写报告/对外时请带着）

- 合成基准只有3首短小步舞曲、3/4、干净、无踏板/rubato/噪声/快速大跳，不能代表真实钢琴/房间/麦克风/演奏者；同套Salamander音色对模型可能存在易化偏差。
- 手别金标是Mutopia版本upper/lower轨标签，不是原演奏者现场真手别；且只测能匹配上的音符。
- 没有语义记谱金标（正确小节线、谱号、调号、和弦、指法）；notation onset只验证起音映射回原音，不验证谱面语义完全正确。
- 现有MAESTRO基准不随包分发，只本地评测；其3首没有手别/节拍金标，本次只复核原性能指标。
- 平均runtime是成功重跑三次的值，不包含那次偶发BeatThis超时；test clip只有1首，不提“统计显著”或置信区间。

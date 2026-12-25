# Sonora Piano Benchmark v1（2026-12-25）

**目的**：给 v1.9.2 钢琴转谱流水线一个可重复、可再分发、不靠近似指标的初始标尺。它测的是“同一组公版曲谱、同一台合成器、固定常数速度”下的**音高/起止、左右手、节拍和记谱量化**；**不能代表任意真人录音的准确率**，也不能当成原演奏者手别真值。

## 数据从哪来

3 首原曲均为 Mutopia Project 的 **Public Domain** 乐谱，源 MIDI/LilyPond/PDF 已在 `web/assets/public-scores/`，来源页与原始哈希见 `SOURCES.json`。`tools/build_piano_benchmark_data.py` 只读取这些源 MIDI 的 `upper`「右手」/`lower`「左手」轨的音符、时值、力度、tempo、拍号合成干净独奏 FLAC；音色复用随项目分发的 Salamander Grand Piano V2 根音（Alexander Holm，CC BY 3.0），不是原曲录音，也没有新增权重/版权素材。

| id | split | 曲目 | 源 MIDI | 时长 | 音符 | 参考 L / R | tempo / 拍 / 调 |
|---|---|---|---:|---:|---:|---|---|
| `mutopia_bwv_anh118` | dev | Minuet in B-flat major (BWV Anh.118) | Mutopia id1014 | 78.00s | 225 | 123 / 102 | 60 BPM / 3:4 / B-flat major |
| `mutopia_bwv_anh120` | dev | Minuet in A minor (BWV Anh.120) | Mutopia id1612 | 63.75s | 165 | 81 / 84 | 80 BPM / 3:4 / A minor |
| `mutopia_bwv_anh121` | test | Minuet in C minor (BWV Anh.121) | Mutopia id1613 | 40.00s | 149 | 69 / 80 | 108 BPM / 3:4 / C minor |

`Bach` 归属沿用 Mutopia 来源；三首 BWV Anh. 作者存在争议，数据集只把它当作 Mutopia 公版乐谱来源，不主张作品作者身份。

**冻结约定**：`dev`={118,120} 用于看错误/调参，`test`={121} 只在验收报告一次；这份基线三首全部跑了，仅作冻结时第一次记录，后续若调算法不要用 test 反复挑参数。合成时使用明文常数速度、无踏板、无rubato、无噪声，也没有重新演奏。

## 文件

- `manifest.json`：split、来源、时长、每项的 FLAC/金标/SHA256。
- `audio/*.flac`：三首用 Salamander 根音本地合成的 PCM16/44.1kHz 单声道（合计约3.5MiB）。
- `gold/*_gold.json`：从原 MIDI ticks 精确换算的 `notes[{pitch,onset_s,offset_s,velocity,hand}]`，以及 `tempo_bpm/timeSignature/beatInterval_s/beats/downbeats/key/handCounts`。手别来自工整的 upper/lower **版本分轨标签**；这不等价于真正钢琴家的左右手分配，也不是模型猜的。
- `tools/build_piano_benchmark_data.py --force`：重建（数据自带的哈希与 manifest一致，通常不用重建）。
- `tools/run_piano_benchmark.py`：当前源流水线（Transkun → Beat This! → 结构/量化/手别/跟弹页）在基准上运行，预测落在 `曲目/test_pianobench_v193_<id>/`。
- `tools/piano_benchmark.py`：读预测计算指标并写 JSON/Markdown。
- `logs/web/piano_benchmark_v193.json` / `.md`：v1.9.3 冻结基线（三者为本轮真实预测）。

## 指标口径（务必照抄时带限定）

1. **onset P/R/F1**：同音高（±50 cents，整数MIDI必须同音），`|onset_pred-onset_ref|≤50 ms`，忽略offset；`mir_eval.transcription.match_notes` 一对一最大匹配，**不是 greedy**。
2. **onset+offset P/R/F1**：onset同上，且 `|offset_pred-offset_ref|≤max(50 ms, 20%参考时值)`。
3. **hand accuracy**：仅在一个onset一对一匹配上计算 `predicted L/R == gold upper/lower`；同时报告每手precision/recall/F1、预测手别覆盖率、基准L/R计数。模型漏掉的音不计入手别正确率分母，因此**必须和note recall一起看**。
4. **tempo relative error**：`|predicted_bpm-reference_bpm| / reference_bpm`。**beat F1/downbeat F1**：predicted `41_structure.json` 的 `beatTimes/downbeats` 与参考恒定节拍/小节头做绝对±70ms一对一匹配。**time signature / key match**为字符串精确匹配；它们是小样本分类命中率，不是可靠通用分类准确率。
5. **notation onset F1（v1.9.4起另有measured-only配对口径）**：取最终 `60_score_code.json` 的音符起音（由预测 `beatTimes` 经 `tick_to_seconds` 换回秒）与参考MIDI onset按±50ms/同音高匹配。它测的是“固定量化网格 + 拍速估计”进入谱面后丢了多少起音；不是MusicXML/小节正确率，也没有真实记谱金标。**v1.9.4起**被算法标为grace的候选写成无时值装饰音，其执行起音不再等于谱面起音，因此另报`notation.onset_measured_excluding_grace`：从预测去掉grace行，并成对去掉其最近同音高源参考音后，剩余实测音匹配。报告两者；不要把全事件下降误读为实测节奏退化。

**为什么另存 v1.9.3 新基准**：P1 已有三项真实MAESTRO性能基准（`eval/gold_manifest.json`、`eval/report*`：2 dev + 1 test，只标performance音高/起止），maestro音频受CC BY-NC-SA限制只可本地评测不可随包上传；它没有手别和记谱层金标。本组是**可再分发的补充基准**，不要把两组数字混在一起，也不能互相替代。v1.9.3报告保留MAESTRO原有onset/onset+offset数值作为真实录音性能对照。

## 局限

- 合成且只有3首短小步舞曲、3/4、弱和弦/少快速八度跳跃，样本小、无rubato/踏板/噪声；**门槛不是通用准确率**。
- 音色与随包试听同一套Salamander根音，存在模型/合成熟悉度偏差；不能推断真实钢琴/录音设备/房间表现。
- 手别gold是版本分轨（upper/lower）而非原演奏者实测；参考速度是MIDI恒定BPM而非真人速度。
- 这一版**没有记谱层金标（正确的小节/调号/和弦/指法）**；“notation onset F1”只验起音对回原音，不验证谱面语义全对；也不把此分数称为“扒谱准确率”。

## 复现

```powershell
$env:PYTHONUTF8='1'
$env:TORCH_HOME='E:\音乐\跟弹学习页_v2\logs\web\v181_torch_home'
.\.venv\Scripts\python.exe tools\run_piano_benchmark.py
.\.venv\Scripts\python.exe tools\piano_benchmark.py --split all --out logs\web\piano_benchmark_v193.json
.\.venv\Scripts\python.exe tools\piano_benchmark.py --self-test
.\.venv\Scripts\python.exe tools\eval.py --self-test
```

基准只读、不改用户主库；预测使用 `test_...` id独立放 `曲目/`（不入便携包）。

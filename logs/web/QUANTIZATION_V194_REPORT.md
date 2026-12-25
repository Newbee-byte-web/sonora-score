# v1.9.4 钢琴三连音／装饰音量化升级验收报告（API 0.12.4，2026-12-25）

## 做了什么

用户要求“继续三连音/装饰音量子化升级”。按固定规则为默认小更新 **v1.9.3 → v1.9.4 / API 0.12.3 → 0.12.4**，**无新模型、无新权重、无新依赖**；吉他分支保持原策略。

### 1. 三连音：自适应 60 / 80 tick 网格

新 `tools/quantize_piano.py`，版本 `piano-adaptive-triplet-grace-v194`。

- 旧行为保留：60 tick=PPQ480下的1/32音符二进制网格；无三连音证据的拍仍一模一样。
- 三连音候选：80 tick=十六分三连音单位。覆盖八分三连音（160 tick）与十六分三连音（80 tick）；写入tick仍规范对齐0,80,160,…
- **逐拍判断，不做全曲升级**：普通四分/八分（480/240）本来也是80倍数，若允许“整曲更像80”会误把直拍标三连音、还会挡住装饰音检测。因此每拍看自己的起音：
  - 至少3个不同三连音位置；
  - 计算去掉一个小共同相位漂移后的最近网格RMSE，只用来作判断，写入仍用规范网格；最多±24 tick（≈±25–50ms，取决于BPM/拍位，此处按tick计）；
  - 三连音RMSE < 0.70 × 二进制RMSE，且绝对改善≥6 tick；
  - 靠近拍边界但提前≤30 tick的起音归下一拍（Beat This偶尔在起音后才报拍点，避免把快音符分错拍）。
- 按拍记录 `gridKind: binary/triplet`、`gridStepTicks`、`durationGridStepTicks`；`quantization.tripletDetection`留下每拍`nOnsets,binaryRmse,tripletRmse,distinctTripletPositions,fitPhase*`与`selectedBeats`。不靠音高/手别猜节奏。
- `tripletBeatCount`、`tripletOnsetCount`（统计落在三连音拍且最终tick/时长不受旧60网格完整表达的onset）、`tripletGridNoteCount`均入score/qmap/result/report/export log。计数只是量化审计，不是音乐学上“每个音一定是原谱连音成分”的承诺。

### 2. 时值整理

- 非装饰音：时长从量化后onset起，在所选网格上取最近正整数步；二进制仍最少60、三连音最少80tick；`durationRefinement`保留与旧独立偏移snap的before/after诊断。
- **三连音里的长音不强行写成怪连音**：在80tick拍上原始时长>320tick的持续bass/chord tone仍用二进制60tick量化时长（-onset仍在该拍），避免7/6拍→MusicXML 12:7等奇怪tuplet；记录`durationGridStepTicks:60`。
- **短连音尾音封口**：Transkun会给快速连音留下重叠尾音；对三连音拍上原始时长≤320tick、音高相距≤12半音的旋律音，若其量化结束时刻跨过下一邻近音的onset，封到下一onset（长音/同时和弦/远离声部不动）。记录`tripletDurationsCappedToNearbyOnset`。这样受控真实音频中12:7异常连音消失（true triplet tuplets保留）。

### 3. 装饰音候选（短倚音/装饰性引子）

保守启发式，**不是原谱记号的实测真值**：

- 候选原始时值>0且≤106 tick（约0.22拍）；
- 从候选onset到主音onset≤174 tick（约0.36拍）；
- 主音时值≥max(2.2×候选时值,216 tick)，与候选音高差≤7半音；
- 候选release到主音onset的差≤86 tick（约0.18拍；可稍重叠/短暂离键）；
- 仅对未被判三连音的拍启用（防止三连音最后一个短音被误当倚音——此问题在真实模型探针中发现并修了）；
- 单/连续grace归到一个主音：每群共享一条≤40 tick的短演奏槽，顺序在roll/MIDI中保留，最后一槽恰好结束在主音onset；不改变主音拍位或手别算法输入（手别会覆盖所有24音）。

写入位置：

- `quantization.ornaments[eventId]` / `score_code.ornaments`：`kind:"grace", principalEventId, principalSourceIndex, playbackSlotTicks`。
- `build_staff.py`把这些行设成music21 `duration.GraceDuration()` → MusicXML实际 `<grace slash="yes"/>`；三连音音符的1/3、1/6等时值由music21自动生成 `<time-modification>` 与 tuplet 起止标记。
- `transcribe_job`的60_roll_quantized_A/61_roll_raw/61_roll_pedal/60_roll沿eventId保留`ornament`；`build_page`嵌入同一score并写export log计数；result与report有quantization摘要。
- `app.js`转谱报告在triplet/grace计数>0时显示“节奏量化：识别三连音 N 音 · 装饰音候选 M 个”的提示，并明确是建议非真值。
- `apply_edits.py`保留ornament并验证60/80tick/grace槽；`check_staff.py`改精确分数舍入（避免1/3链浮点误差）、grace按零时值核对；`check_score.py`仍核对code与MIDI。

## 验收证据

### 1. 确定性行级单元测试：`tools/quantize_piano_test.py` **19/19**

- 直16分（0,120,240,360…）全部保留旧二进制，**不被改标三连音**；
- 单拍三连音（0/160/320）准确选80tick，起止0/160/320/480原样；相邻直拍仍60；连续两拍三连音逐拍处理、不全曲升级；
- 单/双grace紧邻更长近主音→标记并给前后槽，槽不重叠、末槽结束于主音；普通快速短音run、16分型短音、远音高短音不强行叫grace；空输入不造音。

### 2. 受控结构集成：`tools/quantize_piano_integration_test.py` **14/14**

固定`曲目/test_quant_v194_fixture`（24音、4/4、120BPM、2小节；不是Transkun结果）：

| 项目 | 结果 |
|---|---|
| 识别三连音拍 | `[0,1,6]`（3拍）：八分三连音2组、十六分三连音1组 |
| 非二进制三连音onset / 落在三连音网格的总音符 | 12 / 14（另2个是拍点上的普通bass） |
| 关键tick | 0,160,320,480,560,640,720,800,880…；时值160/80未变60格 |
| grace | 1个（n0015，音高71→主音n0016 音高72；in-tick 2000–2040，主音2040） |
| 量化时长误差（vs原始） | 平均 **13.913 → 0.0 tick**（旧独立snap→自适应onset+时长） |
| 编码/导出 | 24行5列；42/43/44 MIDI均24音；44实际note-on第0,160,320,480,560…tick；MusicXML `<grace slash="yes">` 1个、`<actual-notes>3`及tuplet标记存在；SVG页可渲染 |
| 对账/编辑 | check_score PASS、check_staff PASS、apply_edits.validate_events通过 |
| 页面 | 单文件页嵌入score/roll/stamp；真实Chrome卷帘/五线谱无JS错；实际看到3连音括号和倚音；`logs/web/v194_quant_fixture_roll.png`/`_staff.png` |

另 `web/quant_v194_browser_test.py` **6/6**：1440 Chrome，body ready、full hand map仍解锁（24音全L/R），卷帘/五线谱可切换，staff SVG含`class="tuplet"`组，无失败请求/JS错。

### 3. 真实音频模型探针（同一套Transkun → Beat This! → 量化 → 谱面/页面，不是手工喂量化器）

由上述24音fixture本地Salamander根音合成4.0s FLAC（`logs/web/v194_triplet_grace_probe.flac`，92KB），走完整 `transcribe_job.transcribe_new_audio`：

- Transkun返回 **24音**（原24音全部找回）；
- Beat This!/结构仍把拍号估计成2/4（与既有基准拍号弱点一致，本轮没有改拍号估计），拍点相位也有小漂移；新量化器容忍相位后仍识别 **3个三连音拍组、12个非二进制三连音onset、1个grace候选**；
- 7个短连音尾音被封到下一邻近onset，之后MusicXML超常规 `actual-notes=12` 计数 **0**，`actual-notes=3`=16；check_staff/check_score均PASS；
- 量化时长vs模型raw误差为 **22.334→29.321 tick**，较旧binary的“长度误差”在本探针变大：这是刻意封短Transkun拖尾、让连音/谱面干净的可读性取舍，**不是**可声称的时长精度改善；raw performance onset/offset/hand指标未被改。 
- 实拍页面`logs/web/v194_real_audio_probe_roll.png`、`..._staff.png`：真实模型条目也显示三连音括号/短倚音，无JS错，24音手别完整（L5/R19）。

**结论边界**：受控理想行精确证明新量化规则；合成4s真实模型探针证明模型输出经过新链路时也能触发三连音/grace并成功出谱；它**不是**真人录音质量基准，也不是“所有真人三连音都识别正确”的承诺。

### 4. 旧基准复评（`logs/web/piano_benchmark_v194.json/.md`，v1.9.3基线仍保留）

用最终v1.9.4对3首公版合成基准的已有raw预测重新量化（未改模型/权重/raw）：

| 指标 | v1.9.3基线 | v1.9.4复评 |
|---|---:|---:|
| NOTE onset F1 / onset+offset F1 | 0.9951 / 0.7909 | 0.9951 / 0.7909（raw不变） |
| beat F1 / downbeat F1 / tempo误差 | .9557 / .4500 / .703% | 相同（未改Beat This/结构） |
| 手别acc | .9669 | .9669（raw手别未受影响） |
| 三连音检测 | 无（旧版不支持） | 118=0拍；120=0拍；**121=2拍**（源LilyPond `\times 2/3` 两处真实三连音） |
| grace候选 | 无 | 118=7，120=4，121=0；共11 |
| notation全事件onset F1 | .9951 | **.9808** |
| notation paired measured-only onset F1 | — | **.9950**（旧口径.9951基本持平） |
| BWV121 三连音网格音onset MAE | 16.376 ms（同对音旧60tick） | **7.521 ms**（8个匹配音） |
| BWV121 全实测onset MAE | 9.958 ms（旧60tick） | 9.483 ms |

- **为什么全事件notation下降**：11个音被判短倚音并按无时值grace记谱（源LilyPond 118的appoggiatura/trill尾音、120的装饰音型等），它们不再保留原performance onset；这是记谱语义变化，不是漏音。报告新增配对`notation.onset_measured_excluding_grace`和`mae_ms`，先删除预测grace及对应参考音再比。不能拿全事件下降冒充回归；也不能拿新measured-only F1的提升当铁证。
- 118/120没有误检三连音；121找到的2拍和源`bach-bwv-anh121.ly`的`\times 2/3 { g8 af bf }`、`...{ f8 g af }`吻合。三连音不是凭音高找的。
- 本组3首只有两处三连音、无真实录音手别真值；结果仍限定“合成干净独奏、版本分轨标签、不能通用化”。

## 仍有限制／下一步

- 只实现80tick（十六分三连音）及它覆盖的八分三连音；**不含32分三连音(40tick)、五/六连音、跨两拍的三连音四分等更复杂连音**。
- 检测只按onset；时值仍受Transkun拖尾影响；快速连音封口是启发式，可能截短有意保持的相近音高重音；本探针显示对时长raw误差变差。
- grace只是时间/音高启发式候选，不识别某种具体装饰音名称，不解析原谱的trill/mordent/turn；11个benchmark候选可能包含原本按实值写的短装饰音；不能当原谱真值，也不要让单手/编辑流程把它当实测节奏。
- 旧生成谱/clean01不自动重写；便携旧版需更新后才对新转谱生效。
- 无声学/音乐学听测，没有第二台实体机人工验收；仍需原音对照验证。

## 复现

```powershell
$env:PYTHONUTF8='1'; $env:TEMP='C:\Users\GAONEN~1\AppData\Local\Temp'; $env:TMP=$env:TEMP
.\.venv\Scripts\python.exe tools\quantize_piano_test.py
.\.venv\Scripts\python.exe tools\quantize_piano_integration_test.py
$env:TEMP='E:\音乐\跟弹学习页_v2\logs\web\tmp_playwright_v180'; $env:TMP=$env:TEMP
.\.venv\Scripts\python.exe web\quant_v194_browser_test.py
.\.venv\Scripts\python.exe tools\piano_benchmark.py --self-test
```

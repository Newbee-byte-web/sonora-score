# Piano benchmark — Sonora Piano Benchmark v1 (all)

数据为公版Mutopia MIDI经随包CC-BY Salamander采样合成的干净独奏，**合成数据、非真人录音/非通用准确率承诺**。
手别参考是源MIDI upper=右/lower=左的版本标签，非演奏者真实手别。

| id | split | notes ref/pred | onset F1 | onset+offset F1 | hand acc | matched | tempo err | beat F1 | downbeat F1 | meter | key | notation onset F1 | notation measured F1 | runtime s |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---:|---:|---:|
| mutopia_bwv_anh118 | dev | 225/226 | 0.9978 | 0.9091 | 0.9822 | 225/225 | 0.0000 | 0.9937 | 0.4179 | ✗2/4 | ✓B- major | 0.9667 | 0.9977 | 72.5 |
| mutopia_bwv_anh120 | dev | 165/168 | 0.9910 | 0.7748 | 0.9455 | 165/165 | 0.0131 | 0.9765 | 0.2800 | ✗4/4 | ✓A minor | 0.9790 | 0.9908 | 28.4 |
| mutopia_bwv_anh121 | test | 149/150 | 0.9967 | 0.6890 | 0.9732 | 149/149 | 0.0080 | 0.8971 | 0.6522 | ✓3/4 | ✓C minor | 0.9967 | 0.9967 | 80.5 |

## 口径
- **onset F1**：同音高（±50 cents=整数MIDI必须同音）+ `|onset_pred-onset_ref|≤50ms` + mir_eval一对一最大匹配；不计offset。
- **onset+offset F1**：再加 `|offset误差|≤max(50ms, 参考时值20%)`。
- **hand acc**：仅在onset一对一匹配上的音符比较预测L/R vs 参考upper/lower；matched列=有手别可比较数/全部onset匹配数。
- **tempo**：|BPM预测-参考|/参考；**beat/downbeat F1**：70ms一对一匹配（参考是合成MIDI恒定节拍网格）；**meter/key**为精确匹配。
- **notation onset F1**：取最终量化60_score_code，用预测beatTimes换回秒，与参考MIDI onset ±50ms匹配；反映固定网格/节拍估计带来的记谱层偏差。带装饰音的版本另报 **notation measured F1**：从预测删除被标记为grace的行并成对删除其最近同音高源参考音，剩余实测音符再按同口径匹配；因为真正的装饰音本就不保留原performance onset。
- 这些数值只适用于本合成基准；现有MAESTRO真实录音仅测performance note F1/offset，不能替代真人录音总体准确率。

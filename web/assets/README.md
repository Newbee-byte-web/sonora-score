# 前端图片、内置示例与可选本地素材

- `sample-roll.png`：首页 Hero 使用的界面截图（当前为“Sonora 示例练习”新模板页）。
- `sonora-demo.wav`：随公开包发布的**原创钢琴示例**，11.8 秒；由 `tools/build_public_demo_audio.py` 从仓库 CC-BY Salamander 采样合成，经真实 Transkun/Beat This! 流水线得到 24 音/5 小节。
- `sample-sonora.html`：上述示例的单文件跟弹页（v1.8.1 重建：含圆角钢琴卷帘、修正的音长包络与内嵌钢琴采样；2,929,591 B，SHA256 `1f64c305…87a3c`）。
- `sample-sonora.mid`：示例页对应的 359 B 谱面 MIDI（v1.8.1 起 note-off 取实际卷帘时长）。
- `sonora-guitar-demo.wav`：**v1.8.0 新增原创原声吉他示例音频**，14.2 秒、80 BPM、四小节 C–Am–F–G 指弹（34 个原拨弦）。由 `tools/build_guitar_demo_audio.py` 用仓库已授权 CC BY 3.0 的原声吉他采样合成，不是任何原曲录音；只在吉他工作台出现。
- `sample-sonora-guitar.html`：上述吉他示例经真实 SynthTab 流水线（`test_guitar_demo_002`）得到的单文件跟弹页（108 音、7 小节、81.08 BPM、C major；内嵌26个原声吉他采样与练习面板；v1.8.1 随共享模板/导出器重建，3,614,128 B）。
- `sample-sonora-guitar.mid`：吉他示例页对应 MIDI（v1.8.1 起同为演奏时长导出，967 B）。
- `one-night-preview.mp3`：**不随公开仓库发布**（原曲录音版权）。作者本机若保留它，可用于手动打开其他本地谱面；v1.4.1 起它不再是内置示例，不需要它也能正常试听和打开内置示例。

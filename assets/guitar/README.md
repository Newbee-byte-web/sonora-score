# 吉他试听采样（CC BY 3.0）

`manifest.json` 记录 26 个根音 MP3 的 MIDI、来源、字节数、SHA256 与归档提交。
`tools/build_page.py` 只把这些采样嵌入 **吉他模式** 页面；钢琴页面仍嵌入
Salamander 大钢琴采样。两者都是单力度层采样，按目标音高选择最近的根音并
用 `AudioBufferSourceNode.playbackRate` 移调（这里最多移动 1 个半音）。

## 范围

覆盖 SynthTab 可输出的 **E2–D6（MIDI 40–86）** 全部音高：

- `tonejs/`：MIDI 40、43、46、49、52、55、58、61、64、67、70、72 共 12 个
  真实钢弦原声吉他采样（E2–C5）。
- `fluidr3/`：MIDI 73–86 共 14 个高音区采样（C#5–D6），来自 FluidR3_GM 的
  `acoustic_guitar_steel` 音色，避免把 C5 样本过度升调。

这解决旧吉他页面误用大钢琴试听的问题：吉他谱的按钮、音色说明、`data-audio-source`
与音色署名都改为吉他；若采样解码失败，页面会明确退回合成并标注，不冒充真采样。

## 许可与来源

两组采样均为 **Creative Commons Attribution 3.0 (CC BY 3.0)**：

1. [nbrosowsky/tonejs-instruments · guitar-acoustic](https://github.com/nbrosowsky/tonejs-instruments/tree/master/samples/guitar-acoustic)
   · commit `622c2f1c32c8cfce4158ddc3eb26e518ddef37e5`。
   作者 Nicholaus P. Brosowsky；README 说明样本来自多种公有领域来源并经均衡
   编辑，样本以 CC BY 3.0 发布。
2. [gleitz/midi-js-soundfonts · FluidR3_GM acoustic_guitar_steel](https://github.com/gleitz/midi-js-soundfonts/tree/gh-pages/FluidR3_GM)
   · commit `044fab8e1456bfafc5776e86dfd6bb8697149aef`。
   FluidR3_GM SoundFont（Frank Wen）经 MIDI.js soundfonts 项目渲染为 MP3；
   该项目说明 FluidR3_GM 以 CC BY 3.0 发布。

页面内 `#audioCredit` 与构建日志会保留“原声吉他采样 · Tone.js guitar-acoustic /
FluidR3_GM · CC BY 3.0”的署名。详细逐文件哈希见 `manifest.json`。

## 不是原录音

试听是由识别出的 **弦/品 → 音高** 用采样重新合成的吉他伴奏，不是用户原曲、
不是原演奏者录音，也不含人声或伴奏。音色是真实吉他采样，但节奏/力度/音高仍
来自模型初稿；请对照原音频。

## 原创吉他示例音频（v1.8.0）

`web/assets/sonora-guitar-demo.wav` 由 `tools/build_guitar_demo_audio.py` 使用
上述 26 个已授权 CC BY 3.0 根音合成，是本项目原创的四小节 C–Am–F–G
标准调弦指弹练习（80 BPM、34 个原拨弦、14.2 秒），不是任何商业歌曲或原曲录音。
它以 `test_guitar_demo_002` 走真实 SynthTab 吉他流水线，生成随包的
`web/assets/sample-sonora-guitar.html` 与 `.mid`（模型初稿 108 音、7 小节、
81.08 BPM、C major）。它只在吉他工作台出现；钢琴示例仍是 Salamander 大钢琴。

# Salamander Grand Piano V2（Yamaha C5）采样

- Author: **Alexander Holm**
- License: **CC-BY 3.0** — https://creativecommons.org/licenses/by/3.0/
- Source: https://github.com/Tonejs/audio/tree/master/salamander
- Source commit: `869b6f8d9cddb47d966238c012041480b1ce517a`
- Upstream README（原样）：[UPSTREAM_README.txt](UPSTREAM_README.txt)
- Samples: 30 个 MP3（A0…C8，每小三度一个根音；48kHz 原录音，Tone.js 仓库给 44.1kHz MP3）
- Total: 2,012,677 bytes；逐文件 SHA256 在 [manifest.json](manifest.json)

页面使用这些样本按音高 `playbackRate=2**((pitch-root)/12)` 变速播放，并结合 `vel` 调增益。
这版是**单力度层 per root**（Tone.js 仓库的 MP3 子集）；不是 16 层音色。
页面主 `dist/跟弹学习页_v2.html` 会把这些采样以 base64 内嵌进去，所以离线单文件可用。

归因文案（页面可见）：`大钢琴音色：Salamander Grand Piano · Alexander Holm · CC BY 3.0`

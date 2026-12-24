# Sonora v1.9.1 / API 0.12.1 验收与交付说明（2026-12-24）

## 版本与范围

用户要求：钢琴转谱可选区间、从网上获取谱子导入谱库、解决 GitHub 下载慢/文件大/解压久。按用户 2026-12-24 固定规则“未特别说明默认小更新”，本轮是 **v1.9.0 → v1.9.1 / API 0.12.1**，不是 minor。无新模型/无新权重。

## 1. 钢琴转谱区间

- **界面**：`web/app.js` 在导入音频卡片内新增 `TRANSCRIPTION RANGE`；波形有暗色未选区/金色亮区/边线；起点、终点两个 `<input type=range>` 滑块每次 0.1 秒。实时显示起点/终点、选中时长；不足1秒或超过600秒显示红色原因并禁用“开始转谱”。默认整段，源≥600秒时默认前600秒并提示按需调整；“恢复整段”仅在≤600秒时整段，大文件按钮为“选前10分钟”。滑块、区间存草稿（IndexedDB+localStorage metadata），刷新/继续草稿保留。
- **提交**：`web/app.js` multipart 仅钢琴带 `startSeconds`,`endSeconds`；活动任务记录 `clipStartSec`,`clipEndSec`。`web/bridge_server.py` 校验有限非负/终点大于起点；`manager.create`保存；worker将区间传给 `transcribe_job.transcribe_new_audio(start_seconds,end_seconds)`。
- **服务端真实限制**：根据上传原文件总时长 `source_duration` 校验 clips；允许 source>600秒，只要求选中区间≥1秒且≤600秒；`preprocess.py --start --end`只生成选区 `00_audio.wav`（5秒选区实测文件5.0秒、`00_meta.excerpt.start_s=3.0,end_s=8.0,duration_s=5.0`）。后续 Transkun/Beat This!/量化/卷帘/五线谱/MIDI/HTML使用片段时长；结果 `durationSec=5.0`，`clip={startSec:3.0,endSec:8.0,durationSec:5.0,sourceDurationSec:15.0}`并写入report；谱库卡显示 `片段 00:03–00:08`。`health.features`新增 `piano_transcription_interval`。
- **真实中发现并修复边界**：3–8秒选区首次跑到`build_staff`时top谱表3小节、bottom谱表2小节，旧代码只补top为score measureCount导致 `top/bottom staves have different measure counts`。改为两个谱表均补到 `max(score_doc.measureCount,top实际,bottom实际)`，复测3–8秒真实任务成功生成五线谱/页面/谱库卡片；原完整音频/吉他分支未改。
- **证据**：`web/piano_interval_v191_test.py` **24/24**（最终app再次通过）。过程：登录→真实连接8886→谱库3公版卡→钢琴上传15.0秒WAV→滑块3.0/8.0→按钮可点→真实提交→Transkun→Beat→五线谱(高29/低3音)→页面/谱库→API final ready notes>0→duration5.0/clip原始15.0→`00_audio.wav`5.0秒→谱库卡片“片段 00:03–00:08”/“00:05.0”；无JS异常/无失败请求/请求仅本机。日志`logs/web/v191_interval_test.log`。截图`logs/web/portable/v191_interval_selected.png`、`v191_public_scores_library.png`。

## 2. Mutopia 公版曲谱导入谱库

来源为 Mutopia Project 的公开列表和我们逐页核对的页面：三个条目均标注 **for Piano / Public Domain**（不是仅“可免费试听”）。原始来源链接与文件SHA256保存在 `web/assets/public-scores/SOURCES.json`；随包还保存原始 `.ly` 便于审计。

| 曲目 | 原谱目录/编号 | Mutopia id | 时长 | 原始MIDI音符 | 包内文件 |
|---|---|---:|---:|---:|---|
| Minuet in B-flat major / 降B大调 | BachJS BWV Anh.118 | 1014 | 78.00s | 225 | `bach-bwv-anh118.pdf/.midi/.ly` |
| Minuet in A minor / A小调 | BachJS BWV Anh.120 | 1612 | 63.75s | 165 | `bach-bwv-anh120.pdf/.midi/.ly` |
| Minuet in C minor / C小调 | BachJS BWV Anh.121 | 1613 | 39.99996s | 149 | `bach-bwv-anh121.pdf/.midi/.ly` |

- Mutopia条目列出的作曲者为 J. S. Bach；这三首BWV Anh.作品的历史归属/真伪研究有争议，界面保留“J. S. Bach · Mutopia 公版”这一**来源标注**，不另作真伪判断。PDF为Mutopia A4 edition，MIDI为其公开原始MIDI，我们未重新编曲/未声称是Sonora模型转谱结果。
- `web/app.js` 的 `PUBLIC_PIANO_SCORES` / `BUILTIN_PROJECTS` 是只读内置数据；初始化/localStorage迁移按`sourceType`去除旧内置后重加，Google/服务同步`syncScoresFromServer`也保留；没有写入用户SQLite scores。它们显示在全部/钢琴谱库，卡片按钮明确为“打开公版乐谱 PDF”，另外“原始 MIDI”下载原始文件、“Mutopia Project · Public Domain”外链来源；没有“转谱报告”/删除用户生成按钮。个人工作台计数排除它们，不把公版曲目当“我的生成谱”。
- `health.features`新增 `public_domain_score_library`。静态PDF/MIDI本地服务200；PDF `%PDF-`、MIDI `MThd`；刷新后仍恰好3张不重复。见24/24日志和`v191_public_scores_library.png`。

## 3. 下载慢/文件大/解压久

### A. 给已解压 v1.9.0 用户：极小增量更新

- `Sonora-Piano-v1.9.0-to-v1.9.1-update.zip` 只含30个变更/新增文件（**958,235 未压缩新文件字节**，压缩包约0.4MB）和更新器；不含runtime/模型/大依赖。新用户仍用完整便携ZIP（runtime未变，本版只是重新压入更新后的应用）。
- `应用此更新.cmd`→`ApplySonoraUpdate.ps1`（UTF-8 BOM，WindowsPowerShell5语法通过）：要求根目录有Sonora.exe/runtime；检查8765–8785无监听，避免更新运行中服务；读取清单限制路径无`..`/绝对路径；**先校验更新包payload SHA256和旧文件v1.9.0哈希**，不符任何一项立即停止；备份旧文件到`logs\web\update_backup_v1.9.1_时间`，再复制到临时名后替换，逐文件复核SHA256，失败用备份回滚；成功后写applied标记；重复运行识别已更新且exit0。**不联网/不需Python/不需管理员**。
- **真实测试**：从公开v1.9.0完整ZIP全新解压到`logs/web/portable_patch_test/Sonora-Piano`→解压update包叠加→Windows PowerShell5执行脚本 **exit0，30个文件校验，备份与applied生成**；再次运行 exit0 “已更新无需重复”。恢复其中2个旧文件后重跑最终清单（修正统计/测试后重建）again exit0并仅替换落后文件。
- 更新后从该测试目录直接双击/执行`Sonora.exe -NoOpen -Port8896`（clear TORCH_HOME/PORTABLE/PYTHONPATH/PYTHONHOME），health `0.12.1` piano only ready，features含interval/public_domain/portable；`web/portable_v190_test.py`（已更新版本断言0.12.1） **22/22**真实15s钢琴转谱：自带Transkun/BeatThis/五线谱/页面/谱库成功，请求仅localhost、无JS错误、无模型下载。日志`logs/web/v191_patched_portable_final.log`。之前一次相同的22/22在8895（日志`v191_patched_portable_test.log`）。

### B. 新用户完整便携包

- `Sonora-Piano-v1.9.1.zip`：从无测试产物的`logs/web/portable_build/Sonora-Piano`重建，runtime/模型与v1.9.0相同（28,122旧条目+13新文件=28,135条），清除`__pycache__`且不含`.git`/SQLite/测试音频/QA生成。使用zipfile ZLIB level9；最终大小/SHA256在`logs/web/UPDATE_V191_VERIFICATION.json`和发布说明。
- 便携版仍彻底离线，无需安装/补下载；`web/index.html`仅便携副本保留`__SONORA_PORTABLE_PROFILE__='piano'` marker，源码/staging index不含。`StartSonora.ps1`等沿用上版。新增公版PDF/MIDI与区间UI随包。

### C. 安全下载助手

- Release新增 `Sonora-Download-Helper-v1.9.1.zip`（GitHub附件名用ASCII；压缩包内含`下载Sonora.cmd`+`Sonora-下载助手.ps1`，WindowsPowerShell5）。可下完整包或小更新；用系统自带`curl.exe --continue-at -`断点续传/重试，依次尝试固定HTTPS的GitHub官方和两个公共只读镜像。**不登录、不带cookies、不读账号/浏览器数据、不执行下载ZIP**，仅GET公开Release文件。
- **安全保证是下载后强制字节数+SHA256校验**：哈希/大小固定写死助手；官方或镜像都相同规则，不匹配就删除（若完整大小但错hash）或保留分片换来源续传，绝不将坏文件改名为成功；已有同名文件校验不符不覆盖；已存在正确文件直接验证返回。镜像慢/不可用则继续；全失败exit1并提示U盘/网盘同文件/相同SHA。
- 助手会用最终full/update真实SHA256与字节数填充；实测见`logs/web/v191_download_helper_test.log`。从固定HTTPS来源把完整文件/修订ZIP下到独立临时路径，结果hash与本地发布一致；恶意/损坏校验路径逻辑在报告中说明（下载后校验，不执行）。

## 4. 回归

最终源码模式（fresh DB 8886，镜像权重缓存）：`engine_section_test`50/50、`environment_check_test`48/48、`public_portability_test`35/35、`transcription_report_test`26/26、`bridge_smoke_test`26/26真实全段钢琴、`workbench_section_test`78/78真实吉他/全工作台、`piano_v181_test`26/26（原10min断言改为新提示文本“所选区间…10分钟”；使用ASCII TEMP成功）。v1.9.1新`piano_interval_v191_test`24/24。服务API0.12.1，版本断言同步。Workbench曾因公版曲目计入个人计数导致76/78；已修正在界面个人统计排除`public-score`（公版仍留谱库），重跑78/78。正常本机8765发布后以最终源码/API0.12.1重启，旧测试端口关闭。

## 5. 局限与诚实声明

- 未在第二台实体电脑人工验收；增量更新在全新解压的本机目录模拟旧用户，再实际启动便携版。便携EXE仍未商业签名，Windows可能提示未知发布者；按Release说明核实来源/SHA后运行。
- 公版曲目是原谱PDF+原始MIDI，不是自动转谱练习页；本版对3首曲子的“导入”是只读内置库卡，不写用户库、不改其原文件。音乐历史归属按Mutopia元数据注明，不作真伪定论。
- 下载助手/镜像不能保证用户网络速度；它提供断点续传、重试、备用通道和失败安全校验。第三方镜像仅为公开文件只读通道，可能不可用；如全部慢/失败，建议网盘/U盘复制并核对SHA。未发现/使用绕过GitHub安全性的系统设置或来路不明工具。
- 区间转谱只减少送入模型的音频，不修正源录音质量；任意混音/噪声准确率仍有限。10分钟上限由源完整长度变成所选区间，原文件仍受上传320MiB上限及浏览器解码能力约束。

## 6. 最终发布与真实下载复核

- 本地源码提交 **`a91290a7d566fb50270662cf3d24a03d3257974a`**，tree **`daa751ecc07ae5e422e4c1afa40f424ba7c4612d`**，parent`7e3384e…`；远程 main **`1782d785fb54551240b86d1c191e1d913113122a`**，annotated tag v1.9.1对象 **`7d3580e8971b76729a08c862b59bd9753602352a`**→1782…。
- Release **495781670** `https://github.com/Newbee-byte-web/sonora-score/releases/tag/v1.9.1`，非草稿/预发布，四个资产（GitHub digest均与本地一致）：
  - **新用户完整包** asset **933090407** `Sonora-Piano-v1.9.1.zip`：**411,499,245 B / 28,136条**，SHA256 `ee54a6bb137dda65a8d640618a1c97691286be7833fd6905e53273092f4c333e`；`testzip()==None`，内置便携marker、新区间UI/公版资源/验证报告均在。ZIP压缩约6分钟（本机磁盘慢），runtime/权重同v1.9.0，压缩包约392MiB。
  - **v1.9.0用户小更新** asset **933089645** `Sonora-Piano-v1.9.0-to-v1.9.1-update.zip`：**433,796 B**，SHA256 `693ab3dd24450dfcf1f38827d280a71ac172beb6b18e95c3997cbde3c47cd2ef`；含30文件manifest/payload+更新器+验证报告，CRC通过；相对完整包小约950倍。
  - **下载助手** asset **933089580** `Sonora-Download-Helper-v1.9.1.zip`：**3,418 B**，SHA256 `49bc4f914f6dbba5dc12ff2ddb57d5992c4a3fb5145c39d837260b40ffcccbed`；内含`下载Sonora.cmd`,`Sonora-下载助手.ps1`。GitHub对初始上传的非ASCII资产名自动替换为`Sonora-.-v1.9.1.zip`，已PATCH为稳定ASCII名称并同步Release说明；内部脚本/压缩包功能不受影响。
  - 完整源码 asset **933089769** `sonora-score-v1.9.1.zip`：**8,034,389 B / 236条**，SHA256 `fac801b76dd8343d888cedcd13e9e7fa564a531b6ed7d894aa9c1387d2fb9c95`，由commita912归档构建，保留吉他源码。
- **下载助手真实运行**：用最终helper `-Mode update -Destination logs/web/helper_test_download/Sonora-update-v1.9.1.zip -Yes` 经Windows PowerShell5运行；官方GitHub成功，输出“字节数与SHA256均已通过校验”，exit0；实际落盘433,796B/SHA `693ab3…cd2ef`与本地发布一致。日志`logs/web/v191_download_helper_test.log`。先前对两个镜像做过HTTPS Range 206/8MiB读取实测，可取得同文件；镜像可用性/速度会波动，不保证。助手校验失败/断点续传路径为同一强制哈希逻辑；不会执行ZIP。
- **上传完整性**：本次四资产直接使用curl流式POST全部GitHub digest与本地一致；未出现v1.9.0初次上传损坏。

# Changelog

## 2026-12-25 — v1.9.4：钢琴三连音/装饰音量化升级（API 0.12.4，默认小更新）

- **版本/范围**：用户“继续三连音/装饰音量子化升级”；按默认小更新`v1.9.3→v1.9.4/API0.12.3→0.12.4`，health features新增`piano_triplet_grace_quantization`；无新模型/权重，吉他路径不动。
- **三连音**：`tools/quantize_piano.py`保留旧60tick二进制1/32；逐拍计算原始起音到60/80tick网格的RMSE（允许≤±24tick共通相位漂移仅作证据，写入用canonical网格；距拍边界早≤30tick归下一拍），满足至少3个distinct三连音位置且t<.70b、改善≥6tick才切80tick十六分三连音网格；刻意不做全曲整体升级（普通四分/八分正好也是80倍数会被误标）。80tick网格覆盖八分三连音(160tick)及十六分三连音(80tick)，边界/时值/拍内rest由后续MusicXML自动写tuplets。无三连音证据仍保留旧行为，不凭pitch。记录`quantization{version:'piano-adaptive-triplet-grace-v194',tripletDetection{scope,evidence,selectedBeats},tripletBeatCount,tripletOnsetCount,tripletGridNoteCount,...}`及qmap每行`gridKind/gridStepTicks`；tripletOnsetCount只计非60二进制网格能表达的onset（不把同时拍点的普通bass算三连音），gridNoteCount另报。
- **时值**：非grace的音符在所选拍网格上由raw duration取最近正整数步（binary≥60/三连音≥80），不改onset；`durationRefinement`记录与旧binary独立snap before比较；qmap错误统计排除ornament slot；受控夹具时长平均误差13.913→0.0 tick。
- **装饰音候选**：检测器条件（rawduration>0且≤106tick、远端主音onset在174tick内、主音时长≥max(2.2×候选时长,216tick)、音高差≤7半音、候选release与主音onset间隔≤86tick）保守标`ornament{kind:'grace',principalEventId,principalSourceIndex,playbackSlotTicks}`；按principal分组，为单/连续grace分配≤40tick短演奏槽（roll/MIDI顺序保留），不声称原谱记号真值。`build_staff`按eventId给这些行`GraceDuration()`→真实MusicXML`<grace slash="yes"/>`；三连音由music21自动写`time-modification`/tuplet标记；`build_page`/transcribe roll/raw/pedal沿eventId复制ornament；result/report/export log带quantization摘要；app.js转谱报告在计数>0时显示三连音/装饰音候选说明。
- **兼容**：`check_staff.py`合并分数起止加精确浮点再round并接受grace零时值（仍核对每音），`check_score.py`通过；`apply_edits.load_events`保留ornament，validate接受60/80tick和grace槽；旧无手/旧谱未重写。未支持：32分三连音(40tick)、五/六连音/复合连音；trill/mordent/turn展开及真正手稿装饰音识别尚未做，快速普通短音可能被标候选；需原音/原谱人工判断。
- **验收**：unit **19/19**、受控集成 **14/14**（24音→code24行5列；on ticks0/160/320/480/560/640/720/800/880；exports44 MIDI保留；MusicXML grace1+actual-notes3；SVG page；page嵌入；check_staff/check_score都过）、browser **6/6**（roll/staff无JS错截图、full hand map仍解锁）、piano_v181 **26/26**、真实源右手颜色/手别+新quant摘要回归待发布验证补记。原3首公版合成基准用v1.9.4重算：original onset/offset/hand/beat等不变；triplet候选0，grace候选118=7/120=4/121=0；all-event notation onsetF1 .9951→.9808，paired measured-only .9942；原因真实装饰候选被写成无时值grace，不能拿全事件onset当回归下降；benchmark v193旧报告留存，新`logs/web/piano_benchmark_v194.json/.md`。实音频三连音识别提升未建立（基准没有此类）；本轮证明受控记谱结构不丢音/时长。发布和报告`logs/web/QUANTIZATION_V194_REPORT.md`随后补全。
## 2026-12-25 — v1.9.3：钢琴基准数据与关键指标（API 0.12.3，默认小更新）

- **范围/版本**：用户选定先做基准数据 + 关键指标；按默认小更新`v1.9.2→v1.9.3 / API0.12.2→0.12.3`，health新增`piano_benchmark_suite`；**不改模型/权重/界面流程**。
- **复用真实录音基准**：原`eval/gold_manifest.json`（MAESTRO v3.0.0，dev2+test1，只本地、CC BY-NC-SA）与`tools/eval.py`/kpi v2.1保持；今天重跑原口径，raw结果与P1冻结基线一致：dev onset F1 0.9828 / onset+offset0.7887，test0.9873/0.9363。它没有手别/节拍金标，仍不对外传音频。
- **新增公版合成基准** `eval/piano_benchmark_v1/`：3首随包Mutopia Public Domain MIDI（BWV Anh.118/120/121）→本地随包Salamander CC-BY根音合成FLAC（约3.5MiB，44.1k mono PCM16）；539音；`gold/*_gold.json`由源MIDI tick精确换算，逐音含pitch/onset_s/offset_s/velocity/hand与beats/downbeats/tempo/meter/key。hand来自源MIDI upper/lower版本轨（upper=R/lower=L，非真人真值）。dev={118,120}、test={121}冻结；合成干净独奏、常数速度、无踏板/rubato/噪声，无新版权素材/新权重。
- **工具/指标**：`tools/build_piano_benchmark_data.py`确定性重建数据+声明SHA；`tools/run_piano_benchmark.py`独立`test_pianobench_v193_*`预测；`tools/piano_benchmark.py`重用mir_eval onset/onset+offset（同eval.py），新增手别acc与L/R P/R/F1@onset匹配音、tempo相对误差、beat/downbeat F1@70ms、time-signature/key exact、notation量化onset F1（60_score_code经预测beatTimes换秒对参考onset）。`tools/piano_benchmark_test.py`数据哈希/计数/split/基线完整性；`--self-test`7/7、完整性34/34、原eval self-test PASS。
- **首次基线（3首宏平均/合规限定）**：onset F1 0.9951、onset+offset F1 0.7909、手别acc0.9669（522/539=0.9685微平均）、tempo误差0.703%、beat F1 0.9557、downbeat F1 0.4500、拍号1/3、调性3/3、notation onset F1 0.9951；成功重跑runtime72.47/28.39/80.52s均值60.46s。首次test clip BeatThis挂起至30分钟超时，单独重试/重跑成功；稳定性问题单列，不作为准确率。
- **直接结论**：beat/tempo已经强，但两首dev的3/4被猜2/4/4/4且强拍F1低，下一优先修拍号/强拍；offset/时值明显弱于onset；三连音/装饰音未在本简单基准覆盖、暂非第一瓶颈。报告：`logs/web/PIANO_BENCHMARK_V193_REPORT.md`、`logs/web/piano_benchmark_v193.json`、`..._overall.json`。基线是参照非通用准确率/不设通过线。
## 2026-12-24 晚 — v1.9.2：钢琴自动左右手判断、卷帘青/粉双色与单手练习（API 0.12.2，默认小更新）

- **版本**：用户要求实现左右手判断与卷帘分色；按默认规则 `v1.9.1→v1.9.2 / API0.12.1→0.12.2`，health features新增`piano_hand_assignment`，无新模型/权重。
- **算法**：`tools/assign_hands.py`（rule-dp-v192）对量化后音符按onset分组；组内按音高单调切分，低音可归左手、高音归右手；代价由C4软音区先验、同组手跨度（超八度/十度罚分）、手位移动连续性和长休止衰减组成，宽度24束搜索最小代价。输入为空返回0；保证每个钢琴note恰有L/R，确定性；吉他保持空手别。`build_score.py`为每个piano code行写L/R，写 `handAssignment{method,label,noteCount,leftCount,rightCount,leftPitchRange,rightPitchRange,note,parameters}`；quantize_map/roll/61 pedal roll/result/report沿同一eventId传递。规则明确是**自动建议手别，不是原演奏者真值**。
- **MIDI**：`43_score_hands.mid`与`44_score_export.mid`存在手别时将R写MIDI通道1（0基0）、L写通道2（0基1）；无手别旧谱维持旧字节。音符/时长/PPQ/轨道数2不变。
- **跟弹页**：模板新增青绿色左手`#43e0cb` / 粉红色右手`#ff7eaa`；`drawRoll`按手别选色（深色键用对应深色，活跃仍保留同色系亮色），键盘活跃键同步分色；模板HTML新增颜色图例与左右手计数。完整映射解锁双手/L/R；若合法只有一个手有音，只禁另一手；旧谱缺手别仍全部禁用单手并说明，不会按音高临时猜。图例/`handsNote`明确“规则估算、不是原演奏者真实手别”。单手过滤沿用已存在的handFilter链路（卷帘、键盘、调度、续播）。`app.js`转谱报告显示左右手统计。内置`web/assets/sample-sonora.html/.mid`已用新流水线重建（24音：左手9青/右手15粉），官方clean01旧产物未强改。
- **验收**：新`web/hand_assignment_v192_test.py`23/23（内置示例UI+真实canvas fill颜色+单左手/右手后最新帧仅一色；真实3–8s新转谱结果手别完整、代码/MIDI通道、重新打开生成的跟弹页手别/图例/颜色/按钮均正确）；`tools/assign_hands_test.py`11/11（空、右旋律、左bass、宽和弦、旋律下行连续性、确定性、样本9/15）；旧practice84/84（缺失/合成/部分手别路径）、piano_v181 26/26、interval24/24、workbench78/78、MIDI导出旧clean01 29/29字节稳定。发布与便携/增量细节随后记录。

## 2026-12-24 — v1.9.1：钢琴转谱区间选择、Mutopia 公版曲库、轻量更新/安全下载助手（API 0.12.1，默认小更新）

- **版本依据**：用户要求升级区间转谱、获取公版谱导入谱库，并解决 GitHub 下载慢/包大/解压久；按 2026-12-24 明确规则“未特殊说明默认小更新”，只升 **v1.9.0 → v1.9.1 / API 0.12.1**。health features增 `piano_transcription_interval`,`public_domain_score_library`。
- **区间转谱**：`web/app.js` 在钢琴已导入音频卡片新增 TRANSCRIPTION RANGE：双滑块 + 波形暗区/金色亮区 + 实时时间与时长显示；默认选整段（若源≥10分钟则先选前10分钟），超过600秒或短于1秒按钮禁用并解释；可恢复整段/前10分钟；区间、标题、音频随草稿保存与恢复。
- **后端真实切片**：`POST /api/v1/jobs` 新表单 `startSeconds`,`endSeconds`（可省略=整段），校验有限非负/终点大于起点；`transcribe_job.transcribe_new_audio` 以原音频总长校验边界，超长原文件允许，仅所选区间≤600秒才处理；preprocess只输出该片段，后续 Transkun/BeatThis/五线谱/卷帘/MIDI/HTML全部用片段时长，结果新增 `clip={startSec,endSec,durationSec,sourceDurationSec}` 与report音频时长/区间一致；谱库卡片显示“片段 mm:ss–mm:ss”。没有新模型/权重。
- **短片段五线谱边界修复**：3–8秒真实选中片段首次出现高音谱表3小节/低音谱表2小节，`build_staff`原先只补齐top导致失败；改成两谱表都补到 `max(score_doc.measureCount, top实际, bottom实际)` 再校验，真实重新转谱成功，未改谱面音高/节奏逻辑。
- **导入公版曲谱**：从 Mutopia Project 列表获取并核对三个页面均声明 **Public Domain**、标注钢琴与J.S.Bach：Minuet in B-flat major BWV Anh.118（1014，78s/225音）、A minor BWV Anh.120（1612，63.75s/165音）、C minor BWV Anh.121（1613，40s/149音）。本地 `web/assets/public-scores/` 保存 A4 PDF、原始 MIDI、LilyPond源、`SOURCES.json`（URL/许可/SHA256）。`PUBLIC_PIANO_SCORES` 作为内置只读公版曲目迁移加入谱库，不写用户数据库、不计“我的生成谱”；每卡“公版曲谱·Mutopia”可打开本地PDF/下载原始MIDI/打开来源授权页。它们是真实下载的原谱/MIDI，不是自动转谱页面，也不声称与Sonora模型生成的谱面一致。
- **下载/更新**：新增极小增量更新包 `Sonora-Piano-v1.9.0-to-v1.9.1-update.zip`，只带本版变化文件；`应用此更新.cmd`→`ApplySonoraUpdate.ps1` 检查v1.9.0旧文件哈希/服务未运行，备份后按manifest替换并校验SHA256，失败回滚，不需要管理员/Python/网络。新用户仍用完整 `Sonora-Piano-v1.9.1.zip`（runtime未变，重新压包）。`Sonora下载助手`只从固定HTTPS地址下载公开Release，不读取账号凭据，支持 `curl.exe --continue-at -` 断点续传/重试与备用通道，**任何来源下载后必须匹配内置SHA256+字节数**，不匹配即删除并失败；助手不会执行下载文件。
- **验收**：`web/piano_interval_v191_test.py` **24/24**（完整源码模式真实5秒区间：UI滑块→3–8s→Transkun→BeatThis→五线谱/MIDI/页面→谱库区间标签；公版PDF/MIDI/许可三卡 reload 不重复；本地请求/零JS错误）；旧版本回归和便携/补丁验证、发布哈希见 `logs/web/UPDATE_V191_VALIDATION.md` 与验证 JSON。

- **最终公开发布**：本地commit`a91290a7…`tree`daa751ec…`，remote main **`1782d785fb54551240b86d1c191e1d913113122a`**、tag对象`7d3580e8…`；Release **495781670** latest：完整便携 `Sonora-Piano-v1.9.1.zip` asset933090407，411,499,245B/28,136条/SHA256 `ee54a6bb137dda65a8d640618a1c97691286be7833fd6905e53273092f4c333e`；小更新 asset933089645，433,796B/SHA `693ab3dd…cd2ef`（比完整包小约950倍，真实在全新解压v1.9.0上应用exit0、30文件校验、重复运行幂等，更新后便携22/22）；下载助手 asset933089580 `Sonora-Download-Helper-v1.9.1.zip`3418B（助手从发布源真实下载update、SHA校验exit0）；源码 asset933089769 8,034,389B/SHA `fac801b7…2fb9c95`。最终源码回归/interval24/24，报告`logs/web/UPDATE_V191_VALIDATION.md`。局限：未商业签名、未第二台实机、公版是原谱PDF/MIDI不是自动转谱页、镜像不保证速度。

## 2026-12-23 — v1.9.0：离线钢琴便携版，下载完解压双击即用（API 0.12.0）

- **用户选择的小白交付**：用户反馈换电脑下载难、启动难、启动后仍显示缺组件需补下载；给出5条路线后选择“离线便携钢琴优先版”。按版本规则，用户描述的交付形态大升级：**v1.8.1 → v1.9.0 / API 0.12.0**（`SonoraApp/0.12.0`）。
- **独立运行目录**：`Sonora-Piano-v1.9.0.zip` 内含裁剪后的官方 Python312 运行时 + 全量钢琴推理依赖、Transkun权重、BeatThis权重、应用源码/前端与本地原创示例；总计约1GB未压缩、实测压缩后大小/哈希见发布记录。它不是把含绝对路径的`.venv`压包，也不装Python/pip/Playwright/ONNX/吉他库。无新模型、无新推理算法。
- **一键启动**：根目录原生`Sonora.exe`（.NET Framework系统自带）调用`StartSonora.ps1`；自动寻找空闲端口（8765起）、设置`SONORA_PORTABLE_PROFILE=piano`/`TORCH_HOME=runtime\models`/离线环境变量，打开`#/app/piano`。同机再次点击复用已运行实例。`StartSonora.ps1`同时兼容源码`.venv`。
- **便携模块入口**：`transcribe_job._tool_command`在便携模式用内置`sys.executable -c`调用同一安装入口`transkun.transcribe:main`/`beat_this.cli:main`，避开venv绝对路径exe包装；只保留钢琴分支。验证真实15s钢琴UI任务全流程成功（Transkun→BeatThis!→staff/page→库/页面）。
- **不显示缺项/不引导补下载**：`web/app.js`检测便携标记后，工作台明确“离线钢琴便携版·开箱即用”，把吉他卡显示为不含此功能而不是缺组件；`/app/guitar`显示不含吉他转谱且无上传器；`/connect`、`/checkup`显示已内置无需体检/补下载；加载时自动同源`/api/v1/health`连接本地引擎，无需用户去连接页。API便携profile只返回ready的钢琴模式与2个已存在权重，特征`offline_piano_portable`/`no_setup_or_weight_download`，拒绝吉他任务；源码完整模式仍保留全部三板块/吉他功能。
- **兼容修复**：`build_staff`额外尝试`PUBLIC`/`PROGRAMDATA`的ASCII缓存，帮助中文Windows用户名环境；原有v1.8.1长音频/时长/圆角逻辑保留。
- **验收**：`web/portable_v190_test.py` **22/22**（便携API/UI/真实上传转谱/无外链请求/无缺项）；源码套件版本断言更新至0.12.0，详细见`logs/web/OFFLINE_PORTABLE_V190_VALIDATION.md`。发布文件、大小、哈希与解压另一路径的验收待记录于该报告。
- **最终公开（v1.9.0）**：公开源码提交`7e3384e…` tree`599cf79…`；remote main **`151841faa1059637179d29b1b0f1320930cfead0`**，tag对象`86b8cbe9…`→1518…；Release **494042750** latest，`https://github.com/Newbee-byte-web/sonora-score/releases/tag/v1.9.0`。新手便携资产 **925940809** `Sonora-Piano-v1.9.0.zip` **411,271,029B / 28,122条 / SHA256 `dd669a89df4ecbdfc2596926ce932f60c413e526e843bea7c2829428962699dd`**；源码资产925947253 `sonora-score-v1.9.0.zip`7,797,500B/217条/SHA `a85ae080…da694f`。最终ZIP逐条匹配build tree，CRC None；curl完整下载与本地一致。首次requests上传的损坏asset已删除并用curl重传，最终GitHub digest一致。Pages built1518… at2026-12-23T05:08:11Z，线上14,904B含v1.9.0/便携ZIP/无需Python；1440与390无溢出。最终解压全新目录原生Sonora.exe运行便携测试22/22真实钢琴95音任务，监听进程确认解压目录runtime python；源码回归piano26/engine50/env48/portability35/report26/bridge26/workbench78。正常8765重启API0.12.0完整模式ready2/2。记录`logs/web/OFFLINE_PORTABLE_V190_VALIDATION.md`、`OFFLINE_PORTABLE_V190_VERIFICATION.json`。限制：未商业签名、未在第二台实体机人工验收。

## 2026-12-22 晚 — v1.8.1：专注钢琴·10分钟长音频、音长精度、圆角卷帘（API 0.11.1，小更新）

- **小更新规则**：用户降低功能面要求，要求先专攻钢琴转谱；这是普通改进，按规则只升 v1.8.0→**v1.8.1** / API **0.11.1**（`SonoraApp/0.11.1`），没有升 minor。新增 features：`piano_long_audio_10min`、`piano_duration_refinement`、`piano_roll_rounded_visuals`。没有新增权重或依赖，不扩展工作台结构/吉他功能。
- **长音频 86% 失败根因已修**：真实用户181.160s（2177音/101小节）与227.906s（1707音/174小节）任务全部在 `build_staff` 失败（exit1/原生崩溃）。`_verovio_resource_path()` 依赖 `tempfile.gettempdir()`；系统temp不可用时退到含中文项目目录，Verovio字体加载失败（根因复现：`setResourcePath` False，字体/文本初始化报错）。新逻辑只考虑可写且纯ASCII的TEMP/TMP/LOCALAPPDATA缓存（可显式`SONORA_VEROVIO_DATA_DIR`），核对全部2680个字体/数据文件大小、临时目录复制后原子替换；失败时给明确原因。181s与228s原任务只重跑五线谱分别**8.7s/22.3s成功，17页**；没有再次改动/发布用户音频。
- **上限10分钟**：`MAX_DURATION_SECONDS`由旧的900s统一为**600s**，health `limits.maxAudioSeconds=600.0`、上传提示/超限失败文案/测试同步。真实**597.8s**钢琴长音频QA（原创钢琴公开示例循环拼接，仅ignored QA，不是新示例）全流程成功：1175音/245小节/50BPM，**总174.75s**（Transkun154.78s、Beat This!10.78s、staff5.27s、page0.52s；CPU时间随负载变化）。这个测试证明管线确实能走完接近10分钟；任意长音频/混音准确度不保证。
- **音长更贴近实际**：1）页面试听旧包络在note-off前60ms即开始淡出，改成保持音体至结束前12ms并在结束后18ms消噪；`data-playback-duration-refinement=full-body-short-release-v181`。2）`export_midi.py` 音符**时长取同一份实际/踏板感知卷帘的毫秒值**再量化到最近MIDI tick；onsets/pitch/velocity仍来自谱面，同音高再次起奏前必须截断。clean01 **1310/1513**（86.6%）在≤半tick（约0.75ms）内，剩余203为同音高重叠截断；旧版量化谱直接导出既独立吸附也不含踏板延音。3）`build_score.py` 钢琴量化时值改为从已吸附onset对相对时长取整，减少双舍入偏差（228s曲目平均绝对误差17.636→14.454ticks，约−18%），新增 `durationRefinement` 与qmap统计；吉他分支不变。
- **圆角清晰卷帘（钢琴）**：`roundedBlockPath`用原生`arcTo`真圆弧（旧`roundRect`上限3px），半径最高8px；正常音带圆角细描边、黑键轮廓更可见，当前音黄色柔光+圆角白色描边+浅色高光，键盘车道对比提高并加半秒细网格。移除钢琴当前音方形`strokeRect`描边。模板与重建官方/公开钢琴示例页同步；公共吉他示例也重导以回归共享MIDI/模板。
- **验证**：`web/piano_v181_test.py` **26/26**；`tools/browser_smoke.py` **110/110**；`tools/check_midi_export.py` **29/29**；`tools/practice_page_test.py` **84/84**；`tools/guitar_page_test.py` **35/35**；其余见`logs/web/PIANO_PATCH_V181_VALIDATION.md`与机器JSON。发布/测试具体事实于验收记录更新。
- **最终公开（v1.8.1）**：local staging `7d42e415…` tree `4a79d06c…`；remote main **`a1bce9d6f46d5beb9e9e7abef651c92d54df5d30`**、annotated tag对象`810575f9…`→a1bce…；Release **492885465**（latest）`https://github.com/Newbee-byte-web/sonora-score/releases/tag/v1.8.1`；唯一资产 **921771627** `sonora-score-v1.8.1.zip` **7,784,520B / 215条目 / SHA256 `2a2549f0d1daea68d702fab0285e81f71679150e8a41376023124a6480fd1edf`**，API digest与canonical下载逐字节一致。旧v1.8.0 Release与旧权重URL保留，本版未增权重。Pages built a1bce… at`2026-12-22T13:25:58Z`；线上14,207B含v1.8.1/10分钟/圆角，1440与390无溢出/JS错。最终ZIP解压freshDB8885 portability35/35、piano16/16（clean01生成段公开包按设计skip）、workbench78/78真实吉他UI；root全套回归见报告。证据`logs/web/PIANO_PATCH_V181_VALIDATION.md`、`piano_patch_v181_verification.json`。正常8765已重启为API0.11.1 ready2/2 maxAudio600，8884/8885已停。

## 2026-12-22 — v1.8.0：三板块工作台、钢琴/吉他独立、新吉他示例（API 0.11.0）

- **用户描述的大升级 → v1.8.0**（按新版本规则：以后普通改动仅+0.0.1；只有用户描述的大升级才+0.1.0）。工作台 `/app` 改为三板块入口：**钢琴转谱 / 吉他转谱 / 敬请期待**；第三板块可进入预告页，但无上传器/播放器、不创建任务。
- **钢琴/吉他分开不互通**：新增 `/app/piano`、`/app/guitar` 固定工作区；移除工作台 `transcriptionMode` 单选、全局模式持久值与模式选择器。`state.activeJobs={piano,guitar}` 各自独立轮询，草稿带 `mode` 并各自在 IndexedDB/local state 保存，最近谱面/统计/谱库按模式过滤（`/library?mode=piano|guitar` 页签）。吉他任务进行时切去钢琴看不到该任务/草稿；返回吉他仍保留进度。报告移除“用钢琴模式再转一次”，失败卡/`explain_job_failure` 移除跨模式回退，只给同工作区下一步。
- **新吉他示例**：`tools/build_guitar_demo_audio.py` 用已授权 CC-BY 原声吉他采样原创四小节 C–Am–F–G 指弹（80BPM、34个原拨弦、14.2s、`web/assets/sonora-guitar-demo.wav` 1,252,484B）。真实吉他流水线生成 `assets/sample-sonora-guitar.html` + `.mid`（108音、7小节、81.08BPM、C major、26个吉他采样），吉他工作台与吉他谱库显示“Sonora 吉他示例练习”；钢琴示例只留钢琴。
- **修复示例暴露的真实 bug**：吉他量化 same-pitch onset-collision 会按置信度丢掉一个重复音；raw roll 之前仍强求 sourceIndex 为0..N-1 permutation，导致任务整单失败。现在 `build_duration_variants` 仅映射保留的吉他音符，`build_score` 记录 overlapTrimmed/overlapDropped，`check_score` 允许并核对被有意丢掉的重复音。未改钢琴路径。
- **引擎/API**：SERVICE_VERSION **0.11.0**、`SonoraApp/0.11`，features 新增 `split_workbench`、`separate_piano_guitar_workspaces`、`guitar_demo_audio`；`engine_status` 模式徽章改“钢琴/吉他 · 独立工作区”，引擎页不再标“工作台当前选择”，强调只是基础连接/就绪诊断。无新增模型权重或Python运行依赖；SynthTab权重URL仍指向已验证的v1.7.0 release asset同哈希。
- **验证**：新 `web/workbench_section_test.py`（见 `logs/web/v180_workbench_split_test.log`）覆盖三板块、固定模式、两套示例真实播放、分离种子谱/草稿/任务/谱库、真实吉他 UI任务在钢琴区间继续轮询、无跨模式按钮、390px移动/reduced-motion；并更新 `engine_section/workbench/public_portability/smoke/bridge_smoke/ui_cancel/transcription_report/environment_check` 的入口与版本断言。发布记录：`logs/web/WORKBENCH_SPLIT_V180_VALIDATION.md`。

- **最终公开（v1.8.0）**：本地staging `12fc93d…` tree`00c1907…`；remote main **`42ed3378db6386a747a6d53972878ca29967f552`**，tag v1.8.0→`678e6e2e11f58fbec6ea671b88fb30cb022ee635`→42ed…；Release **492687319** latest target42ed…；ZIP asset921178833 `sonora-score-v1.8.0.zip` **7,734,554B / 212条目** SHA256 **`6a49738f22670ac0472e7a9a432ab8499e60654d8997ea615cdbdb41bdb8f736`**，canonical下载一致；ONNX asset921179305仍同哈希52a81db…（一键补全pin旧asset id920576395不变）。Pages built42ed… at2026-12-22T11:14:11Z；线上13,564B含v1.8/三板块/原声吉他原创示例/干净提醒，新截图435,712B sha72cbe…，1440/390无溢出/JS错。最终ZIP解压freshDB8886 portability35/35、workbench78/78（真实吉他任务）。另有engine50/50、env48/48、report26/26、repair23/23、general6/6、job12/12、smoke83/83、bridge26/26、cancel8/8、home50/50。证据`logs/web/WORKBENCH_SPLIT_V180_VALIDATION.md`与`workbench_split_v180_verification.json`。

## 2026-12-22 晚 — v1.7.0：原声吉他试听 + SynthTab 干净吉他直接弦品（API 0.10.0）

- **反馈驱动**：v1.6 吉他页实际嵌入的仍是 Salamander 大钢琴（按钮/音色也写大钢琴）；且旧路线只是 Basic Pitch 认音高后猜弦品，独奏仍会错把位/漏重复音，混合歌更差。本版直接换掉吉他试听和干净吉他识别器，并把“请尽量用较纯净的钢琴或吉他曲目”写进工作台提示、引擎卡、报告、README/API/发布说明。
- **真实原声吉他试听**：`assets/guitar/` 增26个 CC-BY3.0 吉他根音 MP3（Tone.js guitar-acoustic 12根 E2–C5 + FluidR3_GM acoustic_guitar_steel 14根 C#5–D6；2,369,934B；逐文件SHA256+commit+license 在 `manifest.json`/README）。`tools/build_page.py` 只给 guitar payload 嵌吉他库，piano仍 Salamander30根；build id因payload改变。模板吉他模式按钮“▶ 播放（原声吉他）”、credit “Tone.js guitar-acoustic / FluidR3_GM 真实吉他采样 · CC BY 3.0 · 不是原曲录音”，`data-audio-source=acoustic-guitar-samples`,`data-playback-sample-count=26`；Chrome 实际解码26个并排采样、`data-piano-scheduled>0`,`data-synth-scheduled=0`,可暂停。模板 `.reveal` 动画时序仅调整测试等待（无产品布局改动）。
- **SynthTab干净吉他直出弦品**：新增 `tools/synthtab_guitar.py`（官方 `yongyizang/SynthTab` commit6136f79… 的 `finetuned/GuitarSet.pt`，13,141,374参数；上游原SHA256 03c9486…）。FP32 ONNX权重 `synthtab_guitarset_fp32.onnx` **52,567,478B** SHA256 `52a81db20509f4c28f3177bf7ce96034952fb3eb090e24dd0d56e98010b308ae`，已安装产品缓存 `guitar_models/`，不随 ZIP/Git；用已有onnxruntime CPU。与Torch同输入标签100%一致/max概率差≤2.5e-5；ONNX约1.4s vs Torch2.69s同22s窗口（单次本机测，不保证）。int8更慢更不准被拒。预处理：22.05k/hop512/192bin CQT gamma0/bpo24、dB/80+1、9帧；输出六弦×(0–19品/静音)。解码默认 prob≥.30、≥4帧、平均confidence≥.50、填1帧同品空洞。`transcriptionEngine="synthtab_clean_guitar"`,`tabModel="SynthTab-GuitarSet"`，权重源/revision/SHA/参数/帧统计/onsetHelper在`guitar.synthtab`。
- **重复拨弦**：帧分类同品持续时无新类切换，用 Basic Pitch 原始事件仅作为同pitch同fret重复起音切点（helper onset.50/frame.30/min40ms/amp≥.20；分隔≥.12s），不新增/删改音高/弦品。原05探针F1 .9153→**.9744**（P.9661/R.9828，匹配57/57，弦品恰合75.9%→100%，59预测量/58参考；该轨可能在上游训练，仅集成校验）。权重由 `engine_repair` 的 `synthtab_weights` 约52.6MB 一键补全（Range/`.part`/SHA），guitar requirements15项、5权重总245,150,785B（233.8MB）。依赖锁没有新增运行包（ONNX Runtime此前已有；仅dev导出用onnx/ml_dtypes不入包）。
- **真实录音本地QA（非正式盲测/非用户原曲）**：下载GuitarSet `audio_mono-mic`/官方annotation到ignored QA（Zenodo3371780；录音CC-BY）。上游split依赖 `os.listdir` 顺序，本QA用archive-order/alphabetical两种可复现顺序重建并取两法都落在末两chunk的6首（3 comp/3 solo；真实弹奏含重复扫弦），仅本地QA不进包。v1.6 BasicPitch+TabSampler平均P/R/F1 **.9093/.7557/.8163**、弦品恰合56.5% → v1.7 SynthTab **.9376/.9351/.9359**、弦品恰合**99.6%**；逐轨F1 .8025→.9246/.6299→.8865/.9524→.9605/.878→.939/.88→.9485/.7548→.9565。F1 +.1196绝对；**不把它叫正式盲测/泛化保证**。v1.6原05轨不入此平均。
- **混合仍有限、明确建议干净曲目**：保留v1.6混音门槛≥97%以下回退（HTDemucs6s+其它五轨串音剔除+BasicPitch+TabSampler）；直接让SynthTab上分离后混音A/B只.538/.486 F1，更差，故只用于干净门。A/B v1.6 fallback .828/.732不变；不含糊地说v1.7解决任意混音。UI mode hint钢琴/吉他强调“请尽量找较纯净的...曲目”；每份报告首条limitation/piano提醒都明示。完整指标/限制：`logs/web/GUITAR_V170_VALIDATION.md`、`guitar_v170_validation_metrics.json`；旧混音记录加v1.7指针。
- **验收（本机）**：`tools/guitar_page_test.py` **35/35**（原声吉他按钮/credit/26样本解码/实际采样调度0振荡器/暂停）；最终 `SONORA_BASE=8879` freshDB `workbench_section_test.py` **83/83**（真实纯吉他作业`web_20261222_163053_6616`59音/报告/三视图/钢琴复跑/移动/reduced motion；全流程62.83s为CPU单次，不保证）；engine_section **50/50**、environment_check **48/48**（5权重/233.8MB/缺失4/5）、engine_repair **23/23**（fake3权重含Range/坏SHA）、public_portability **30/30**（模拟缺3权重含SynthTab）、workbench原先2个对齐检查因等待揭示动画时序过短改为1.1s后稳定（产品布局一致）。重建官方/示例钢琴页后browser_smoke/practice回归见出版记录。API **0.10.0** `SonoraApp/0.10`, features增`clean_guitar_synthtab`,`guitar_playback_samples`，README/README_web/API_CONTRACT同步。

- **最终公开（v1.7.0）**：远程 main **`f223019d6fc4a94b6302ac2957687eaf75fb9029`**、tree `369a072893ee55f926f8beb4c15ede814a5974f4`；annotated tag v1.7.0→tag对象 `dc7990d903c08fbc58ee8d978235886273b475d9`。Release id492500423（latest，target f223…），ZIP asset id920641558 `sonora-score-v1.7.0.zip` **6,199,450B** SHA256 **`403e8c6499c2fb9fd2dcf54e00c34d52315d1110ec7b48aa3676cb3b55e45528`**，205条目CRC通过；ONNX asset id920576395 **52,567,478B** SHA `52a81db…b308ae`，GitHub digest+canonical再次下载字节与本地一致。发布后真实空缓存一键补全首次直连github.com超时，修复为公开release-asset API/CDN优先+同哈希镜像/直连回退；实测临时缓存补全**137.4s**完成、Sha匹配、guitarReady。修好后main/tag/ZIP同版本原地更新（旧3e1ca33/a2cfc…被取代，ONNX资产保持）；`guitar_github_verification_v170.json`。Pages built f223… at2026-12-22T09:11:00Z；线上HTTP200含v1.7/SynthTab/请尽量找较纯净的钢琴或吉他曲目，新774089B截图SHA e01b…一致，1440/390无横溢/JS错。最终ZIP解压freshDB：portability30/30、workbench83/83（真实纯吉他job `web_20261222_164319_24cc`59音）、guitar_page34/34（该纯吉他预测无空弦音，条件空弦项跳过；根机混音页35/35）、最终修复版解压engine_repair23/23。记录 `logs/web/GUITAR_PUBLICATION_V170.md`。

## 2026-12-22 上午 — v1.6.0：混音吉他精度 + “现在怎么弹”（API 0.9.0）

- **反馈驱动**：v1.5 的吉他页六条弦列虽标了弦/品，但用户仍不清楚“现在按哪里、右手拨哪根”；且含人声/钢琴/鼓/贝斯的录音只取 HDEMUCS `other`，残留其它伴奏导致误音多。本版直接改这两点，不改钢琴模式。
- **六轨独立吉他轨**：`tools/guitar_isolate.py` 加载 Demucs 4.1.0 **HTDemucs_6s**（CPU，六轨 drums/bass/other/vocals/guitar/piano；HF repo `adefossez/HTDemucs-6s` revision `3c5ee475…`，权重 `5c90dfd2.safetensors` 54,885,744 B SHA256 `d2a1745f…`；不在 ZIP）。固定 `shifts=3, overlap=0.25, seed=0` 做时间位移平均。六轨能量占比 `guitar≥0.97` 时保留原始 `00_audio.wav` 走旧独奏阈值；否则把独立吉他轨写入 `30_guitar_isolated.wav`，以混音阈值 onset0.60/frame0.50/min58ms/confidence0.55 识别。`30_guitar_isolation.json` 与 `20_perf_primary.json.guitar.isolation` 记录模型/哈希/revision/能量/阈值/过滤明细；六轨能量入报告，`guitarFocus*`/`drum*EnergyShare` 仅兼容别名。
- **其它五轨同音高/起音证据剔除串音**：对六个 stem 同跑 Basic Pitch；若另轨同 MIDI pitch、起音差≤0.05s 的置信度≥吉他候选的80%，就从吉他候选剔除；剔除数与被剔候选（最多30）入报告；若会滤掉超过一半则安全回退未过滤并标 `safeguardFallback`（两探针未触发）。仅 guitar stem 交 TabSampler；其它 stem 不进谱。
- **更新模型修复/依赖**：guitar 状态要求 `demucs`/`huggingface_hub`/`safetensors` 与 `demucs6s_weights`（54,885,744 B），不再要求 HDEMUCS 权重；`engine_repair.WEIGHT_INFO` 增 HTDemucs_6s，同时列 HF mirror 与 canonical URL，保留 Range/`.part`/SHA256。实测临时空缓存一键补全7.0s、完整下载字节与SHA正确、两模式恢复 ready。`requirements.txt`/`requirements.lock.txt` 增 `demucs==4.1.0` 与其精确新依赖（huggingface-hub/hf-xet/httpx2/anyio/safetensors/julius 等），`.gitignore` 忽略 `.safetensors`。v1.5 已有 HDEMUCS 的用户需新增下载约52.3MB的 HTDemucs_6s 权重（引擎页一键补全）。
- **“现在怎么弹”**：`60_page/跟弹学习页_v2.html` 吉他卷帘上方新增 `#guitarCue`（钢琴隐藏），随 seek/播放更新：下一个音 → 当前音 → 然后下一音。逐音显示如“3弦·2品”/“1弦·空弦（0）”，明确“左手按住3弦（G）第2品（靠近品丝，不要压在品丝上）；右手拨响这一根弦”；0 说明左手不用按、右手直接拨；多个音按≥55ms起音群组列出左手同时按住/右手拨响（不把持续旧音误作新和弦）。指板金点/三视图仍用同一份弦品；报告/页面保留推荐按法非原指法、钢琴采样试听等诚实边界。
- **真实准确率对比（本地合成压力探针，非用户原曲/非留出泛化）**：同一公开 GuitarSet `05_Jazz1-130-D_solo_mic`（58参考音，22.15s）分别叠加入声/钢琴/鼓/贝斯。混音A：v1.5 HDEMUCS-other P/R/F1 **.507/.638/.565** → v1.6 **.828/.828/.828**，预测73→58、TP37→48、FP36→10；混合F1绝对+0.263（相对+46.5%）。更难B（换人声段、旋转钢琴相位、吉他降约2dB、伴奏更响）：**.441 → .732**（P/R .433/.448→.759/.707）。纯独奏自动分支吉他能量.99984，仍保留原音频，P/R/F1 **.900/.931/.915** 与 v1.5 相同。弦/品仍为推荐按法：混音A匹配音恰合35/48=72.9%、平均品误差1.27；不能说弦品准确率也显著提高。证据 `logs/web/GUITAR_MIXED_VALIDATION.md`、`guitar_v160_mixed_metrics.json`；任何录音效果仍可能更差。
- **复现性**：单次位移 seed0–5 混音A F1 .780–.852，显示位移抽签对边界音影响大；多位移2/3/4的固定试验 .824/.828/.817，生产选中性 seed0+shifts3。最终真实 API 混音任务 `job_20261222_111833_8d90f8`（`web_20261222_111833_1c44`）P/R/F1 .828、58音符、guitar能量.6188、guitar候选84→置信76→串音剔除18→58；全流程 CPU 48.81s（吉他阶段35.92s含3次位移6轨预测），仅本机计时。
- **验收**：`tools/guitar_page_test.py` 增 now/next/open-string cue断言后 **31/31**（纯吉他 job 与真实混音 job 都通过，含1440/390/320无横溢、三视图一致）；`web/workbench_section_test.py` **82/82**（最终确定性3-shift、重建页、报告六轨/阈值、真实上传→库→钢琴复跑→移动/reduced motion）；`engine_section_test.py`49/49、`environment_check_test.py`48/48、`engine_repair_test.py`23/23、`transcription_report_test.py`26/26、`transcription_general_test.py`6/6、`job_manager_test.py`12/12。重跑官方钢琴页 `browser_smoke.py`105/105、`practice_page_test.py`84/84，MIDI SHA256不变。API **0.9.0** `SonoraApp/0.9`，新features `guitar_mix_isolation`,`guitar_play_hints`。
- **产物/清理**：新增 `tools/guitar_isolate.py`、`logs/web/GUITAR_MIXED_VALIDATION.md`、`guitar_v160_mixed_metrics.json`；重建根 `dist/跟弹学习页_v2.html`/`docs/index.html`（新 buildId `5c6fbe8a2804`, 6,165,989B）与 `web/assets/sample-sonora.html`（buildId `13a50bea4f27`, 2,926,563B）；MIDI 原样。GuitarSet/合成混音/模型/测试曲目只在忽略的 logs/research 或曲目，不进公开 ZIP/Git。真实压缩包/发布证据另见发布条目。
- **最终公开（v1.6.0）**：远程 main **`4fa7158a2b37184f2e569c3d54b0ccdd309b91f2`**、tree `20dee007…`、31改动 (28M+3A)，annotated tag `v1.6.0`→`260221d817defc77d0216578d5c0b5bab4b5edaa`。Release <https://github.com/Newbee-byte-web/sonora-score/releases/tag/v1.6.0> id492216027，asset id919363171 `sonora-score-v1.6.0.zip` **5,590,923 B** SHA256 **`efbd75646afd3066bd8fbdf711108a06b90e2d2771383312c2bf5a69b419b102`**, 174文件CRC通过，GitHub digest及再次下载实际字节与本地一致。最终ZIP解压隔离 freshDB：portability30/30、workbench82/82、guitar_page31/31（workbench首台测试服末段登录等待超时但全部前置断言通过，干净第二台最终全过；详见发布记录）。Pages built `4fa7158a…` (2026-12-22T03:33:01Z)，线上1440/390无横溢/JS错，HTDemucs_6s、v1.6.0、现在怎么弹文字与新截图生效。证据 `logs/web/GUITAR_PUBLICATION_V160.md`、`guitar_github_verification_v160.json`。真实空缓存补全7.0s验证成功；根本地8765最终保持API0.9.0双模式ready。

## 2026-12-22 凌晨 — v1.5.0：转吉他谱（六弦品位 + 吉他三视图，API 0.8.0）

- **模式替换**：工作台原来的 `general`「多乐器 / 混合音乐（实验）」改为 **`guitar`「转吉他谱」**，不是新增第三模式。`transcriptionModes` / `TRANSCRIPTION_MODES` 稳定顺序为 `piano` → `guitar`；旧 `general` 任务不可再提交，旧 general 报告仍只读展示。API `SERVICE_VERSION` 0.8.0 / `SonoraApp/0.8`，health features 增 `guitar_transcription`、`guitar_string_fret`、`guitar_views`。
- **吉他聚焦音频**：独奏吉他判定为 drums<0.005 且 other≥0.98 时保留 `00_audio.wav`；混合录音改用 HDEMUCS 仅 `other` 声部 `30_guitar_focus.wav`（旧 general 的 bass+other+vocals 混音不再用于新吉他任务）。`separate_stems.py` 可写 `30_guitar_harmonic.wav` / `30_guitar_focus.wav` / `30_guitar_separation.json`。
- **真实音高 + 弦品推断**：新 `tools/guitar_transcribe.py` 用 Basic Pitch ONNX 吉他精度档（onset 0.70 / frame 0.40 / 最短 58 ms / 最低音符置信度 0.55）并过滤，随后调用 vendored MIT TabSampler（`tools/tabsampler`，保留 LICENSE 与来源说明）解码到标准调弦 E2–e4、0–22 品。`20_perf_primary.json` / `roll` 每音带 `string`、`fret`、`stringNumber`、`confidence`、`positionPosterior`、`alternatives`；`60_score_code.json.guitar.positions` 按 `eventId` 对齐。posterior 是 Sonora 预设下的未校准排序分数；按法是可演奏推荐，不是原演奏者金标。仅标准调弦、无变调夹；特殊定弦/变调夹/>22品不支持。
- **吉他量化**：`build_score.py` 在吉他模式把量化后同音高重叠裁短前音（同起音保留置信度高者），记录 `guitar.overlapTrimmed` / `overlapDropped`；不再因快速重复音让整任务失败。`build_duration_variants.py` 保留弦品、按原始时长生成 `guitar-raw`（无钢琴踏板）。
- **三视图吉他化**：`60_page/跟弹学习页_v2.html` 对 `transcriptionMode:"guitar"` 自动切换：tab 为「六线谱 / 吉他五线谱 / 吉他简谱」；卷帘 = 六条竖列（低E→高e）+ 音块内一品数字 + 底部 6弦×0–22品指板 Canvas 金色亮点；五线谱 = **单个 Treble8vb 吉他高音谱号（MusicXML clef-octave-change -1，谱面高写 +12）**，每音带 technical string/fret 及 `G2`=G弦2品的小字；简谱 = 实际发声音级数字/时值 + 每音弦品小签。吉他页隐藏钢琴左右手控件（不猜手别），试听仍为 Salamander 钢琴采样并明确标注不是真实吉他音色。piano 模式路径保持原样；新模板已重建正式 `dist/跟弹学习页_v2.html` / `docs/index.html`，`browser_smoke.py` 105/105、`practice_page_test.py` 84/84。
- **公开诚实指标（不是泛化承诺）**：在一条公开授权的 GuitarSet 音轨 `05_Jazz1-130-D_solo_mic`（本地 QA，不进公开包）上，58 个参考音 / 60 个输出音，pitch P 0.900、R 0.931、F1 0.915（±50ms/±半音、不看 offset）；匹配 54 音的弦/品**恰合 41/54=75.9%**，平均品误差1.13。Sonora 按法预设在这同一条轨上选定（原上游 clean 权重仅4/54），故弦品是**同轨非留出**结果；不要当成任意录音的保证。详见 `logs/web/GUITAR_MODE_VALIDATION.md`、`logs/web/guitar_accuracy_metrics.json`。另评估过 MIT cascaded HCQT+Mel CRNN（fold5）但同轨仅~0.55 帧级 F1、漏清晰音，未发布其 checkpoint。
- **验收**：新 `tools/guitar_page_test.py` **26/26**（1440/390/320 无横溢、吉他谱号/弦品标签、六线卷帘/指板、简谱弦品逐音一致、手别隐藏、钢琴采样诚实说明、无 JS 错）；真实浏览器 `web/workbench_section_test.py` **82/82**（隔离8877 DB：全曲吉他上传→完成→报告→三视图→谱库→钢琴复跑→关闭测试任务→移动端/reduced motion）；`engine_section_test.py` 49/49、`environment_check_test.py` 48/48、`engine_repair_test.py` 23/23、`transcription_report_test.py` 26/26（legacy general 报告兼容）、`transcription_general_test.py` 6/6（未知模式拒绝改用 `kazoo`）、`job_manager_test.py` 12/12、fresh DB `smoke_test.py` 83/83。`node --check web/app.js` 与 py_compile 通过。
- **测试与清理**：新增 `tools/guitar_page_test.py`、`logs/web/GUITAR_MODE_VALIDATION.md`；研究用 Eren 模型代码与权重仅留 `logs/web/research`，根 `tools/guitar_model/` 已删除，不进公开包；未把 GuitarSet 原音频/标注/下载权重放入发布 ZIP。
- **最终公开（v1.5.0）**：远程 main commit **`ac948157727bc7f1e33bee16262ad016b6c6d0a1`**（tree `a1b54116…`，94 个改动；因直接 git HTTPS 多次被重置，通过认证 GitHub Git Data API 上传 blob/tree/commit，fast-forward main），annotated tag `v1.5.0` → `02e358dabb39a08d33eedda2cfd4ce6339ba0d26`。Release <https://github.com/Newbee-byte-web/sonora-score/releases/tag/v1.5.0> id492151788，asset id919072519 `sonora-score-v1.5.0.zip` **5,571,116 B** SHA256 **`f6a5820891f65f294e48100579c724a854bcb5698eff0d94ca696e8e8658a8d1`**，171文件、CRC `testzip()` 通过、GitHub digest 与本地/下载实际字节一致。解压隔离包 fresh DB 实测 portability **30/30**、workbench **82/82**、guitar_page **26/26**。Pages最新 build built at `ac948157…`（2026-12-22T02:22:49Z），线上1440/390无横溢、新转吉他图文与截图生效（截图 SHA256 `d35d426d…`）。证据：`logs/web/GUITAR_PUBLICATION.md`、`guitar_github_verification.json`、`release_v150_*` 日志。

## 2026-12-21 晚 — v1.4.1：公开包异地使用修复（内置原创示例 + 模型权重一键补全）

- **复现**：解压公开 `sonora-score-v1.4.0.zip` 到隔离目录、用 fresh DB / 空 Torch 缓存启动。真实浏览器确认：工作台 recent player 音频 `assets/one-night-preview.mp3` 404；示例卡的“打开跟弹页/MIDI”指向 `../dist/跟弹学习页_v2.html` / `.mid` 404；引擎页测试连接成功后显示 0/2 模式就绪，缺 Beat This! + HDEMUCS，但页面没有任何补全/修复动作。
- **公开包真正可用的原创示例**：新增 `tools/build_public_demo_audio.py`，自作曲 4 小节 100 BPM C 大调短句，由仓库 CC-BY Salamander 钢琴采样合成（无商业原曲录音）；真实 Transkun + Beat This! 流水线得到 24 音 / 5 小节 / 11.8s（拍号等仍为模型估计）。发布 `web/assets/sonora-demo.wav` 1,040,804 B、`web/assets/sample-sonora.html` 2,907,621 B（最新练琴模板、内嵌 MIDI）、`web/assets/sample-sonora.mid` 338 B；`sample-roll.png` 换成新示例页截图。`SAMPLE_PROJECT` 改成“Sonora 示例练习 / Sonora 原创示例”，localStorage 里 v1.4.0 的旧示例自动迁移；工作台、谱库、主页 hero 按钮/统计、authStory、库顶 MIDI 链接全部改用内置示例或去掉 One night 残留，不再引用未发布的 `../dist/跟弹学习页_v2.*`。保留作者本机 `one-night-preview.mp3` 但不再是内置示例，公开发布包不包含它。
- **模型权重一键补全（API 0.7.0，`SonoraApp/0.7`）**：`web/engine_repair.py` + `GET/POST /api/v1/engine/repair`（需登录；health features 增 `engine_repair`）。只处理自动权重：Beat This! 81,058,141 B（官方 `cloud.cp.jku.at` final0.ckpt）+ HDEMUCS 334,697,255 B（`download.pytorch.org/torchaudio`），固定 URL、流式进度、`.part` + HTTP Range 续传、字节数 + SHA-256 校验、幂等运行、后台线程；GET 返回 `idle|running|completed|failed|needs_installer|ready`、`targets`、`completedBytes/totalBytes`。缺依赖/包内权重时 POST 409 `needs_installer` 并保留中文安装器说明，不假装能装。
- **引擎页修复 UI**：0/2 时显示 “MODEL WEIGHT REPAIR” 横幅、两个权重名称+大小（77.3 MB / 319.2 MB）、“一键补全 2 项权重”按钮；运行时进度条/百分比、按钮禁用、每 800 ms 轮询、离开页面不丢服务端任务；完成自动重新 `testConnection`，卡片变 2/2、横幅变“模型权重已补全”。环境体检 `_WEIGHT_FIXES` 增加“可在转谱引擎页点一键补全”。响应式 390/600 规则。
- **测试**：新 `web/engine_repair_test.py` **23/23**（本地假 HTTP、启动/进度/完成、中断 `.part` Range 续传、掉线自动 Range 续传、坏 SHA 不落盘、manuals→needs_installer、ready no-op）；新 `web/public_portability_test.py` **30/30**（内置示例真实播放/暂停、无旧死链、示例 HTML/MIDI/WAV 200 且有练琴面板；模拟缺失权重的一键→进度→完成→自动2/2；401边界）。真实空 Torch 缓存的浏览器补全下载与结果、回归结果见 `logs/web/ITERATION4_1_PUBLIC_PORTABILITY_VALIDATION.md`、`logs/web/live_repair_probe.txt`；`engine_section_test.py` / `environment_check_test.py` 版本断言更新为0.7.0，`workbench_section_test.py` / `home_section_test.py` 的示例标题/音频源更新。
- **最终公开（v1.4.1）**：main/tag 最终 commit **`a3e5f9a0f09aaf072c02a2183b398fffec632568`**（前一个代码提交 `7f65203a…`，随后只刷新公开介绍页工作台截图）。Release <https://github.com/Newbee-byte-web/sonora-score/releases/tag/v1.4.1>，asset `sonora-score-v1.4.1.zip` **5,235,261 B**，GitHub digest / 本地 SHA256 **`79a459ea6f1e0833d2b29a9177ba3f7b4d8683730f0491414ba8eb5a34ae357b`**，106 个文件，`testzip()` 通过。Pages API built at a3e5f9a、`2026-12-21T13:05:38Z`；线上1440/390无横溢、新文案与608,025 B新截图均生效。最终 ZIP 下载解压后的 0.7.0 服务通过 `public_portability_test.py` **30/30**。细节：`logs/web/ITERATION4_1_GITHUB_PUBLICATION.md`、`logs/web/github_verification_v141.json`。

## 2026-12-21 晚 — 迭代 4：练琴体验（变速、倒计时、节拍器、A-B 循环、暂停续播）

- `60_page/跟弹学习页_v2.html` 新增 **练琴设置** 面板。速度滑条范围 **30–100%**、5% 步进，上方五个可点速度点 **30/50/70/85/100%**，减速不改音高；WebAudio 调度与 `nowTime()` 同时按速度换算，播放中改速会从当前歌曲时间重排，不会回零。
- **3-2-1 倒计时** 默认开启：大号居中遮罩显示 3→2→1，倒计时期间走时保持不变；倒计时中再按播放按钮可取消并停在当前续播点；开始/继续均生效，A-B 循环回跳不重复倒计时。可关闭。**可选节拍器** 默认关：按 `score.beatTimes` 轻响、`beatPositions===1` 为第一拍重音；开关时若在播放会立即重排；`data-metronome-scheduled/accents` 记录真实调度的拍数/重音数。**A-B 循环**：分别按当前位置设 A/B 或清除；B 需晚于 A 至少0.2秒（B先于A、距离过短有中文提示）；到 B 回 A 继续、显示已循环次数，音频/节拍器的调度被截到B内；清除后立即恢复全程。**暂停后就近续播**：暂停时在所选练习模式内寻找±1.25秒内最近的实际音符起音，并在面板下提示；继续时从该起音开始（初次播放仍从0开始，拖动进度条不套用）。
- **左右手练习：不猜、准确度优先。** 审查当前转谱链路：`20_perf_primary.json` 无手别字段，演奏/导出 MIDI 单轨单通道，`60_score_code.json` 的 `split:null`、`handNote` 声明未知、`code` 的 hand 全空，`eval/gold` 也没有手别金标；因此不能确认左右手，未采用音高阈值等启发式冒充。新模板始终公开显示“练习模式 双手/左手/右手”与原因“手别未知”，L/R 锁定。底层接好 **完整手别门槛**：只有全部音符都有 `L`/`R`（无缺口）才解锁；单手会真正过滤卷帘、键盘、声音调度、活跃计数与续播锚点；部分标注仍锁定。人工合成的“全量/部分手别”测试副本验证了解锁、左右手分别只调度11/84音、2.5s活跃计数1/5/6、左手模式续播锚点选左手起音2283ms而非右手1226ms、部分数据保持锁定；该合成阈值只用于测试，不是识别模型。五线谱/简谱保留完整谱面参考，不做不可靠的手别隐藏。
- 默认无手别时页面说明取代原先“整组隐藏”的旧策略，明确告诉用户为何不能单手练；`data-hand-data/coverage/filter` 可见。
- 新增 `tools/practice_page_test.py` **84/84 PASS**：真实UI默认值、速度点位置/步进、3秒倒计时（2.98s实测）/取消、暂停锚点与就近续播、100%≈1.00x、50%≈0.51x、35%内部档、无跳变重排、节拍器21拍/11重音、A-B验证/循环≥2次/清除、1440/820/390/320无横溢与单列、全量/部分手别门禁。`tools/browser_smoke.py` 改成兼容新旧模板并加 `--id`（旧页仍走旧逻辑）：新模板 clean01 副本 **105/105 PASS**、未改的正式页 **105/105 PASS**。`web/workbench_section_test.py` **82/82 PASS**（隔离 8877 新库，真实通用转谱任务完成并写出新版页面；将最后一个 reduced-motion 登录等待由15s放宽到30s以消除偶发等待）。Node语法/py_compile PASS。截图 `logs/web/66-practice-desktop.png`、`67-practice-mobile.png`、`68-practice-countdown.png`、`69-practice-loop.png`、`70-practice-hands-full.png`（合成手别测试页）、`71`–`73`；报告 `logs/web/ITERATION4_PRACTICE_VALIDATION.md`。
- 边界：本轮只改模板/测试/文档，服务 API 仍 **0.6.0**；不更改受保护正式成品 `dist/跟弹学习页_v2.html` / `docs/index.html` 的原字节。既有旧谱页不会自动改写；**新转谱与重跑生成的新页面**才使用新模板。本地演示页 `dist/练琴体验演示_v1.4.html` 由同一新模板和新 clean01 数据副本构建（仅本地）。
- 最终公开：main commit **`6031b4acddbd8a672a9a5dd9b295be24d27e0d82`**；Release <https://github.com/Newbee-byte-web/sonora-score/releases/tag/v1.4.0> 的 `sonora-score-v1.4.0.zip` **2,676,533 B**、SHA256 `e8c372ac89bcdaeb1405df9b9301e7b93bb497eedd8eaa29eb76d4e188310d9e`（下载字节/SHA 一致）。本机 Git 原生 `archive --format=zip` 曾生成 `A4.mp3` 单条压缩坏条目，已弃用并改从同 commit tar 用 Python 重压，112 条目 CRC 全部通过后上传；不含本地演示或用户数据。Pages build `built 6031b4a…` 于 2026-12-21 11:51:47Z 完成，线上1440/390无横溢、无失败请求并含 v1.4.0/练琴文案，截图 `logs/web/75-pages-live-iteration4-*.png`。发布说明 `logs/web/ITERATION4_GITHUB_PUBLICATION.md`。

## 2026-12-21 晚 — 迭代 3：一键安装 + 中文环境体检

- 新增 **`安装Sonora.cmd`**（包装 `InstallSonora.ps1`，兼容 Windows PowerShell 5.1）：检查 Python 3.12 → 创建/修复 `.venv`（坏 venv 改名备份，不静默删除）→ 安装 CPU 版 `torch==2.4.1+cpu` / `torchaudio==2.4.1+cpu` → `pip install --no-deps -r requirements.lock.txt` → 只读检测模型缓存、端口 → 自动启动并打开 `#/checkup`。服务已在运行会直接打开；默认端口被别的程序占用会在邻近找空闲端口；`-CheckOnly -NoOpen -NoPause` 可只体检。`StartSonora.ps1` / 旧 `启动Sonora.cmd` 的缺 .venv 提示也指向安装器。
- 修复真实安装阻断：`requirements.lock.txt` 第 88 行隐藏 U+FEFF（`﻿absl-py==2.5.1`）使 pip 报 `Invalid requirement` 并让安装器在第 3 步失败；已移除，重新运行 `pip install --no-deps -r` exit 0。新增回归断言。
- 新增只读 **`web/environment_check.py`** 与 **`GET /api/v1/checkup`**（公开、不要求登录，API **0.6.0** / `SonoraApp/0.6`）：返回 `summary{status:ready|attention|blocked,title,detail,blocking,warnings,readyModes,totalModes}`、环境快照（Python/venv/平台/CPU/磁盘/安装器存在，无绝对路径）、基础检查 `checks[]`、按模式 `modes[].requirements[].ready/fix`、模型缓存 `cache.items` 与 `recommendations[]`。区分缺失依赖（阻断，关闭服务后跑安装器）与缺失可自动下载权重（提醒：Beat This! 约77MB / HDEMUCS 约319MB，首次使用时下载）。只读检查不启动推理、不下载权重、不改文件。
- **环境体检页** `#/checkup` 顶栏第五项：中文健康报告、2/2模式就绪与4/4权重缓存、2/2中心；基础环境（Python/.venv/磁盘/当前服务端口）、按模式全部要求和中文“怎么修”、模型缓存清单、下一步建议、刷新按钮；“需要修复”时缺失项自动展开并以黄色提醒。桌面1440、390手机均无横溢；API 503/旧服务时显示可读错误，不白屏。
- 新 `web/environment_check_test.py` **48/48 PASS**：真 API 结构/无路径/版本0.6.0、ready页、刷新请求、390布局、模拟缺 ONNX 依赖+HDEMUCS 权重的 blocked 页、attention-only、503错误、PowerShell AST/执行 CheckOnly/中文 `安装Sonora.cmd` wrapper、已运行幂等、requirements BOM 回归。
- 真实安装器验证：`安装Sonora.cmd -Port 8899 -NoOpen -NoPause` 走过五步（已有 `.venv` 与 CPU torch 时跳过重复装）成功启动8899，health=0.6.0、checkup=ready/2/2/4-of-4；随后停止测试实例。修复还包含 `bridge_server` 控制台“Open”提示显示真实端口。回归 engine **49/49**、home **50/50**、report **26/26**、workbench **82/82**、smoke **83/83**、job_manager **12/12**、general **6/6**；node/py_compile PASS。截图 `logs/web/60-environment-checkup-desktop.png`、`61-environment-checkup-missing.png`、`62-environment-checkup-mobile.png`；报告 `logs/web/ITERATION3_INSTALL_CHECKUP_VALIDATION.md`。同步 GitHub 仓库并发布 v1.3.0。
- 最终公开：main commit `ec0752d8ab0f474d4071d3d8eb0103b2505bcd56`；Release <https://github.com/Newbee-byte-web/sonora-score/releases/tag/v1.3.0> asset `sonora-score-v1.3.0.zip` 2,661,977 B SHA256 `4adc78392cf35892cf63bb146324430e0554186123947e1b61c971c17fdbfce7`（GitHub 下载复核一致）；Pages build `built ec0752d…` 于 2026-12-21 10:13:47Z 完成，线上1440/390无横溢、无失败请求，v1.3.0/安装器/环境体检文案在线；截图 `logs/web/64-pages-live-iteration3-*.png`。

## 2026-12-21 晚 — v1.2.1 小修（v1.2.0 发布后）

- 修复 `POST /api/v1/jobs/{jobId}/rerun` 未登录 401 时未消费 JSON body 却仍允许 HTTP/1.1 keep-alive 复用连接的问题：在该拒绝分支显式 `self.close_connection = True`（`web/bridge_server.py`）。隔离 8877 重启后 `web/transcription_report_test.py` 仍 **26/26 PASS**，日志不再出现 `Bad HTTP/0.9` 残留 JSON；node/py_compile PASS。无界面/API 版本变化（仍 0.5.0）。
- 公开 main 最终 commit `9341eac3ea1a8e22e20cd625b5ec3bad03af0cca`；补丁 Release [v1.2.1](https://github.com/Newbee-byte-web/sonora-score/releases/tag/v1.2.1) asset `sonora-score-v1.2.1.zip` **2,638,928 B** SHA256 `7df73c015a049e8f7e45a38bef7416431cad3502985a64cb23f40d1aee16d345`（下载复核一致）；GitHub Pages 已从此 commit rebuild（built 2026-12-21 08:44:51Z），线上桌面/390 复查无横溢、无 console error、无失败请求。此前 v1.2.0 首版 release 保留在仓库历史。

## 2026-12-21 晚 — 迭代 2：首页滚轮翻卡 + 通用转谱报告 / 失败指引

- **首页 Hero 翻转触发改为滚轮**：`pointerover/pointermove` 的 0.45s hover-intent 逻辑移除；鼠标在 `.hero-deck` 上时滚轮向下翻到结果面、向上翻回正面。4 个常量阈值 48、260ms 方向重置、480ms 防连翻；仅会改变当前朝向的滚轮 `preventDefault`，翻到背面后继续同向滚轮正常滚页面；移出不再自动翻回。首页增加“鼠标停在卡片上，滚动滚轮翻到结果面”的提示；`prefers-reduced-motion` 不旋转，直接互换正/反面可见性。`home_section_test.py` 更新并扩至 **50/50**。
- **结构化转谱报告**：`transcribe_job.py` 新增 `build_rhythm_report`，成功结果写 `result.report`（schemaVersion 1）：模式/引擎、`inputAudio`（实际选择 `00_audio.wav`/`30_general_mix.wav`、是否去鼓、鼓能量占比与阈值、源能量 share）、总/分阶段耗时、音符/小节、BPM/调性、`rhythm{status,isRegular,usedFallback4,timeSignatureSource,warnings,observedBeatCount,inferredBeatCount,...}` 和限制；`finishJob` 随谱项目保存 report+sourceJobId（通过 `/api/scores` 持久化）。谱库完成卡与最新最近卡有“转谱报告”按钮。
- **报告弹窗**：固定“实验模式：输出的是钢琴缩谱初稿，不包含鼓谱。”及限制；节奏与拍号（含不规则/近似警告）提前到数据事实前；10 项事实、可展开的阶段耗时/HDEMUCS 源能量/原始拍号说明；桌面/390 无横溢。修复弹窗打开时自动聚焦底部按钮导致滚动到底部：报告标题 `data-modal-autofocus tabindex=-1`，`openModal` 优先它，顶部 warning 首屏可见。
- **明确失败提示**：新增 `explain_job_failure(message, stage, mode)` → `failure{code,title,hint,stage,suggestedMode}`；worker 错误写 `job.failure`（保留 `error`）；涵盖无有音高声部、HDEMUCS、Basic Pitch、Transkun、节拍、音频过短/过长/不可读、量化空、MIDI 导出、成谱构建、内部错误和通用兜底。失败卡显示具体标题、原始错误 + 下一步 + 再试一次/改用钢琴模式再试/查看最近转谱日志/收起保留草稿；前端提交/轮询 401/404/断连也补 failure。
- **原音频钢琴复跑**：新 `POST /api/v1/jobs/{jobId}/rerun`，只允许本人 ready 任务，校验模式，服务端复用 `曲目/<scoreId>/00_audio.wav`（否则 `00_source.*`）创建新 job/score，记录 `rerunOf/reusedAudio/sourceFilename`。报告按钮触发后回工作台，以 piano 模式显示进度，可取消；不修改原任务或报告。API 版本 **0.5.0**（`SonoraApp/0.5`）。
- 验收（隔离 8877）：`web/workbench_section_test.py` **82/82**（真实 general job→报告事实/告警/模态框→真实 piano rerun→取消）；`web/home_section_test.py` **50/50**；新增 `web/transcription_report_test.py` **26/26**（含用真实 41_structure 生成的不规则回退报告 UI 告警渲染）；`web/engine_section_test.py` **49/49**；`web/smoke_test.py` **83/83**；`web/job_manager_test.py` **12/12**；`web/transcription_general_test.py` **6/6**；node/py_compile PASS。截图 `logs/web/53-general-transcription-report.png`、`54-piano-rerun-from-report.png`、`55-general-transcription-report-mobile.png`、`56-general-failure-guidance.png`、`57-general-rhythm-fallback-report.png`；报告 `logs/web/ITERATION2_REPORT_AND_WHEEL_VALIDATION.md`。GitHub main commit `65fe672…`，Release [v1.2.0](https://github.com/Newbee-byte-web/sonora-score/releases/tag/v1.2.0) asset `sonora-score-v1.2.0.zip` 2,638,849 B SHA256 `f7be428a0e14a4de155796b029d787127cd5df58770833d6f452baace57b6f58`；Pages built 该 commit 并线上验证。

## 2026-12-21 下午 — 迭代 1：转谱引擎页（连接页升级）

- `#/connect` 从「模型连接」升级为「转谱引擎」：顶部两张引擎卡展示 **钢琴独奏** / **多乐器·混合音乐（实验）** 的引擎、适用音频、当前工作台模式与真实就绪状态（待检测 / 已就绪 / 缺少组件）；连接 ID 明确为 `transkun-2+beat-this`（两模式共用，不是模式）。“测试连接”成功后变成“重新检测”，结果逐模式写入 `state.connection.modes`。
- 新 `web/engine_status.py` 只查安装包与权重文件，不导入模型/不启动推理：health 版本 **0.4.0** 的 `transcriptionModes[]` 增 `ready/missing/requirements`（本机 piano 7/7、general 11/11）；新增 `engineCache`（4 个权重，472,394,818 B = 450.5 MB）和 `engineProbe`（检测方法/时间），不返回本机绝对路径。健康检查仍走真实 `GET /api/v1/health`，空 Torch Hub 会使对应模式 `ready:false` 并列出缺项。
- 页面新增“模型缓存与本地诊断”：4 个权重（Transkun 2 53.8 MB、Beat This! 77.3 MB、HDEMUCS 319.2 MB、Basic Pitch ONNX 225 KB）的占用/就绪，另有 `GET /api/v1/engine/log`（登录、按当前账号过滤、最近一条有日志任务尾部最多 16 KB）的“查看最近转谱日志”弹窗，日志内容全部文本转义；未登录 401，新账号无日志 404。
- `startTranscription` 增加前置拦截：当前模式 `ready:false` 时不发 `POST /api/v1/jobs`，说明缺的具体组件并保留草稿、引导回转谱引擎。工作台侧栏旧 `MODEL LINK` → `TRANSCRIPTION ENGINE`，旧「模型连接」文案、只提 Transkun 的提示全部更新。
- 新 `web/engine_section_test.py` **49/49 PASS**（隔离 8877）：API 形状/空缓存/401/404、页面待检测→已就绪、模式标记跟随、重新检测、缓存 450.5 MB、真实日志弹窗、390 单列、模拟缺 HDEMUCS 的缺组件态与零 POST 拦截。回归 `smoke_test.py` **83/83**、`home_section_test.py` **40/40**、`workbench_section_test.py` **57/57**、`job_manager_test.py` **12/12**，node/py_compile 通过。详见 `logs/web/ITERATION1_ENGINE_ROOM_VALIDATION.md`，截图 `logs/web/49..51-engine-section-*.png`。
- 同步操作：main 本地服务重启到 0.4.0。本轮仅改 web 连接页/API 引擎探测与诊断日志，不动转谱模型、转档流水线或数据库 schema。同步 GitHub 仓库并发布 v1.1.0。

## 2026-12-21 下午 — GitHub 公开发布

- Published the sanitized source snapshot to <https://github.com/Newbee-byte-web/sonora-score>
  and created release `v1.0.0` with asset `sonora-score-v1.0.0.zip`
  (2,599,821 bytes, SHA256 `70de6758b6d9a821627b2da92e21ad242f5cdc71c512fc7cc3818c124c8ba390`).
- Added a responsive static GitHub Pages introduction at
  <https://newbee-byte-web.github.io/sonora-score/>. It explicitly says GitHub Pages is only an
  intro and the actual app runs locally at `127.0.0.1:8765/web/`.
- Public package excludes `.venv`, model weights, `logs`, SQLite, user audio, the One night
  original MP3, generated One night pages and all `曲目/` data. It includes source/tools, the
  60_page template, CC-BY Salamander samples, public README/installation instructions and the
  project landing page. `曲目/README.md`, `dist/README.md`, `logs/README.md` document the
  excluded runtime directories.
- `web/app.js` + `web/styles.css`: if `web/assets/one-night-preview.mp3` is missing (as in the
  public package), the workbench preview button is disabled with an explanatory caption instead
  of emitting repeated error toasts. Normal local playback is unchanged and was rechecked.
- Final public checks: GitHub Pages fetch 200 with title/screenshot loaded and no horizontal
  overflow at 1440px; release asset re-downloaded with matching SHA256; staged clean package
  booted on an isolated port, demo login worked and missing preview audio degraded gracefully.

## Unreleased — 2026-12-21 午间（Sonora 工作台板块精修 + 通用转谱）

### Added / Changed

- Workbench alignment: the big upload panel and the right `MODEL LINK` / `YOUR SOUND` stack now
  share the same top and bottom edges at 1440px; the two right cards are equal height. The flex
  layout also stretches them when a job error/cancel panel makes the left column taller.
- “最近的谱面” now pairs two different tiles instead of two score cards: left is a large,
  luminous One night **play button** that plays `web/assets/one-night-preview.mp3` (a copy of
  clean01's `00_source.mp3`, same SHA), shows time/progress, and on play emits slow colored
  note glyphs (`.flying-note`, 3.6–6.7s drift, small ongoing top-ups). Pause/resume works,
  leaving the route pauses the audio and clears the note timers; reduced-motion plays audio with
  no fly effects. Right is now only the **latest user-generated score** (newest first), with an
  empty-state before the first one; the sample no longer appears as a generic recent score.
- Workbench **transcription mode picker** (`state.transcriptionMode`, posted as
  `transcriptionMode`): `piano` (default, Transkun 2 + Beat This!) or `general` (experimental
  HDEMUCS drum separation → Basic Pitch 0.4 ONNX instrument-agnostic recognition → same
  Beat This!/quantizer/staff/MIDI/player pipeline). When HDEMUCS finds drums below 0.5% of source
  energy the general path uses the original audio; otherwise it uses the drum-free harmonic mix
  `30_general_mix.wav`. General results use `durationMode:"general-raw"` (empty pedal list) and
  record `result.general` source-energy/separation stats. UI steps/footer and library badge
  (`通用转谱`) reflect the mode. General mode is a best-effort piano-reduction draft; it does
  not output a drum score and does not claim arrangement-level accuracy.
- Real non-piano probe: a 5.33s solo trumpet clip (librosa example) reached 72% but exposed
  another blocker: Beat This! emitted irregular beat positions `1,1,1,1,2,3,4,5`, and
  `build_structure.py` aborted with `unexpected beat position count: 5`. It now falls back to an
  approximate 4/4 grid, writes an explicit “irregular … fallback 4/4 grid is approximate”
  `timeSignatureSource`, and continues. The trumpet run then completed with 12 notes / 4
  measures. Normal repeating 1..4 beat paths are unchanged. New
  `web/transcription_general_test.py` **6/6 PASS** covers this fallback and unknown-mode rejection.
- **Root cause of the user's three failed attempts fixed**: every 4-minute job had reached 92%
  “MIDI 导出” and thrown `UnicodeEncodeError: 'latin-1'` from mido metadata for the Chinese title
  `风吹心散   梦恋`. `tools/export_midi.py` now retries with `MidiFile.charset='utf-8'` only on
  that error; canonical ASCII/Latin-1 bytes stay identical. One old failure's export and player
  page were rebuilt (`dist/jobs/web_20261220_115104_467a.html`, 1091 notes, 12 staff pages).
- New dependencies: `basic-pitch==0.4.0` (installed with `--no-deps`; ONNX backend only, no
  TensorFlow), `onnxruntime==1.32.0`, `librosa==1.0.1`, `resampy==0.4.3`, `scikit-learn==1.10.0`.
  HDEMUCS is the already-installed torchaudio 2.4.1 pipeline; its ~319 MB checkpoint lives in
  the normal torchaudio cache and is downloaded on first use.
- New `web/workbench_section_test.py` **57/57 PASS** on an isolated server:
  equal-height blocks, sample/generated recent tiles, real audio time/progress, note drift
  animation duration, pause/resume, route cleanup, mode persistence, a real general-mode UI job
  with a Chinese title, library sync, mobile 390 layout and reduced-motion behavior.
- Regression: `web/smoke_test.py` **83/83**, `web/home_section_test.py` **40/40**,
  `web/bridge_smoke_test.py` **26/26** (real piano Transkun), `tools/check_midi_export.py`
  **24/24** (new Chinese-title round-trip; canonical SHA still
  `0423349570533bb047433d9b1a8af539e7228bf0b61f8b698b76a2212e4c6f15`). A synthetic
  piano+percussion 15s mix exercised `general` with `drumSeparationUsed:true` (drum share 6.9%)
  and produced 154 notes; a Chinese-title general UI job produced 155 notes; the real trumpet run
  produced 12 notes. Evidence/report:
  `logs/web/WORKBENCH_SECTION_VALIDATION.md`, screenshots `33`–`41`, logs `workbench_section_test.txt`,
  `general_e2e_probe.txt`, `general_drums_probe.txt`, `general_trumpet_probe.txt`.
- Scope: section 2 is workbench-only UI + transcription job/API additions. Login/register were
  confirmed fine by the user and untouched; homepage, auth and protected official pages were not
  modified. Next recommended block: model-connect page copy still describes Transkun only.

## Unreleased — 2026-12-20 午间（Sonora 首页板块精修）

### Added / Changed

- Homepage navigation slightly enlarged: 82px (was 74), brand mark 35px, nav font 14px,
  nav avatar 42px; mobile menu button 42px. Still no horizontal overflow at 1440px / 390px.
- Hero console is now a two-face 3D flip card triggered by hover intent (corrected from the
  initial automatic loop, then from immediate `:hover`, after user feedback): front = One night
  roll screenshot; back = “一束声音，三种读法” result face (1513 NOTES / 83 MEASURES / 480 PPQ /
  MIDI READY). The pointer must rest on the card for 0.45s (pointer drift ≥16px resets the timer)
  before the 0.95s flip starts; a quick sweep does nothing. Leaving flips back after a 0.18s
  grace; touch devices don't flip. Floating HEARD / EXPORTED tags are pointer-events:none and use
  sway animations; a breathing halo sits behind the deck. `prefers-reduced-motion` suppresses the
  hover flip and keeps a gentle static tilt.
- Avatar menu now has a highlighted **我的谱子** entry showing the user's generated-score count
  (guests see “登录后查看” and are returned there after login). New protected view
  `#/my-scores` shows only `ownerEmail === current user` scores with `sourceType !== 'sample'`:
  no sample One night, no drafts. Includes count strip, empty state, generate/all library links,
  and the existing open-player / MIDI / delete actions. Top nav marks 谱库 as parent location.
- `syncScoresFromServer()` now also re-renders `/my-scores` after login/completion sync.
- Footer stale copy “本机原型 … 后端接入中” updated to the actual local-server state.
- New `web/home_section_test.py`: **40/40 PASS** (isolated server) covering nav metrics, no
  automatic animation, quick sweep ignored, dwell threshold, movement reset, hover flip,
  pointer-leave return,
  guest guard+return, My Scores empty state, server-seeded generated score sync, counter
  00→01→00, UI delete/server row removal, desktop/390 no-overflow, reduced-motion hover suppressed,
  no JS errors. Regression `web/smoke_test.py` **83/83 PASS**.
- Evidence/screenshots: `logs/web/home_section_test.txt`, `22`/`23` flip front/back,
  `24` avatar menu, `29` mobile My Scores, `30` empty, `31` populated; report
  `logs/web/HOME_SECTION_VALIDATION.md`.
- Scope respected: only homepage-related UI + My Scores route; no change to jobs/auth backend or
  protected official/clean01/docs files. This is section 1 of the section-by-section pass.

## Unreleased — 2026-12-20（Sonora M6–M9 本地精修：真实账号 / 取消恢复 / 同源集成）

### Added

- `web/auth_service.py`: stdlib SQLite accounts with PBKDF2-HMAC-SHA256 (310,000 iterations,
  random salt), hashed-only 30-day session tokens, per-email login throttling, and per-user
  score rows. Endpoints `/api/auth/register|login|me|logout`, `/api/scores` and
  `/api/scores/{id}` now run in the same server as the transcription API.
- HttpOnly/SameSite=Lax session cookie (`sonora_session`) replaces browser password hashes;
  switching account requires the target account's password. The browser now syncs completed
  scores to the server and can delete a library card (server row only). Legacy local score
  rows owned by the signed-in email are uploaded once on login.
- `web/bridge_server.py` v0.3.0 also serves `/web/` and `/dist/` (whitelisted real-path check),
  supports `--open`, `--db`, `--port`, `--no-static`, and no longer needs a second static server.
  `启动Sonora.cmd` starts it with one double-click.
- Job persistence hardening: queued jobs resume after restart when their temp upload exists;
  previous processing jobs become `error` with `interrupted:true`; terminal states are preserved.
  `POST /api/v1/jobs/{id}/cancel` cancels queued work immediately or terminates a running
  Transkun/Beat This! subprocess (`JobCancelled`) within a fraction of a second; failed/cancelled
  jobs don't publish player/MIDI, the upload temp is removed, and the browser draft stays.
- Workbench polish: editable score title (persisted with drafts and posted as `title`), cancel
  button + confirmation + cancelled panel, 401/404 messages, library delete confirmation,
  modal focus trap/restored focus, labelled dialogs, live-region stage updates.
- Integration/security: CSP meta (no `unsafe-eval`), nosniff/referrer/X-Frame-Options/no-store,
  loopback-origin + legacy 4321 CORS allowlist (`SONORA_ALLOWED_ORIGINS` adds extras), score
  link scheme validation (`javascript:` rejected), graceful worker stop on Ctrl+C.
- New tests: `web/auth_smoke_test.py` **34/34**, `web/cancel_smoke_test.py` **16/16**,
  `web/ui_cancel_test.py` **8/8**, `web/job_manager_test.py` **12/12** (including graceful-stop queue preservation). Updated:
  `web/smoke_test.py` **83/83**, `web/bridge_smoke_test.py` **26/26** (real CPU 15 s job:
  job `job_20261220_004228_4a3257`, score `web_20261220_004228_d90e`, 95 notes/12 bars/E minor,
  build `f1f00de1da8b`, 22.36 s this run; earlier run ~58 s), `node --check web/app.js` and `py_compile` pass. Logs and screenshots
  including `logs/web/20-ui-job-cancelled.png` are under `logs/web/`.

### Changed / notes

- `web/index.html`, `styles.css`, `app.js` and `web/README.md`, `web/PLAN.md`,
  `web/API_CONTRACT.md` are at the v0.3 local-integrated state; docs now describe M0–M9 local scope.
- No public deployment, HTTPS termination, email verification/password reset/OAuth, admin backend,
  or manual note-by-note correction. Single local worker; do not expose the service to the public.
- Official `dist/跟弹学习页_v2.html` build `3a0aeeb86905` (6,126,684 B), its MIDI, docs copies and
  clean01 roll/export were not modified; protected SHA checks still pass in the real end-to-end test.

## Unreleased — 2026-12-19 晚（Sonora · M6/M7 真实本地转谱闭环）

### Added

- `web/bridge_server.py`: stdlib threaded local API on `http://127.0.0.1:8765` with `GET /api/v1/health`,
  `GET /api/v1/models`, `POST /api/v1/jobs` (multipart), `GET /api/v1/jobs`, `GET /api/v1/jobs/{jobId}`;
  CORS, optional bearer token, one background CPU worker + queue; job snapshots in `logs/web/jobs/*.json`.
- `web/transcribe_job.py`: for a new `曲目/web_*` folder runs `preprocess.py` → `transkun.exe` →
  `midi_to_notes.py` → `beat_this.exe` → `build_structure.py` → `build_score.py` →
  raw/pedal C roll → `build_staff.py` → `export_midi.py` → `build_page.py --out dist/jobs/...`;
  never touches clean01 / official dist / docs copies. New outputs: `dist/jobs/<scoreId>.html` + `.mid`,
  `曲目/web_*/job_result.json` and full audit files.
- Front-end job flow: `开始转谱` now posts the real multipart audio to the connected API, renders
  real stages/progress in a job panel, resumes the same `jobId` after a mid-job reload, saves the
  completed project into the account's library, removes its draft and links to the new player/MIDI.
  Errors show a readable reason and retry/dismiss actions. Switching/logout clears only in-memory draft.
- `web/bridge_smoke_test.py`: **25/25 PASS** real CPU end-to-end (login → health → 15 s WAV →
  Transkun/Beat This!/staff/page stages → new library score → open new 95-note player; all protected
  clean01/official/docs hashes unchanged). Screenshots `logs/web/17-real-job-progress.png`,
  `18-real-job-result.png`, `19-real-player.png`; log `logs/web/bridge_smoke_test.txt`.
- `web/smoke_test.py` updated to **70/70 PASS**: adds multipart upload check, progress painting,
  mid-job reload recovery, completion saving and 0 errors; `node --check web/app.js` passes.
- `tools/build_page.py --midi-filename` (default unchanged) for per-job MIDI download name;
  `tools/preprocess.py --why` (default unchanged) for honest metadata.

### Limits / notes

- No public auth backend yet; accounts remain local-browser demos. The bridge is loopback-only,
  single worker, 900 s audio / 320 MiB HTTP limit; job memory state does not survive a bridge restart.
- 15 s browser E2E took ~122 s on this CPU; 30 s API test ~96.5 s. Automatic score is still an initial draft.
- Previous clean01 page build `3a0aeeb86905` and its data are unchanged (M6/M7 check verified hashes).
- Previous “第一阶段” notes below are the earlier snapshot (its 58/58 count is historical; now 70/70).

## Unreleased — 2026-12-19 晚（Sonora 独立网页 · 第一阶段）

### Added

- New standalone front-end at **`web/`**: `index.html` + `styles.css` + `app.js`, native HTML/CSS/JS
  with no build step, package manager or remote assets.
- High-impact landing page “Sonora 声谱”: animated orbit rings, equalizer, ambient dust canvas,
  marquee, feature cards and 4-step flow; responsive at 1440 / 390.
- Login/register pages, local demo accounts, password SHA-256 digest, route guards and post-login return.
- Top nav + avatar menu with **个人信息 / 切换账号 / 退出登录**; profile and account-switch modals;
  guest menu with login/register; Escape/outside-click dismissal.
- Workspace audio import: click/Enter/drag-drop, broad format list, 250 MB guard, WebAudio decoding,
  true duration + waveform, `<audio>` preview and tolerant fallback for browser-undecodable files.
- Draft saving: file Blob in IndexedDB, metadata in localStorage; library shows drafts with resume/delete
  and restores the audio after a hard reload.
- Model connection page: local bridge/custom API provider choice, three-step guide, Base URL/API key/model,
  real `GET /api/v1/health` with 6.5 s timeout, success-only connected state, save and disconnect.
- Planning/contract docs: [web/PLAN.md](web/PLAN.md), [web/API_CONTRACT.md](web/API_CONTRACT.md),
  [web/README.md](web/README.md); browser smoke test `web/smoke_test.py` **58/58 PASS**
  (0 page/console errors, 0 off-localhost requests) and screenshots/log in `logs/web/`.

### Explicitly not in this stage

- No account backend, OAuth or sync; accounts stay in this browser only.
- No real transcription job yet: `POST /api/v1/jobs`, local model bridge, job progress and saving a new
  transcribed score are the next milestone (M6/M7). Clicking “开始转谱” does not fake a result.
- The official single-file player and its data were not changed.

### Next

- M6/M7: local transcription bridge using the existing Transkun + Beat This! pipeline, job API,
  progress UI, real saved scores and opening them in the new website.

## Unreleased — 2026-12-19 晚（新增 MIDI 输出接口）

### Added

- `tools/export_midi.py`: exports `60_score_code.json` as `曲目/clean01/44_score_export.mid`
  (11,045 B; Type 1, PPQ 480, 2 tracks, 1513 notes; 1/4 pickup then 4/4 at tick 480;
  tempo 720,029 µs/beat = ♩83.33; key G; fixed-tempo length ~236.89 s). This is a **score MIDI**,
  matching the quantized staff/jianpu notation, not the C performance-duration roll.
- `build_page.py` embeds that MIDI as base64 in `<script id="midi-data">`, includes it in buildId,
  adds the top **“下载 MIDI”** button (`#midiBtn`) and writes standalone `dist/跟弹学习页_v2.mid`
  plus the byte-identical `docs/跟弹学习页_v2.mid`; export log records MIDI hash/bytes.
- Browser download saves it as `One-night_clean01_score.mid`.
- New validation: `check_midi_export.py` **21/21 PASS** (notes vs score, timing metadata, copies, hashes);
  `check_html.py` **96 PASS**; `browser_smoke.py` **105/105 PASS** (real click/download and byte comparison).
- Current official build **`3a0aeeb86905`** / **6,126,684 B** / sha256 `d61f09ad…dce0`;
  MIDI sha256 `0423349570533bb047433d9b1a8af539e7228bf0b61f8b698b76a2212e4c6f15`.
  See [docs/MIDI导出说明.md](docs/MIDI导出说明.md).

## Unreleased — 2026-12-19 晚（采用 C：原始时长 + 踏板延音）

### Changed

- User selected C after A/B/C listening. Official `60_roll.json` is now the C pedal-aware raw roll
  (`61_roll_pedal.json`); the previous quantized A roll is preserved as `60_roll_quantized_A.json`.
- Official page rebuilt: build **`f72579a56723`** / **6,110,838 B** / sha256 `4ec6267c…df12`;
  `docs/index.html` identical. Roll/playback uses Transkun raw onsets/offsets plus CC64 pedal sustain
  (same-pitch re-strike clips the previous sounding interval); staff/jianpu notation timing is unchanged.
- A/B/C trial HTMLs moved from `dist/` to `logs/p5/duration_variants_archive/`; trial metadata remains there.
  `tools/build_duration_variants.py` now only regenerates archived trial copies from the archived A data.
- Validation: check_score 17, check_staff 10, check_html 84, browser_smoke 100/100, and updated
  `check_duration_variants.py` **35/35 PASS** (archived A/B/C plus official C adoption).

## Unreleased — 2026-12-19 晚（时值 A/B/C 对比试验，待用户选择）

### Added

- Two standalone comparison copies while the main A page stays unchanged at `4e4ea2ca56eb`:
  **B 原始时长** `dist/跟弹学习页_v2_B_原始时长.html` (build `0f98e73c08c4`) uses raw Transkun
  onset/offset without the 1/32 grid; **C 原始时长 + 踏板延音** `dist/跟弹学习页_v2_C_踏板延音.html`
  (build `cf0d1b222a95`) extends key-up times while CC64 is held, clipped at same-pitch re-strikes.
- `tools/build_duration_variants.py` writes `61_roll_raw.json`, `61_roll_pedal.json`, the two comparison
  HTML copies and `logs/p5/duration_variants.json`; `tools/check_duration_variants.py` is 30/30 PASS.
- Compared with A quantization: mean onset difference 7.43ms, mean offset difference 25.27ms, max 150ms.
  C extends 1341 notes (1339 after ms rounding); median +358ms, mean +577.76ms, max +7150ms; 521 same-pitch
  sustained notes clipped at the next onset. All 1513 pitches/eventIds are unchanged.
- Both variants pass the complete browser smoke 100/100. Guide and decision criteria:
  [docs/时长对比试用.md](docs/时长对比试用.md). No model migration or other dependencies installed.

## Unreleased — 2026-12-19 晚（删图例、白/黑键分色、取消页面校对）

### Changed

- Removed the roll legend under the keyboard (the “待弹音符 / 正在响” text and `.legend/.swatch` CSS).
- Pending roll blocks are now colored by piano key type: white-key notes keep the original light cyan
  `rgba(90,222,198,α)`, black-key notes use dark cyan `rgba(24,120,115,.95)`. Sounding notes remain gold
  and active keys stay gold; hand filter behavior is unchanged.
- Removed the user-facing proofreader: the “校对” tab, `verifyView`, editor JS/CSS/help are gone.
  `?view=verify` now falls back to `roll`. `tools/apply_edits.py` remains a developer tool only.
- Builder/export-log identity changed to `v2 三视图 · 下落卷帘`; diagnostic no longer includes
  editor-only counts. Final build **`4e4ea2ca56eb`** / **6,082,950 B** / sha256 `c09a7ed6…4f80`;
  clean height 1100px at 1280w (768/390 no horizontal overflow).
- `check_html` **84 PASS**, `browser_smoke` **100/100 PASS**, `check_score` 17, `check_staff` 10.
  Smoke now asserts no verify tab/view, no legend, and `?view=verify` fallback. Proofreader test block removed.

## Unreleased — 2026-12-19（下落式卷帘 + 当前演奏位置标记）

### Changed

- Roll direction flipped: **pitch is horizontal, time flows downward from future (top) to now (bottom)**.
  The 88-key keyboard is now attached directly under the roll canvas inside `#rollView` (the old standalone
  keyboard panel is gone). A note block turns yellow and lights its key when its lower edge reaches the key bed;
  all notes use the same key geometry as the keyboard. Desktop canvas height 560px.
- Staff view: current measure gets a gold outline plus a continuous in-measure vertical pointer (`#staffCursor`).
  Jianpu: current measure and current onset group are highlighted. Both views show `▶ 第 N 小节` and auto-follow
  only inside their own scroll container (`max-height:72vh`) so the page header/tabs stay visible.
- Current build **`d52c088a84df`** / **6,101,178 B** / sha256 `c82bb1f3…ea08`; clean page height 1117px at 1280w.
- `browser_smoke` **131/131 PASS** (adds falling direction, attached keyboard, staff/jianpu current label/highlight,
  pointer/cursor, scroll follow, cursor hidden after return to roll). check_score 17 / check_staff 10 / check_html 90.
- Current exported smoke diff dry-run passed (`logs/p5/apply_falling_dryrun.txt`); still no full apply→restore on this version.

## Unreleased — 2026-12-19（大钢琴采样 + 1 拍弱起；纠正原曲误解）

### Changed

- Replaced the uploaded-original-audio playback with **Salamander Grand Piano V2 (Yamaha C5)**
  sampled piano playback; 30 root MP3s (2,012,677 B, CC-BY 3.0, Alexander Holm) embedded as base64.
  Page uses `AudioBufferSourceNode`, pitch/velocity scaling and a dynamics compressor; no original `<audio>`.
- `build_page.py` embeds `__PIANO_SAMPLES_JSON__` and includes the sample payload in buildId;
  checks sample SHA256 against `assets/piano/salamander/manifest.json`.
- Fixed opening: notes before Beat This's first beat (0.84 s) become a **1-beat pickup measure**.
  `pickupBeats=1`, `pickupStartS=0.12`, `pickupTicks=480`, `totalTicks=157920`, `measureCount=83`
  (1 pickup + 82 full bars), 315 observed + 14 inferred = 329 beats. Staff MusicXML first measure is 1/4,
  then 4/4. Opening two notes (E5, F#5) are now their own measure (no longer crushed into beat 1).
- Current page: build `5b578f3bb88f`, **6,093,420 B**, sha256 `49c55e6d…4db1c`, 13 staff pages.
- Checks: check_score **17 PASS**, check_staff 10 PASS, check_html **90 PASS**, browser_smoke **120/120 PASS**
  (30 samples decoded, piano scheduled, no oscillator fallback, pickup has 2 notes).
- Added [assets/piano/salamander](assets/piano/salamander/README.md) attribution/manifest.
  No optional accuracy/separation plugin was installed.

## 2026-12-19（原曲原声回放，已撤 — 历史）

### Changed

- Page now plays the uploaded original piano audio (`00_source.mp3`, 251.565 s) through a hidden
  `<audio id="pianoAudio" preload="auto" src="__AUDIO_SRC__">`; play/pause/seek/restart and canvas
  highlights follow `currentTime`.
- `build_page.py` injects the relative audio path (`../曲目/clean01/00_source.mp3` for `dist/` and `docs/`),
  includes it in buildId and writes `audioSrc` / `audioSha256` to export log.
- If the sidecar is missing or fails to load, the page falls back to the WebAudio score synth.
- Current page: build `3aef8c2100d1`, **3,398,823 B**, sha256 `3454835f…e748`, 13 staff pages.
- Checks: check_score 15 PASS, check_staff 10 PASS, check_html **89 PASS**, browser_smoke **116/116 PASS**
  (includes real audio duration, play/pause/seek/restart, offline reload).
- Added [docs/音色与后续依赖选型.md](docs/音色与后续依赖选型.md) for choosing sampled piano, FluidSynth,
  source separation or other optional dependencies. Nothing optional has been installed.
- Audio is a local sidecar, not embedded; confirm rights before any public deployment.

## Unreleased — 2026-12-19（完整原曲 + 文案精简）

### Changed

- Rebuilt from the complete uploaded 251.565 s track (was a 138.24–197.54 s excerpt):
  1513 Transkun notes, 144 pedal intervals, 315 Beat This beats + 13 inferred = 328 / 82 bars,
  13 staff SVG pages; old 59.3 s state archived in `logs/p5/archive_before_full_audio/clean01/`.
- Quantizer onset/offset grid moved to 1/32 note (60 tick) to avoid five full-track same-pitch collisions;
  mean onset error 4.56 tick, max 29.86.
- Normal page copy reduced to essential user information: no P5/Transkun/Verovio/PPQ implementation text,
  no footer; `?diag=1` only shows diagnostics; hand filter hidden when no hand data; help collapsed;
  editor max follows `score.measureCount`.
- Current final page: build `dd4dceaf70ee`, **3,396,761 B**, sha256 `3e4eec85…1123`, 13 staff pages.
- Checks: check_score 15 PASS, check_staff 10 PASS, check_html 83 PASS, browser_smoke **113/113 PASS**;
  full-track exported diff dry-run PASS (full apply test still from 59.3 s version).
- Subpage integration plan: [docs/子页面改造方案.md](docs/子页面改造方案.md) (waiting for user review).

### Known additional limits

- Beat This beat-position labels are inconsistent on the full track; 4/4 bars/downbeats are an approximate grid.
- Playback remains WebAudio score synthesis, not the original recording.

## 2026-12-18 — P5 local proofreader

### Added

- P5 `校对` view inside the single-file HTML (`?view=verify`): select a note by eventId, edit pitch / duration / hand / velocity, delete, insert, undo/redo (50), reset, and export `50_user_edits.json` (JSON Patch-style before/after diff).
- `tools/apply_edits.py`: validates a diff against the current build/score SHA and before values, keeps backups in `50_edit_history/revNNN/`, updates `60_score_code.json`, rebuilds MIDI, roll, MusicXML, staff SVG, HTML and `docs/index.html`.
- P5 smoke: real browser download of the diff, apply test (n0000 pitch 43→44), page change confirmation, then restore of the rev0 baseline.
- Real hand filtering for L/R when hand data exists (was previously disabled buttons only).
- `docs/index.html` Pages copy and `docs/P5_校对说明.md`; `.gitignore` for local-only data.

### Changed

- Final page then: build `b31116a5deba`, 910,295 B, sha256 `60562d88…8cb3da`, `editRevision=0`.
- P3 human readability check recorded after user reviewed the page and reported no problem.
- P5 flow is tested locally. GitHub/Gitee publication is still pending (no git/remote authorization in this environment).

### Known limits

- No notation-level gold → no notation accuracy score.
- Hand is still unknown for clean01 (`hand=""`); no hard MIDI-threshold hand split.
- Quantizer v1 does not recognize triplets or grace notes.
- Staff/roll are not time-synchronised with quantized playback; no auditory judgment is automated.
- Automated notation can still contain wrong notes/rhythm; human review is needed.

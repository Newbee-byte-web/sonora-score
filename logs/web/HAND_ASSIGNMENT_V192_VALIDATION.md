# v1.9.2 钢琴自动左右手与卷帘双色验收（API 0.12.2，2026-12-24 晚）

## 版本与边界

用户要求“加入对左右手的判断，使这个功能完全实现，卷帘使用不同颜色来区分左右手”。按固定默认规则只升小版本 **v1.9.1 → v1.9.2 / API 0.12.1 → 0.12.2**，没有升 minor。无新模型/权重/依赖；算法是规则估算的建议手别，**不声称还原原演奏者真实左右手**，不会冒称手别真值。

## 手别算法（tools/assign_hands.py，rule-dp-v192）

- 输入量化后行（eventId/on_tick/off_tick/pitch）；按on_tick分onset组，组内按音高升序，枚举`k=0..n`：低k个给左手，其余给右手（绝不在同一组内交叉）。确定性、无随机。
- 代价：C4软音区先验（L优先<=C4，R优先>=D4，中心C#4边界可两属）；同时音组手跨度（超八度渐罚，超十度重罚）；从该手上次中心到当前中心的移动距离（短间隔全权重，长休止可重新摆位）；大跳额外罚。宽度24束搜索按手位(center-rounded/last-ticks)去重；保证每钢琴音恰一个L/R，empty=0；eventId必须唯一。
- 输出`handAssignment{method,label,noteCount,leftCount,rightCount,leftPitchRange,rightPitchRange,note,parameters}`；`build_score`写每行`code[i][4]`与quantize_map events；`transcribe_job`汇集至roll、61 pedal roll、result与report（通过eventId原样传），不改变谱面音高/时长/节奏/区间转谱。
- 例子：内置原创24音示例 -> 左手9（41–60）、右手15（64–74），bass一路左手、旋律一路右手；真实15秒测试的来源5秒选区32音 -> 左手5、右手27（右手主导的钢琴片段，算法无绝对音域硬禁止）。
- 吉他模式仍hand为空（弦/品已单独建模，不伪作左右手）。旧无手别的谱保持空，不临时按音高硬猜。

## 跟弹页卷帘/键盘/单手练习

- `60_page/跟弹学习页_v2.html`：新增`HAND_COLORS`左手**青绿 #43e0cb**、右手**粉红 #ff7eaa**；深色键用各自深色，活跃音用同色系更亮+白色圆角描边+对应色柔光（保留v1.8.1圆角卷帘）。`drawRoll`每音调用`pianoHandPalette(n,active)`；`drawKeys`活跃键盘同步分色。未知手别仍旧青/金原色，不冒充。
- 卷帘上方`#handLegend`可见，显示“左手 N 音 / 右手 M 音”色块与说明，`handsNote`显示算法名、左右数、明确“自动建议、不是原演奏者真实手别”。`body.dataset.handData/handCoverage/handLeft/handRight/handMethod/handColors`与canvas`data-hand-colors`为可测状态。
- `hasHands`要求非吉他且全部音都是L/R；完整映射解锁`data-hand=L/R`。合法只有一手有音时只禁用空手按钮；部分/缺失仍两个都禁用，避免静默漏音。已存在的`handFilter`链路过滤卷帘/键盘/scheduleFrom/续播，五线谱和简谱保留完整参考。模板文字明确这不是将五线谱按MIDI60硬分为左右手。
- 新转谱页面收到`data.handAssignment`；新MIDI：`43_score_hands.mid`与`44_score_export.mid`右声道=通道1（0基0）、左声道=通道2（0基1）；其他音符/时长/PPQ/2轨结构不变。旧无手别clean01的MIDI与旧字节完全一致（29/29检查）。
- `web/app.js`转谱报告新增左右手建议统计块。内置`web/assets/sample-sonora.html/.mid`由`test_public_demo_002`重新走build_score/export/staff/build_page生成：24音全部L/R（左9/右15），含图例/颜色；从`file://`与HTTP都能用。

## 验收

- **`web/hand_assignment_v192_test.py` 23/23**（源码模式fresh DB8887，引擎真实缓存）：health0.12.2含`piano_hand_assignment`；Chrome打开重建的内置示例：`handData=full`、coverage24、L9/R15、method rule-dp-v192、legend可见且色块计算rgb(67,224,203)/rgb(255,126,170)；Hook CanvasRenderingContext2D.fill实拍卷帘fillStyle有两种颜色；点击左手/右手后**最后完整帧**只存在对应手颜色且body.handFilter正确；真实登录→连接→上传15s→选3–8s→Transkun/BeatThis/量化→新转谱 ready；result/report handAssignment完整，code每行L/R，数量一致，44与43 MIDI通道0=27、1=5；重新打开真实生成跟弹页，handData full/coverage32/left5/right27/method=rule-dp-v192，两手按钮解锁、图例显示、Canvas实际双色；截图`logs/web/portable/v192_real_job_hands.png`/`v192_sample_hands_roll.png`/`v192_sample_left_only.png`；无JS错/失败请求/外网请求。日志`logs/web/v192_hand_test.log`。
- `tools/assign_hands_test.py` **11/11**：空输入、右手上行旋律全R、左手下行bass全L、宽和弦单调分组、旋律下穿中音区保持右手连续性、确定性、apply_hands原地写入、24音示例9/15。日志`v192_assign_hands_unit.log`。
- 旧回归：`tools/practice_page_test.py` **84/84**（旧fixture缺手别的禁用文案/单手合成全映射过滤/部分映射disabled等仍通过）；`web/piano_v181_test.py` **26/26**；`web/piano_interval_v191_test.py` **24/24**；`web/workbench_section_test.py` **78/78**；`tools/check_midi_export.py` **29/29**（旧clean01无手别MIDI字节稳定）；v1.9.1源码回归engine/env等已在当日上版通过，本轮未改其逻辑。

## 限制

- 规则手别是启发式建议，不是音乐学真值；复杂交叉、同一手同时跨广音域、旋律/伴奏换手处可能不符合原演奏者。单手模式过滤已正确实现，仍取决于手别是否合理，需用户对照原音频。
- 旧生成谱/旧静态跟弹页不含手别数据，本版不会重写用户历史产物；旧页安全禁用单手并提示重新转谱，内置示例已重建。重转一个旧音频或新建任务即得到新手别与颜色。
- 不增加新权重要求；便携离线包无需新下载模型。未在第二台实体机验证（同前）。

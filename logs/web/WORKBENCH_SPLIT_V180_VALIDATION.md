# v1.8.0 / API 0.11.0 — 三板块工作台、独立钢琴/吉他、吉他示例验收

日期：2026-12-22（Asia/Shanghai）。本次是用户描述的结构性大升级，按新版本规则从
v1.7.0 → **v1.8.0**、API 0.10.0 → **0.11.0**；规则见仓库 `VERSIONING.md`。

## 交付行为

- `/app`（导航/登录默认）显示三个板块：**钢琴转谱**、**吉他转谱**、**敬请期待**。
  - `/app/piano`：固定钢琴转谱；Transkun 2 + Beat This!；内置钢琴示例
    `assets/sonora-demo.wav` / `sample-sonora.html` / `sample-sonora.mid`。
  - `/app/guitar`：固定吉他转谱；干净吉他 SynthTab（混音回退仍 v1.6）；内置
    原创原声吉他示例 `assets/sonora-guitar-demo.wav` / `sample-sonora-guitar.html` / `.mid`。
  - `/app/upcoming`：诚实预告页，无上传器、无播放器、不创建任务；只链接两个已开放工作区。
- 移除工作台 `transcriptionMode` 单选、`state.transcriptionMode` 与模式选择器；路由
  `data-workspace` 决定固定类型。`selectedTranscriptionMode` 只回显当前路由，不能从
  UI 改变工作区类型。
- `state.activeJobs = {piano:null,guitar:null}`，两套独立 timer/poll。`state.activeJob`
  只是当前工作区的兼容视图并在每次路由切换落盘，不互串。IndexedDB 草稿和 state
  metadata 带 `mode`，旧草稿默认 piano；旧 `activeJob` 自动迁移进 mode slot。
- 每个工作区只看自己的示例、草稿、统计、最近生成谱；`/library?mode=piano|guitar`
  页签分别过滤，进入工作区后点谱库自动带 mode；全局 `/library` 可看全部。
- 吉他任务进行时进入钢琴：没有 `#jobView`、没有吉他草稿，`activeJobs.piano` 与当前
  `activeJob` 为 null；`activeJobs.guitar` 保持自己的状态继续轮询。返回吉他恢复任务
  面板，完成后进 `/library?mode=guitar`。已保存的钢琴草稿/标题在期间保持不变。
- 报告去掉 `rerun-with-piano`、`retry-with-piano` 与“用钢琴模式再转一次/钢琴复跑”
  文案；失败卡只给同类型重试/日志。`explain_job_failure` 的吉他/钢琴提示不再建议跨
  模式或返回 `suggestedMode`。后台旧 `/rerun` API 仅保留兼容，前端不暴露入口。
- 引擎页只作为连接/就绪诊断：不标“当前工作台”，两卡都标“独立工作区”，说明连接 ID
  不是类型选择。提交时仍向 API 发送明确的 `transcriptionMode: piano|guitar`。
- health `0.11.0` / `SonoraApp/0.11`，新 features `split_workbench`、
  `separate_piano_guitar_workspaces`、`guitar_demo_audio`。没有新增模型权重/运行依赖；
  SynthTab 仍用已发布 v1.7.0 release 的同一 pin SHA256 权重。

## 原创吉他示例

- `tools/build_guitar_demo_audio.py`：用仓库已授权 CC BY 3.0 的26个原声吉他根音
  合成原创四小节 C–Am–F–G 标准调弦指弹练习，80 BPM、34个原拨弦、14.2秒。
- `web/assets/sonora-guitar-demo.wav`：44.1 kHz/单声道/PCM16，**1,252,484 B**；
  不是任何商业歌曲，不是用户录音，也不含钢琴。
- 用真实 `transcribe_new_audio(..., mode='guitar')` 得到 `test_guitar_demo_002`
  （本地QA生成目录不入公开包）：**108 音、7 小节、81.08 BPM、C major**；
  SynthTab `synthtab_clean_guitar`、guitarEnergyShare 0.999669、isolatedUsed=False；
  `20_perf_primary.json` 的109个原始音中1个同音高重复音因onset碰撞按较低置信度
  被有意丢弃，最终score/roll/页为108音（`overlapDropped=1`）。
  其页面 `web/assets/sample-sonora-guitar.html` 3,611,713 B、`sample-sonora-guitar.mid` 940 B，
  内嵌26个原声吉他采样并带练习面板。
- **顺带修复的真实 bug**：上述示例首次转谱在 raw-roll 阶段因
  `quantize map sourceIndex is not a 0..N-1 permutation` 失败。原因是吉他同音高
  onset-collision 会按置信度丢掉较低音（v1.6 已有策略），但 `build_raw_roll` 仍强制
  全排列。现 `tools/build_duration_variants.py` 吉他模式仅遍历 score 保留的 source；
  `tools/build_score.py` 将 overlapTrimmed/overlapDropped 写入 qmap.stats（全模式，通常0）；
  `tools/check_score.py` 对吉他保留音唯一且缺失数=overlapDropped 做审计。钢琴仍要求全排列。
- 示例页 `tools/guitar_page_test.py`（含同 onset 和弦组空弦文案语义适配）**35/35**：
  26真实吉他采样、原声吉他按钮/credit、实际采样缓冲播放、暂停、弦品提示、三视图、
  1440/390/320无横溢、无 JS 错。

## 自动验收（最终 v1.8 代码）

- `web/workbench_section_test.py` **78/78 PASS**（本轮重写）：三板块等高等宽/预告页
  无控件、固定模式无单选、两套示例真实音频播放与页面/MIDI、种子谱只在各工作区、
  草稿 mode 标签+IDB恢复+库筛选、真实吉他任务运行→切去钢琴→继续轮询→返回→完成、
  报告真实 SynthTab/六轨/干净建议且无跨模式按钮、移动390、reduced-motion。
  日志 `v180_workbench_split_test.log`；截图 `v180_hub_desktop.png`、
  `v180_guitar_workspace.png`、`v180_hub_mobile.png`、`v180_guitar_mobile.png`。
- `tools/guitar_page_test.py` **35/35**（新吉他示例页，日志 `v180_guitar_demo_page_test.log`）。
- `web/engine_section_test.py` **50/50**（引擎页不再标工作台当前选择；版本0.11）。
- `web/environment_check_test.py` **48/48**。
- `web/public_portability_test.py` **35/35**（新三板块入口 + 两套公开示例资源和吉他示例页/MIDI）。
- `web/transcription_report_test.py` **26/26**（失败分类不再有 piano suggestedMode/跨模式按钮、
  真实节奏报告仍通过）。
- `web/engine_repair_test.py` **23/23**、`transcription_general_test.py` **6/6**、
  `job_manager_test.py` **12/12**。
- `web/smoke_test.py` **83/83**（登录/账号/草稿/库/连接/任务路径已适配 hub→piano）。
- `web/bridge_smoke_test.py` **26/26**（真实钢琴15s端到端；测试浏览器在非8765时
  自动填写隔离端口，最终任务经 `/app/piano` 路径）；`web/ui_cancel_test.py` **8/8**
  （真实钢琴任务在钢琴工作区取消，UI/服务端均cancelled，草稿保留）。
- `web/home_section_test.py` **50/50**（首页未受导航/hub改动回归）。
- 机器可读汇总：`logs/web/workbench_split_v180_metrics.json`（路由、隔离不变量、
  示例音频/页面/MIDI字节与SHA256、全部通过计数）。

## 发布

发布包不包含 `.venv`、模型权重、用户数据、GuitarSet QA 音频或生成作业；只包含
源码、模板、已授权钢琴/吉他采样、原创示例音频/示例页/MIDI、测试与说明。

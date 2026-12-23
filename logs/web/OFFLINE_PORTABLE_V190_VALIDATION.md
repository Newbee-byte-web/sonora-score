# v1.9.0 离线钢琴便携版验收（API 0.12.0）

## 目标与用户选择

用户反馈换到别的电脑“下载困难、启动困难、启动后提示部分缺失又要重新下载”，要求给出方案并选中 **“离线便携钢琴优先版”**。按版本规则这是用户描述的交付形态大升级：**v1.8.1 → v1.9.0 / API 0.12.0**。没有升2.0.0；无新模型或新算法。

交付物：`Sonora-Piano-v1.9.0.zip`。下载并**完整解压**后，普通用户只需双击根目录 `Sonora.exe`（原生启动器）或 `StartSonora.cmd`，不再安装 Python/pip、不点击连接引擎、不补下载权重。

## 包内容与可移动运行时

- `runtime/python`：从本机官方 CPython 3.12 安装复制的可随目录移动运行时（标准库/DLL/解释器）+ 从开发venv筛出的完整钢琴依赖。**不是含绝对路径的 .venv 压缩**。仅切换 `sys.executable` 到包内 python.exe 即可导入并使用 torch 2.4.1+cpu、torchaudio、transkun、beat_this、music21、verovio、scipy、soundfile 等。
- 移除/不打包：playwright（115MB）、torch静态库 `.lib`（617MB dnnl.lib等）与include、pycache、吉他依赖（onnxruntime/onnx/basic_pitch/demucs/librosa/numba/llvmlite等）、`.venv`、`.git`、SQLite、测试音频/用户数据。最终 runtime 278xx files **约928.7MB**（未压缩），整个便携目录 **1,025.1 MiB / 1,074,862,352 B**。
- **全部钢琴权重随包**：Transkun `2.0.pt` 56,408,978B 位于 transkun 包内；Beat This! `beat_this-final0.ckpt` 81,058,141B 位于 `runtime/models/hub/checkpoints`。portable health `engineCache.totalBytes=137,467,119`；仅这两个，无缺失项。无 SynthTab/HTDemucs/BasicPitch 权重（便携包不用吉他引擎，也不显示缺项）。
- `Sonora.exe` 5,120B：Windows自带.NET Framework4的csc编译的最小原生启动器，调用同目录 `StartSonora.ps1`；没有另行捆绑Python的环境依赖。
- `开始使用.txt`、更新后的README/API/版本规则；保留钢琴示例、三视图练习页、v1.8.1的10分钟/时长/圆角改进。

## 启动与界面

- `StartSonora.ps1`（UTF-8 BOM，Windows PowerShell5语法验证通过）检测到 `runtime/python/python.exe` 时走便携模式：设 `SONORA_PORTABLE_PROFILE=piano`、`TORCH_HOME=runtime/models`、`HF_HUB_OFFLINE=1`、`TRANSFORMERS_OFFLINE=1`、`PIP_NO_INDEX=1`；自动在8765–8785找空闲端口；带`--open`时打开 `http://127.0.0.1:<端口>/web/#/app/piano`。
- `web/bridge_server.py`: portable health仅返回ready的 `piano` 模式；features增加 `offline_piano_portable`, `no_setup_or_weight_download`；拒绝吉他任务。源码完整版不带便携环境变量时仍返回两模式/五权重且工作台/吉他功能保持。
- `web/app.js`: `window.__SONORA_PORTABLE_PROFILE__='piano'` 仅注入便携包的 `web/index.html`（源码 index不含标记）。首次打开 hub显示“离线钢琴便携版·开箱即用/不需再次下载”；吉他卡为非链接的明确说明“不含吉他引擎”，无缺项/补全字样；直接访问`#/app/guitar`显示无上传器说明；`#/connect`/`#/checkup`显示环境已随包，不调用下载修复；`bootApp`自动同源连接health，导入音频后无需额外点击连接即可开始转谱。
- `web/transcribe_job.py::_tool_command`: 便携模式用 `sys.executable -c` 调同一入口 `transkun.transcribe:main` / `beat_this.cli:main`，不依赖pip生成的绝对路径脚本。`_exe`源码/完整版路径保持。
- `tools/build_staff.py`: 保留v1.8.1 ASCII Verovio缓存，额外尝试 `PUBLIC`/`PROGRAMDATA` 下ASCII缓存候选，适应中文Windows用户名的TEMP路径。

## 验证（最终便携源树）

- `web/portable_v190_test.py` **22/22**：先在本机离线树运行，后从最终ZIP重新解压到全新目录 `logs/web/portable_probe_v190/Sonora-Piano` 再次 **22/22**。过程：原生 `Sonora.exe -NoOpen -Port 8894`（外部TORCH_HOME/PYTHONPATH/PYTHONHOME已清除）启动；health API0.12.0、仅piano ready、两权重137,467,119B；登录→hub无缺项/吉他禁用→connect/checkup无需设置→上传15s钢琴→真实Transkun→Beat This!→五线谱/页面→谱库；无JS异常/无失败请求；浏览器请求仅127.0.0.1（另blob空host为本地页面内音频，无外网请求）；未发生模型下载请求。
- 真实 UI 作业 `job_20261223_130458_09b229`：页面 `web_20261223_130458_962b`，95 notes（portable UI日志 `logs/web/v190_extracted_portable_ui.log`；该日志位于宿主验证目录，不随包）。PID66604进程可执行文件确认为 extracted `runtime\python\python.exe`，命令为 extracted `web\bridge_server.py --port 8894`，不是宿主的 `.venv`。
- 源码完整模式回归（带原缓存镜像）：`piano_v181_test.py`26/26（版本断言更新0.12.0）、engine50/50、环境48/48、public_portability35/35、transcription_report26/26、bridge_smoke26/26真实钢琴、workbench_section78/78真实吉他+全工作台。v1.8.1的 browser110、practice84、guitar35、MIDI29等逻辑/页面未改，仍随源树。
- ZIP CRC `testzip()==None`；28,122条（打包后追加本报告，最终校验见发布验证JSON）；无.git、无.sqlite3、无.venv、无测试音频、无ONNX/ckpt以外的额外权重。实际大小/SHA256最终值记录在 `logs/web/OFFLINE_PORTABLE_V190_VERIFICATION.json` 与公开发布说明。
- 限制诚实声明：验证在本机全新目录+清除Python环境变量模拟干净机器，尚未在真正的第二台实体电脑上做最终人工验收；EXE是原生但**未做商业代码签名**，Windows SmartScreen可能仍提示“未知发布者”，README/开始使用.txt已给核实来源后允许运行的说明。首次打开仍需Windows10/11 x64、可用的PowerShell5/.NET4（标准Windows自带）。

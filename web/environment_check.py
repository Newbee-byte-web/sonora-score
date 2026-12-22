# -*- coding: utf-8 -*-
"""Read-only environment check used by the checkup page and the installer.

The check answers three questions in plain Chinese: what is present, what is
missing, and what the user can do next.  It never starts inference or downloads
model weights.  The HTTP endpoint adds the currently serving port; the CLI can
also be used before the server starts.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import platform
import shutil
import sys

import engine_status


CHECKUP_SCHEMA_VERSION = 1
MIN_FREE_DISK_BYTES = 2 * 1024 ** 3
PYTHON_REQUIREMENT = "3.12.x"
AUTO_WEIGHTS = {"beat_this_weights", "demucs6s_weights"}

_WEIGHT_FIXES = {
    "beat_this_weights": "可在转谱引擎页点“一键补全”，或首次转谱会自动下载 Beat This! 节拍权重（约 77 MB）。保持联网，下载后点“重新体检”。",
    "demucs6s_weights": "可在转谱引擎页点“一键补全”自动下载 HTDemucs_6s 吉他六轨分离权重（约 52.3 MB；六轨中仅 guitar 轨进入谱面）。保持联网，下载后点“重新体检”。",
    "transkun_weights": "Transkun 2 权重文件不完整。关闭服务后双击项目根目录的 安装Sonora.cmd 修复依赖。",
    "basic_pitch_weights": "Basic Pitch ONNX 模型文件不完整。关闭服务后双击项目根目录的 安装Sonora.cmd 修复依赖。",
}


def format_bytes(value: int | float | None) -> str:
    n = float(value or 0)
    if n >= 1024 ** 3:
        return f"{n / 1024 ** 3:.1f} GB"
    if n >= 1024 ** 2:
        return f"{n / 1024 ** 2:.1f} MB"
    if n >= 1024:
        return f"{n / 1024:.0f} KB"
    return f"{int(n)} B"


def _project_root(root: str | Path | None = None) -> Path:
    return Path(root).resolve() if root is not None else Path(__file__).resolve().parents[1]


def collect_environment(root: str | Path | None = None) -> dict:
    """Return a JSON-safe snapshot with no absolute path or account details."""
    root_path = _project_root(root)
    try:
        same_venv = Path(sys.prefix).resolve() == (root_path / ".venv").resolve()
    except OSError:
        same_venv = False
    try:
        disk = shutil.disk_usage(root_path)
        disk_free, disk_total = int(disk.free), int(disk.total)
    except OSError:
        disk_free = disk_total = 0
    try:
        machine = platform.machine() or ""
    except Exception:
        machine = ""
    return {
        "pythonVersion": platform.python_version(),
        "pythonMajorMinor": f"{sys.version_info.major}.{sys.version_info.minor}",
        "pythonCompatible": sys.version_info[:2] == (3, 12),
        "pythonRequirement": PYTHON_REQUIREMENT,
        "projectVenv": same_venv,
        "venvActive": sys.prefix != sys.base_prefix,
        "platform": platform.system() or "Windows",
        "machine": machine,
        "cpuCount": os.cpu_count() or 0,
        "diskFreeBytes": disk_free,
        "diskTotalBytes": disk_total,
        "installerFiles": {
            "cmd": (root_path / "安装Sonora.cmd").is_file(),
            "powershell": (root_path / "InstallSonora.ps1").is_file(),
        },
    }


def fix_for_requirement(req: dict, env: dict) -> str | None:
    if req.get("ready"):
        return None
    req_id = str(req.get("id") or "")
    if req.get("kind") == "weight":
        return _WEIGHT_FIXES.get(req_id, "重新运行 安装Sonora.cmd 修复模型文件，然后重新体检。")
    if req.get("kind") == "package":
        if env.get("installerFiles", {}).get("cmd"):
            return "关闭正在运行的 Sonora 服务窗口，双击项目根目录的 安装Sonora.cmd 自动补齐依赖，再重新打开环境体检。"
        return "在项目根目录重新安装依赖，然后重启服务并重新体检。"
    return "重新运行 安装Sonora.cmd，然后重新体检。"


def _augment_modes(engine_snapshot: dict, env: dict) -> list[dict]:
    modes_out: list[dict] = []
    for raw_mode in engine_snapshot.get("modes", []):
        if not isinstance(raw_mode, dict):
            continue
        mode = dict(raw_mode)
        requirements = []
        for raw_req in raw_mode.get("requirements", []):
            if not isinstance(raw_req, dict):
                continue
            req = dict(raw_req)
            req["ready"] = req.get("ready") is True
            req["fix"] = fix_for_requirement(req, env)
            requirements.append(req)
        mode["requirements"] = requirements
        mode["ready"] = mode.get("ready") is True
        modes_out.append(mode)
    return modes_out


def _env_checks(env: dict, port: int | None) -> list[dict]:
    checks: list[dict] = []
    py_version = env.get("pythonVersion", "未知")
    py_ok = env.get("pythonCompatible") is True
    checks.append({
        "id": "python", "label": "Python 版本",
        "status": "ok" if py_ok else "error",
        "summary": f"Python {py_version}",
        "detail": f"Sonora 需要 Python {PYTHON_REQUIREMENT}。",
        "fix": None if py_ok else "安装 Python 3.12（python.org），安装时勾选 Add python.exe to PATH，然后重新双击 安装Sonora.cmd。",
    })
    venv_ok = env.get("projectVenv") is True
    checks.append({
        "id": "venv", "label": "项目虚拟环境",
        "status": "ok" if venv_ok else "warn",
        "summary": ".venv 正在使用" if venv_ok else "当前不是从项目 .venv 启动",
        "detail": "项目依赖应安装在项目根目录的 .venv 中，避免污染系统 Python。",
        "fix": None if venv_ok else "关闭当前服务，双击项目根目录的 安装Sonora.cmd；之后用 StartSonora.cmd 启动。",
    })
    free = int(env.get("diskFreeBytes") or 0)
    disk_ok = free >= MIN_FREE_DISK_BYTES
    checks.append({
        "id": "disk", "label": "可用磁盘空间",
        "status": "ok" if disk_ok else "warn",
        "summary": format_bytes(free),
        "detail": "模型权重、依赖与临时转谱文件建议至少预留 2 GB。",
        "fix": None if disk_ok else "清理磁盘空间，至少腾出 2 GB 后再体检。",
    })
    if port is not None:
        checks.append({
            "id": "server", "label": "本地服务端口",
            "status": "ok",
            "summary": f"127.0.0.1:{int(port)} 正在响应",
            "detail": "当前环境体检就是由这个本地 Sonora 服务提供的；端口与页面同源。",
            "fix": None,
        })
    return checks


def build_environment_checkup(
    engine_snapshot: dict | None = None,
    environment: dict | None = None,
    port: int | None = None,
    root: str | Path | None = None,
) -> dict:
    """Combine engine readiness with plain-language checks and next steps."""
    root_path = _project_root(root)
    env = environment if environment is not None else collect_environment(root_path)
    engine = engine_snapshot if engine_snapshot is not None else engine_status.collect_engine_status()
    modes = _augment_modes(engine, env)
    checks = _env_checks(env, port)

    missing_packages = []
    missing_auto_weights = []
    missing_repair_weights = []
    recommendations: list[str] = []
    for mode in modes:
        for req in mode.get("requirements", []):
            if req.get("ready"):
                continue
            req_id = str(req.get("id") or "")
            if req.get("kind") == "package":
                missing_packages.append(req)
            elif req_id in AUTO_WEIGHTS:
                missing_auto_weights.append(req)
            else:
                missing_repair_weights.append(req)
            fix = req.get("fix")
            if fix and fix not in recommendations:
                recommendations.append(fix)
    for check in checks:
        if check.get("status") != "ok" and check.get("fix") and check["fix"] not in recommendations:
            recommendations.append(check["fix"])

    error_checks = [check for check in checks if check.get("status") == "error"]
    warning_checks = [check for check in checks if check.get("status") == "warn"]
    blocking = len(error_checks) + len({
        (req.get("kind"), req.get("id")) for req in missing_packages + missing_repair_weights
    })
    warnings = len(warning_checks) + len({req.get("id") for req in missing_auto_weights})
    ready_modes = sum(1 for mode in modes if mode.get("ready"))
    total_modes = len(modes)
    if total_modes == 0:
        blocking += 1
        recommendations.append("健康检查没有返回转谱模式；请关闭服务后运行 安装Sonora.cmd，再重新体检。")
    if blocking:
        status, title = "blocked", "还缺运行组件，先按提示修复"
        detail = f"发现 {blocking} 个会阻止转谱的问题；按下面的建议补齐后再点“重新体检”。"
    elif warnings:
        status, title = "attention", "可以继续，但还有几项要补齐"
        detail = "已有模式就绪；缺少的模型权重会在首次使用时自动下载，保持联网即可。"
    else:
        status, title = "ready", "环境就绪，可以开始转谱"
        detail = "Python、依赖与模型缓存都已就绪；可以回工作台导入音频。"
    if not recommendations and status == "ready":
        recommendations = ["直接回到工作台开始转谱；之后若更换电脑/删除缓存，可再运行 安装Sonora.cmd。"]
    if status == "attention" and warning_checks and not missing_auto_weights:
        detail = "已有模式就绪，但还有环境提醒；参考下面的建议，不影响继续使用。"

    cache = engine.get("cache") or {}
    weight_items = cache.get("items", []) if isinstance(cache.get("items"), list) else []
    cached_count = sum(1 for item in weight_items if isinstance(item, dict) and item.get("present"))

    return {
        "ok": True,
        "schemaVersion": CHECKUP_SCHEMA_VERSION,
        "generatedAt": datetime.now().isoformat(timespec="seconds"),
        "summary": {
            "status": status, "title": title, "detail": detail,
            "blocking": blocking, "warnings": warnings,
            "readyModes": ready_modes, "totalModes": total_modes,
        },
        "environment": env,
        "checks": checks,
        "modes": modes,
        "cache": {
            "label": cache.get("label") or "本地模型权重缓存",
            "totalBytes": int(cache.get("totalBytes") or 0),
            "items": weight_items,
            "cachedCount": cached_count,
            "totalCount": len(weight_items),
        },
        "recommendations": recommendations,
        "note": "只读检查：不会启动推理、下载模型权重或修改文件。",
    }


def format_checkup_text(data: dict) -> str:
    """Human-readable output for the installer and console check mode."""
    summary = data.get("summary", {})
    lines = [f"Sonora 环境体检：{summary.get('title', '')}", str(summary.get("detail", "")), ""]
    marks = {"ok": "[通过]", "warn": "[提醒]", "error": "[需修复]"}
    for check in data.get("checks", []):
        lines.append(f"{marks.get(check.get('status'), '[信息]')} {check.get('label')}：{check.get('summary')}")
        if check.get("fix"):
            lines.append(f"    怎么办：{check.get('fix')}")
    lines.append("")
    for mode in data.get("modes", []):
        marks = "[就绪]" if mode.get("ready") else "[缺少]"
        lines.append(f"{marks} {mode.get('name', mode.get('id', '模式'))}")
        for req in mode.get("requirements", []):
            if req.get("ready"):
                continue
            lines.append(f"    - 缺少 {req.get('label', req.get('id', '组件'))}")
            if req.get("fix"):
                lines.append(f"      怎么办：{req.get('fix')}")
    cache = data.get("cache", {})
    lines.append("")
    lines.append(f"模型缓存：{cache.get('cachedCount', 0)}/{cache.get('totalCount', 0)} 个权重文件，{format_bytes(cache.get('totalBytes'))}")
    recs = data.get("recommendations", [])
    if recs:
        lines.append("")
        lines.append("建议下一步：")
        for idx, item in enumerate(recs, 1):
            lines.append(f"  {idx}. {item}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sonora 只读环境体检")
    parser.add_argument("--json", action="store_true", help="输出机器可读 JSON")
    parser.add_argument("--port", type=int, default=None, help="正在服务的本地端口（可选）")
    args = parser.parse_args(argv)
    data = build_environment_checkup(port=args.port)
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print(format_checkup_text(data))
    return 1 if data["summary"]["status"] == "blocked" else 0


if __name__ == "__main__":
    sys.exit(main())

"""摸鱼警长 · 安装器：把内置的 payload.zip 解到当前用户的 Programs 目录，
建一个桌面快捷方式并启动。打包成单文件 exe 发给别人即可。"""

from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

APP_EXE = "FishCop.exe"
TITLE = "摸鱼警长 FishCop"
VERSION = "2.0.0"


def log(msg: str) -> None:
    try:
        path = Path(tempfile.gettempdir()) / "FishCop-Setup.log"
        with path.open("a", encoding="utf-8") as fh:
            fh.write(msg + "\n")
    except Exception:
        pass


def box(text: str, icon: int = 0x40) -> None:
    try:
        ctypes.windll.user32.MessageBoxW(None, text, TITLE, icon)
    except Exception:
        pass


def main() -> int:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    payload = base / "payload.zip"
    if not payload.exists():
        box("安装包损坏：找不到 payload.zip", 0x10)
        return 2

    local = os.environ.get("LOCALAPPDATA")
    if not local:
        box("找不到 LOCALAPPDATA，换个用户账户试试。", 0x10)
        return 3
    dest = Path(local) / "Programs" / "FishCop"

    log(f"install -> {dest}")
    subprocess.run(["taskkill", "/IM", APP_EXE, "/F"], capture_output=True)
    try:
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(payload) as z:
            z.extractall(dest)
    except Exception as exc:
        log(f"extract failed: {exc!r}")
        box(f"解压失败：{exc}\n\n可能是文件被占用，先关掉正在运行的摸鱼警长再试。", 0x10)
        return 4

    # 桌面快捷方式（脚本是 UTF-16 的，中文名不会乱码）
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-File", str(dest / "make_shortcut.ps1")],
            capture_output=True, timeout=30,
        )
    except Exception as exc:
        log(f"shortcut failed: {exc!r}")

    exe = dest / APP_EXE
    if not exe.exists():
        box("安装看起来不完整：找不到 FishCop.exe", 0x10)
        return 5
    try:
        subprocess.Popen([str(exe)], cwd=str(dest))
    except Exception as exc:
        log(f"launch failed: {exc!r}")

    box(
        f"装好了！\n\n程序：{dest}\n快捷方式：桌面「摸鱼警长」\n数据：%LOCALAPPDATA%\\FishCop\n\n"
        "卸载：运行程序目录里的 uninstall.bat",
        0x40,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
"""启动入口：也是打包 exe 的入口。

包一层错误兜底 —— 打包成窗口版 exe 后没有控制台，启动失败时会静默退出，
所以这里把异常写进 startup-error.log，再弹一个框告诉你，别让人一脸问号。
"""

from __future__ import annotations

import os
import pathlib
import sys
import traceback


def _write_log(text: str) -> str:
    candidates = [
        os.environ.get("LOCALAPPDATA"),
        os.environ.get("TEMP"),
        os.getcwd(),
        os.path.dirname(os.path.abspath(sys.executable)),
    ]
    for base in candidates:
        if not base:
            continue
        try:
            folder = pathlib.Path(base) / "FishCop"
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "startup-error.log"
            path.write_text(text, encoding="utf-8")
            return str(path)
        except Exception:
            continue
    return ""


def _boot_log(stage: str) -> None:
    """启动面包屑：打包后没有控制台，出问题只能靠它。"""
    import time

    line = (
        f"[{time.strftime('%H:%M:%S')}] {stage} | exe={sys.executable} | cwd={os.getcwd()} "
        f"| LOCALAPPDATA={os.environ.get('LOCALAPPDATA')} | TEMP={os.environ.get('TEMP')}"
        "\n"
    )
    for base in (os.path.dirname(os.path.abspath(sys.executable)),
                 os.environ.get("TEMP"),
                 os.environ.get("LOCALAPPDATA")):
        if not base:
            continue
        try:
            path = pathlib.Path(base) / "fishcop-boot.log"
            with open(path, "a", encoding="utf-8") as f:
                f.write(line)
            return
        except Exception:
            continue


def main() -> int:
    _boot_log("start")
    from sitguard.__main__ import main as entry

    return entry()


if __name__ == "__main__":
    try:
        code = main()
    except SystemExit:
        raise
    except BaseException:
        detail = traceback.format_exc()
        log_path = _write_log(detail)
        try:
            import ctypes

            body = (
                "摸鱼警长启动失败：\n\n"
                + detail[-700:]
                + (f"\n\n日志：{log_path}" if log_path else "")
            )
            ctypes.windll.user32.MessageBoxW(None, body, "摸鱼警长", 0x10)
        except Exception:
            pass
        code = 1
    sys.exit(code)
"""命令行入口。"""

from __future__ import annotations

import argparse
import json
import sys


def _single_instance() -> bool:
    """同一时间只允许一个实例（命名互斥量，用户态，无驱动）。"""
    try:
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW(None, False, "Local\\FishCop.SingleInstance")
        err = ctypes.get_last_error()
        return err != 183  # ERROR_ALREADY_EXISTS
    except Exception:
        return True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="sitguard",
        description="摸鱼警长：定时提醒起来活动，打游戏时自动避开对局、局末再提醒。",
    )
    ap.add_argument("--data-dir", default=None, help="数据目录（默认 %LOCALAPPDATA%/FishCop）")
    ap.add_argument("--selftest", action="store_true", help="自检：采样一次并退出")
    ap.add_argument("--test-popup", action="store_true", help="调试：弹一次提醒并打印画布")
    ap.add_argument("--probe", action="store_true", help="打印当前前台窗口/空闲/游戏信息")
    ap.add_argument("--version", action="store_true", help="显示版本")
    args = ap.parse_args(argv)

    if args.version:
        from .config import APP_VERSION

        print(APP_VERSION)
        return 0

    from . import win32

    win32.set_dpi_aware()

    if args.test_popup:
        from .app import App
        from .events import ReminderDue

        app = App(data_dir=args.data_dir, selftest=False)

        def _report() -> None:
            try:
                c = app.notifier.canvas
                print("WIN", app.notifier.win)
                print("ITEMS", len(c.find_all()))
                print("BBOX", c.bbox("all"))
                print("SIZE", c.winfo_width(), c.winfo_height())
                print("SCREEN", app.root.winfo_screenwidth(), app.root.winfo_screenheight())
                if c.find_all():
                    im = c.itemcget(c.find_all()[0], "image")
                    print("IMG", im[:40] if isinstance(im, str) else type(im))
            except Exception as exc:
                print("REPORT-ERR", repr(exc))
            app.root.destroy()

        app.notifier.show(ReminderDue(at=0, sitting_seconds=3000, reason="due"))
        app.root.after(3500, _report)
        app.root.mainloop()
        return 0

    if args.test_popup:
        from .app import App
        from .events import ReminderDue

        app_t = App(data_dir=args.data_dir, selftest=False)

        def _report() -> None:
            try:
                c = app_t.notifier.canvas
                print("WIN", app_t.notifier.win)
                print("ITEMS", len(c.find_all()))
                print("BBOX", c.bbox("all"))
                print("SIZE", c.winfo_width(), c.winfo_height())
                print("SCREEN", app_t.root.winfo_screenwidth(),
                      app_t.root.winfo_screenheight())
            except Exception as exc:
                print("REPORT-ERR", repr(exc))
            app_t.root.destroy()

        app_t.notifier.show(ReminderDue(at=0, sitting_seconds=3000, reason="due"))
        app_t.root.after(3500, _report)
        app_t.root.mainloop()
        return 0

    if args.probe:
        from .config import Config
        from .games import GameDB
        from .monitor import Monitor
        from pathlib import Path

        from dataclasses import replace

        from .games import GameTracker

        db = GameDB()
        db.load_file(Path(__file__).resolve().parent.parent / "games.json")
        cfg = Config().normalized()
        mon = Monitor(cfg, set(db.by_exe), None)
        out = mon.probe()
        tracker = GameTracker(cfg, db)
        tracker.update(replace(mon.sample(), t=1000.0))
        tracker.update(replace(mon.sample(), t=1006.0))  # 跨过 5 秒确认窗口
        out["tracks"] = [
            {"exe": k, "state": v.state, "detail": v.detail}
            for k, v in tracker.tracks.items()
        ]
        out["in_match"] = tracker.in_match
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0

    if args.selftest:
        from .app import App

        app = App(data_dir=args.data_dir, selftest=True)
        report = app.selftest_report()
        print(json.dumps(report, ensure_ascii=False, indent=2))
        app.quit()
        return 0

    if not _single_instance():
        try:
            import ctypes

            ctypes.WinDLL("user32").MessageBoxW(
                None, "摸鱼警长已经在盯着你了，看看右下角的托盘图标。",
                "摸鱼警长", 0x40,
            )
        except Exception:
            pass
        return 0

    from .app import App

    app = App(data_dir=args.data_dir)
    try:
        app.run()
    except KeyboardInterrupt:
        app.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""应用装配：Tk 主窗口 + 采样循环 + 托盘 + 大肥鱼弹窗。"""

from __future__ import annotations

import sys
import time
import traceback
import tkinter as tk
from pathlib import Path

from . import autostart, win32
from .classify import CATEGORY_LABELS
from .config import APP_TITLE, Config, ConfigStore, default_data_dir
from .engine import Engine
from dataclasses import replace

from .events import (
    BreakDetected, CheckIn, MatchEnd, MatchStart, ReminderDue, RestEnded,
    StillSitting, StoodUp,
)
from .games import GameDB
from .lol import LoLClient
from .monitor import Monitor
from .screen import ScreenProbe
from .store import Store
from .tray import Tray
from .ui.notifier import Notifier
from .ui.panel import Panel
from .ui.settings import SettingsDialog

ROOT_DIR = Path(__file__).resolve().parent.parent


def resource(*parts: str) -> Path:
    return ROOT_DIR.joinpath(*parts)


def portable_dir() -> Path:
    """exe 旁边的 data/（便携模式）。"""
    base = Path(sys.executable).parent if getattr(sys, "frozen", False) else ROOT_DIR
    return base / "data"


def resolve_data_dir(explicit) -> Path:
    """优先 %LOCALAPPDATA%\FishCop；写不进去（被策略/沙箱限制）就退回 exe 旁边的 data/。"""
    if explicit:
        return Path(explicit)
    for candidate in (default_data_dir(), portable_dir()):
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / ".write_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            return candidate
        except OSError:
            continue
    return default_data_dir()


class App:
    def __init__(self, data_dir: Path | None = None, selftest: bool = False):
        self.selftest = selftest
        win32.set_dpi_aware()
        self.data_dir = resolve_data_dir(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = self.data_dir / "sitguard.log"

        self.cfg_store = ConfigStore(self.data_dir)
        self.cfg = self.cfg_store.load()

        self.db = GameDB()
        self.db.load_file(resource("games.json"))
        self.db.apply_custom(self.cfg.custom_games)

        self.store = Store(self.data_dir)
        self.store.prune()

        self.lol = LoLClient(enabled=self.cfg.lol_api)
        self.screen = ScreenProbe(self.data_dir / "screen")
        self.monitor = Monitor(self.cfg, set(self.db.by_exe), self.lol, self.screen)
        self.engine = Engine(self.cfg, self.db)
        try:
            self._resumed = self.engine.restore_state(self.store.load_engine())
        except Exception:
            self._resumed = False

        left = self.cfg.paused_until - time.time()
        if left > 0:
            self.engine.pause(left / 60.0)

        self.root = tk.Tk()
        try:
            self.root.tk.call("tk", "scaling", self.root.winfo_fpixels("1i") / 72.0)
        except Exception:
            pass
        self.scale = max(1.0, min(2.5, self.root.winfo_fpixels("1i") / 96.0))
        self._set_icon()

        self.panel = Panel(self.root, self)
        self.notifier = Notifier(self.root, self)
        self.tray: Tray | None = None
        if not selftest:
            self._init_tray()

        self.world = None
        self._after: str | None = None
        self._ui_after: str | None = None
        self._save_counter = 0
        self._last_flush = 0.0
        self._last_save = 0.0
        self._today_cache = self.store.today(self.engine.day)
        self._today_ts = 0.0
        self._toast = ""
        self._toast_until = 0.0
        self.quitting = False

        if self.cfg.auto_start != autostart.is_enabled():
            autostart.sync(self.cfg.auto_start)

        self.lol.start()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    # ------------------------------------------------------------ 启动
    def _set_icon(self) -> None:
        try:
            png = resource("assets", "icon.png")
            if png.exists():
                self._icon = tk.PhotoImage(file=str(png))
                self.root.iconphoto(True, self._icon)
        except Exception:
            pass

    def _init_tray(self) -> None:
        try:
            tray = Tray(APP_TITLE, str(resource("assets", "icon.ico")), [
                (1, "打开面板"),
                (2, "桌面小窗"),
                (3, "暂停 / 恢复"),
                (4, "我起来了"),
                (5, "敲我一下（测试）"),
                (8, "记录当前画面 → 对局中（Ctrl+Alt+1）"),
                (9, "记录当前画面 → 大厅（Ctrl+Alt+2）"),
                (10, "写一份诊断快照（Ctrl+Alt+3）"),
                (6, "-"),
                (7, "退出"),
            ])
            tray.actions = {
                8: lambda: self.record_screen("match"),
                9: lambda: self.record_screen("lobby"),
                1: self.show_panel,
                2: self.show_mini,
                3: self.toggle_pause,
                4: self.ack,
                5: self.test_reminder,
                201: lambda: self.record_screen("match"),
                202: lambda: self.record_screen("lobby"),
                203: self.dump_debug,
                7: self.quit,
            }
            self.tray = tray if tray.start() else None
        except Exception:
            self.tray = None

    def run(self) -> None:
        if self.cfg.start_minimized and self.tray is not None:
            self.root.after(400, self.root.withdraw)
        self.root.after(1500, win32.trim_working_set)
        self.root.after(60, self._tick)
        if getattr(self, "_resumed", False):
            mins = int(self.engine.sitting_seconds // 60)
            self.toast(f"接着上次的计时：已经坐了 {mins} 分钟")
        # 采样是 2 秒一次（省电），但秒数要一秒一跳，所以单独刷 UI
        self._ui_after = self.root.after(1000, self._ui_tick)
        self.root.mainloop()

    def trace(self, msg: str) -> None:
        """轻量日志：只写一行，排查判定/提醒问题用。"""
        try:
            path = self.data_dir / "sitguard.log"
            with path.open("a", encoding="utf-8") as fh:
                fh.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}" + chr(10))
        except Exception:
            pass

    def fix_panel_geometry(self) -> None:
        """显示模式切换（全屏游戏最小化）后，把面板尺寸掰回正常。"""
        try:
            from .ui.panel import H, W

            if self.panel.mini.win is not None:
                return
            self.root.update_idletasks()
            w = max(int(W * self.scale), self.root.winfo_reqwidth())
            h = max(int(H * self.scale), self.root.winfo_reqheight())
            if abs(self.root.winfo_width() - w) > 40 or abs(self.root.winfo_height() - h) > 40:
                self.root.geometry(f"{w}x{h}")
        except Exception:
            pass

    def _ui_tick(self) -> None:
        try:
            if not self.quitting and (self.root.winfo_viewable()
                                      or self.panel.mini.win is not None):
                self.fix_panel_geometry()
                self.panel.render(self._state())
        except Exception:
            pass
        if not self.quitting:
            self._ui_after = self.root.after(1000, self._ui_tick)

    # ------------------------------------------------------------ 主循环
    def _tick(self) -> None:
        if self.quitting:
            return
        self._save_counter += 1
        if self._save_counter % 5 == 0:      # 大约每 10 秒存一次
            try:
                self.store.save_engine(self.engine.save_state())
            except Exception:
                pass
        try:
            in_match = self.engine.tracker.in_match
            pin = self.monitor.game_hwnd if (self.cfg.stealth_mode and in_match) else 0
            world = self.monitor.sample(pin=pin)
            self.world = world
            events = self.engine.tick(world)
            self._handle(events)
            self._flush()
            self._auto_save()
            if self.tray is not None:
                self.tray.drain()
            # 面板看不见就不重绘（缩到托盘时几乎零 CPU）
            if self.root.winfo_viewable() or self.panel.mini.win is not None:
                self.panel.render(self._state())
        except Exception:
            self._log_exc()
        self._schedule()

    def _schedule(self) -> None:
        interval = self.cfg.poll_seconds
        if self.engine.tracker.in_match:
            interval = self.cfg.game_poll_seconds
        try:
            self._after = self.root.after(int(interval * 1000), self._tick)
        except Exception:
            self._after = None

    def _handle(self, events) -> None:
        for ev in events:
            if isinstance(ev, ReminderDue):
                self.notifier.show(ev)
                if self.tray is not None:
                    self.tray.balloon("摸鱼警长 · 该起来了",
                                      f"你已经坐了 {int(ev.sitting_seconds // 60)} 分钟")
            elif isinstance(ev, StoodUp):
                self.notifier.close()
                self.store.add_stand(ev.sitting_seconds)
                self.store.add_event("stood_up", f"{int(ev.sitting_seconds)}s")
                self.toast("起来了！久坐已归零，这波算你识相")
            elif isinstance(ev, StillSitting):
                self.store.add_event("still_sitting", "")
                self.toast(f"还坐着？{int(self.cfg.renag_min)} 分钟后再敲你一次")
            elif isinstance(ev, MatchEnd):
                if ev.counted:
                    end = time.time()
                    self.store.add_match(ev.game, end - ev.seconds, end, ev.seconds)
                    self.store.add_event("match_end", ev.game)
            elif isinstance(ev, MatchStart):
                self.store.add_event("match_start", ev.game)
            elif isinstance(ev, BreakDetected):
                self.store.add_event("break", f"{int(ev.away_seconds)}s")
            elif isinstance(ev, CheckIn):
                if self.notifier.win is None:
                    self.notifier.show_checkin(ev.idle_seconds,
                                               getattr(ev, "attempt", 1))
                self.store.add_event("checkin", f"{int(ev.idle_seconds)}s")
            elif isinstance(ev, RestEnded):
                try:
                    self.store.add_rest(ev.seconds)
                except Exception:
                    pass
                mins = int(ev.seconds // 60)
                secs = int(ev.seconds % 60)
                self.toast(f"休息了 {mins} 分 {secs} 秒，久坐计时归零")

    def toast(self, text: str, seconds: float = 6.0) -> None:
        self._toast = text
        self._toast_until = time.time() + seconds

    def _flush(self) -> None:
        now = time.time()
        if now - self._last_flush < 12.0:
            return
        self._last_flush = now
        stats = self.engine.pop_stats()
        if stats:
            self.store.add_activity(stats, self.engine.day)

    def _auto_save(self) -> None:
        now = time.time()
        if now - self._last_save < 60.0:
            return
        self._last_save = now
        self._save_cfg()

    def _save_cfg(self) -> None:
        try:
            self.cfg_store.save(self.cfg)
        except Exception:
            self._log_exc()

    # ------------------------------------------------------------ 状态
    def _today(self) -> dict:
        now = time.time()
        if now - self._today_ts > 8.0:
            self._today_cache = self.store.today(self.engine.day)
            self._today_ts = now
        return self._today_cache

    def _state(self) -> dict:
        eng = self.engine
        world = self.world
        # 两次采样之间把当前这一秒补上，显示才不会两秒跳一下
        try:
            elapsed = max(0.0, min(3.0, time.monotonic() - eng.now))
        except Exception:
            elapsed = 0.0
        live = (not eng.paused) and (not eng.away)
        sitting = eng.sitting_seconds + (elapsed if live else 0.0)
        next_due = eng.next_due_in
        if next_due is not None and live:
            next_due = max(0.0, next_due - elapsed)
        match = eng.match
        if match is not None and live and match.state in ("match", "bg"):
            match = replace(match, seconds=match.seconds + elapsed)
        return {
            "now": eng.now + (elapsed if live else 0.0),
            "sitting": sitting,
            "resting": bool(eng.resting),
            "rest_seconds": (eng.rest_seconds if eng.resting else 0.0),
            "interval": max(1.0, self.cfg.reminder_interval_min * 60.0),
            "next_due": next_due,
            "paused": eng.paused,
            "paused_left": max(0.0, eng.pause_until - eng.now),
            "away": eng.away,
            "idle": world.idle_seconds if world else 0.0,
            "activity": eng.activity,
            "match": match,
            "defer": eng.defer_active,
            "pending": eng.pending is not None,
            "stand": eng.awaiting_stand,
            "stand_left": eng.stand_remaining,
            "today": self._today(),
            "toast": self._toast if time.time() < self._toast_until else "",
        }

    # ------------------------------------------------------------ 动作
    def ack(self, reminder_id: int = 0) -> None:
        self.engine.acknowledge()
        if reminder_id:
            self.store.mark_acked(reminder_id)
        self.notifier.close()
        self._refresh()

    def snooze(self, reminder_id: int = 0) -> None:
        self.engine.snooze()
        if reminder_id:
            self.store.mark_acked(reminder_id)
        self.notifier.close()
        self._refresh()

    def dismiss_today(self) -> None:
        self.engine.dismiss_today()
        self.store.mark_all_acked()
        self._save_cfg()
        self.notifier.close()
        self._refresh()

    def toggle_pause(self) -> None:
        if self.engine.paused:
            self.engine.resume()
        else:
            self.engine.pause(30)
        self._save_cfg()
        self._refresh()

    def test_reminder(self) -> None:
        self.show_panel()
        self.notifier.show(None, test=True)

    def apply_config(self, cfg: Config) -> None:
        self.cfg = cfg
        self.engine.set_config(cfg)
        self.monitor.cfg = cfg
        self.lol.enabled = cfg.lol_api
        if cfg.lol_api:
            self.lol.start()
        autostart.sync(cfg.auto_start)
        self._save_cfg()
        self._refresh()

    # ------------------------------------------------------------ 屏幕特征
    def foreground_game(self):
        fg = self.world.foreground if self.world else None
        if not fg or not fg.exe:
            return None
        rule = self.db.rule(fg.exe) or self.db.rule_by_title(fg.title)
        return (fg, rule) if rule else None

    def record_screen(self, label: str) -> dict:
        item = self.foreground_game()
        if item is None:
            return {"ok": False, "reason": "先把游戏窗口切到最前面，再来记录"}
        fg, rule = item
        res = self.screen.record(fg.exe, label, fg.monitor or None)
        res["exe"] = fg.exe
        res["game"] = rule.label
        if res.get("ok"):
            self.toast(f"已记录《{rule.label}》的{'对局' if label == 'match' else '大厅'}画面")
            if self.tray is not None:
                self.tray.balloon("摸鱼警长 · 记好了",
                                  f"《{rule.label}》{'对局中' if label == 'match' else '大厅'}画面已记录")
        else:
            self.toast("没记上：" + str(res.get("reason", "未知原因")))
        return res

    def dump_debug(self) -> dict:
        """把当前世界快照、对局状态机写进文件，排查“为什么判定不对”用。"""
        import json

        world = self.world
        data = {
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "sitting": round(self.engine.sitting_seconds, 1),
            "defer": self.engine.defer_active,
            "pending": self.engine.pending is not None,
            "settled": round(self.engine.sitting_seconds / 60, 1),
            "world": {
                "idle": round(world.idle_seconds, 1) if world else None,
                "d3d_fullscreen": bool(world.d3d_fullscreen) if world else None,
                "cpu": {k: round(v, 1) for k, v in (world.cpu.items() if world else [])},
                "windows": [
                    {"exe": w.exe, "title": w.title[:60], "fg": w.foreground,
                     "full": w.fullscreen, "geom_missing": w.geom_missing,
                     "cursor_hidden": w.cursor_hidden,
                     "monitor": list(w.monitor)}
                    for w in (world.windows if world else [])
                ],
            },
            "tracks": [
                {"exe": k, "state": v.state, "detail": v.detail,
                 "age": round(self.engine.now - v.start_t, 1)}
                for k, v in self.engine.tracker.tracks.items()
            ],
            "screen": (world.screen.__dict__ if world and world.screen else None),
        }
        path = self.data_dir / "debug-world.json"
        try:
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                            encoding="utf-8")
            self.toast("诊断快照已写入 debug-world.json")
            if self.tray is not None:
                self.tray.balloon("摸鱼警长 · 快照已保存", str(path))
        except Exception:
            pass
        return data

    def screen_status(self) -> dict:
        item = self.foreground_game()
        if item is None:
            return {"ok": False, "reason": "前台不是游戏"}
        fg, rule = item
        data = self.screen.load(fg.exe)
        dist = self.screen.compare(fg.exe, self.screen.grab(fg.monitor or None))
        return {
            "ok": True,
            "exe": fg.exe,
            "game": rule.label,
            "has_match": bool(data.get("match")),
            "has_lobby": bool(data.get("lobby")),
            "distance": dist,
        }

    def clear_screen(self) -> None:
        item = self.foreground_game()
        if item is not None:
            self.screen.clear(item[0].exe)

    # ------------------------------------------------------------ 窗口
    def show_panel(self) -> None:
        try:
            if self.panel.mini.win is not None:
                self.panel.mini.hide()
            self.root.deiconify()
            self.root.lift()
            self._refresh()
        except Exception:
            pass

    def show_mini(self) -> None:
        try:
            self.root.withdraw()
            self.root.after(800, win32.trim_working_set)
            self.panel.mini.show()
            self.panel.mini.render(self._state())
        except Exception:
            self._log_exc()
            self.show_panel()

    def open_settings(self) -> None:
        try:
            SettingsDialog(self)
        except Exception:
            self._log_exc()

    def _refresh(self) -> None:
        try:
            self.panel.render(self._state())
        except Exception:
            pass

    # ------------------------------------------------------------ 关闭
    def on_close(self) -> None:
        if self.tray is not None:
            try:
                self.root.withdraw()
                self.root.after(800, win32.trim_working_set)
            except Exception:
                pass
            return
        self.quit()

    def quit(self) -> None:
        if self.quitting:
            return
        self.quitting = True
        try:
            self.store.save_engine(self.engine.save_state())
        except Exception:
            pass
        for job in (self._after, getattr(self, "_ui_after", None)):
            try:
                if job is not None:
                    self.root.after_cancel(job)
            except Exception:
                pass
        try:
            self.notifier.close()
        except Exception:
            pass
        stats = self.engine.pop_stats()
        if stats:
            self.store.add_activity(stats, self.engine.day)
        self._save_cfg()
        self.store.close()
        self.lol.stop()
        if self.tray is not None:
            self.tray.stop()
            time.sleep(0.15)
        try:
            self.root.destroy()
        except Exception:
            pass

    # ------------------------------------------------------------ 其它
    def _log_exc(self) -> None:
        try:
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(time.strftime("[%Y-%m-%d %H:%M:%S] "))
                f.write(traceback.format_exc())
                f.write("\n")
        except Exception:
            pass

    # ------------------------------------------------------------ 自检
    def selftest_report(self) -> dict:
        world = self.monitor.sample()
        self.world = world
        events = self.engine.tick(world)
        self.panel.render(self._state())
        self.root.update_idletasks()
        return {
            "python": sys.version.split()[0],
            "scale": round(self.scale, 2),
            "foreground": (world.foreground.exe if world.foreground else ""),
            "fullscreen": bool(world.foreground.fullscreen) if world.foreground else False,
            "idle": round(world.idle_seconds, 1),
            "windows": len(world.windows),
            "cpu": {k: round(v, 1) for k, v in world.cpu.items()},
            "lol": bool(world.lol and world.lol.in_game),
            "screen": (world.screen.label, round(world.screen.dist, 3)) if world.screen else None,
            "games_loaded": len(self.db.by_exe),
            "events": [e.kind for e in events],
            "state": {
                "sitting": round(self.engine.sitting_seconds, 1),
                "next_due": self.engine.next_due_in,
                "paused": self.engine.paused,
                "activity": self.engine.activity.category,
                "match": self.engine.match.game if self.engine.match else None,
            },
            "categories": sorted(CATEGORY_LABELS)[:3],
        }

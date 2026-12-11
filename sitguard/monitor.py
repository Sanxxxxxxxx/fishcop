"""把 Win32 传感器组装成 World 快照。

性能策略（为了「轻」）：
  · 每一拍只问「前台是谁」——1 次 GetForegroundWindow + 1 次取进程名（有缓存）；
  · 完整枚举全桌面每 full_scan_seconds（默认 10 秒）才做一次；
  · CPU 只采前台/对局中那一个进程，而且最多每秒一次；
  · 屏幕指纹只在前台是有指纹的游戏时才抓，10×10 缩略图，开销 1~2ms。
"""

from __future__ import annotations

import os
import time

from . import win32
from .config import Config
from .lol import LoLClient
from .screen import ScreenProbe
from .world import LolSnapshot, ScreenSignal, WindowInfo, World

_EXE_TTL = 120.0


class Monitor:
    def __init__(self, cfg: Config, game_exes: set[str], lol: LoLClient | None = None,
                 screen: ScreenProbe | None = None):
        self.cfg = cfg
        self.game_exes = {e.lower() for e in game_exes}
        self.lol = lol
        self.screen = screen
        self.self_pid = os.getpid()
        self._wins: dict[int, dict] = {}
        self._last_scan = 0.0
        self._last_title: dict[int, float] = {}
        self._ident: dict[int, tuple[str, str, float]] = {}
        self._cpu: dict[int, tuple[float | None, float]] = {}
        self._cpu_out: dict[str, float] = {}
        self._cpu_ts = 0.0
        self._screen_ts = 0.0
        self.last_fg = 0
        self.game_hwnd = 0
        self.samples = 0

    # ------------------------------------------------------------ 采样
    def sample(self, pin: int = 0) -> World:
        now = time.monotonic()
        fg = self._foreground()
        fg_pid = win32.window_pid(fg) if fg else 0
        idle = win32.idle_seconds()
        hidden = win32.cursor_hidden()
        notif = win32.shell_notification_state()

        stealth = bool(pin and self.cfg.stealth_mode)
        if not stealth and (now - self._last_scan >= self.cfg.full_scan_seconds
                            or not self._wins):
            self._scan(now)
            self._last_scan = now
        if fg and fg not in self._wins:
            self._remember(fg, fg_pid, now)

        windows = self._build(fg, now, hidden)
        cpu = self._cpu_sample(now, fg, fg_pid, windows)
        screen = self._screen_signal(now, fg)
        self.samples += 1

        lol_snap: LolSnapshot | None = None
        if self.lol is not None and self.cfg.lol_api:
            lol_snap = self.lol.snapshot()

        return World(
            t=now,
            idle_seconds=idle,
            windows=tuple(windows),
            cpu=cpu,
            d3d_fullscreen=(notif == win32.QUNS_RUNNING_D3D_FULL_SCREEN),
            lol=lol_snap,
            screen=screen,
        )

    # ------------------------------------------------------------ 内部
    def _foreground(self) -> int:
        hwnd = win32.foreground_window()
        pid = win32.window_pid(hwnd) if hwnd else 0
        if hwnd and pid == self.self_pid:
            # 前台是我们自己：沿用上一个别人的窗口
            if self.last_fg and win32.is_window(self.last_fg):
                return self.last_fg
            alt = self._top_foreign_window()
            if alt:
                self.last_fg = alt
            return alt
        if hwnd:
            self.last_fg = hwnd
        return hwnd

    def _top_foreign_window(self) -> int:
        for hwnd in win32.enum_windows()[:60]:
            if win32.window_pid(hwnd) == self.self_pid:
                continue
            if win32.window_text(hwnd) and not win32.is_iconic(hwnd):
                return hwnd
        return 0

    def _scan(self, now: float) -> None:
        seen = set()
        for hwnd in win32.enum_windows():
            if not hwnd or hwnd in seen:
                continue
            pid = win32.window_pid(hwnd)
            if pid == self.self_pid:
                continue
            title = win32.window_text(hwnd)
            if not title:
                continue
            seen.add(hwnd)
            self._remember(hwnd, pid, now, title)
        for hwnd in list(self._wins):
            if hwnd not in seen:
                self._wins.pop(hwnd, None)
                self._last_title.pop(hwnd, None)
        if self.samples % 40 == 0:
            self._prune(now)

    def _remember(self, hwnd: int, pid: int, now: float, title: str | None = None) -> None:
        exe, cls = self._identify(hwnd, pid, now)
        if title is None:
            title = win32.window_text(hwnd)
        self._wins[hwnd] = {"pid": pid, "exe": exe, "cls": cls, "title": title, "ts": now}
        self._last_title[hwnd] = now

    def _build(self, fg: int, now: float, hidden: bool) -> list[WindowInfo]:
        out: list[WindowInfo] = []
        for hwnd, info in list(self._wins.items()):
            if not win32.is_window(hwnd):
                self._wins.pop(hwnd, None)
                continue
            exe = info["exe"]
            is_fg = hwnd == fg
            # 标题只给「前台」和「游戏」刷新，其它用缓存
            if is_fg or exe in self.game_exes:
                if now - self._last_title.get(hwnd, 0.0) >= 1.0:
                    info["title"] = win32.window_text(hwnd)
                    self._last_title[hwnd] = now
            fs = mx = missing = False
            rect = None
            mon = (0, 0, 0, 0)
            if is_fg or exe in self.game_exes:
                mon = win32.monitor_rect(hwnd) or mon
                if not win32.is_iconic(hwnd):
                    rect = win32.window_rect(hwnd)
                    if rect is None:
                        missing = True
                    else:
                        fs, mx = win32.is_fullscreen(hwnd, rect, mon)
            out.append(WindowInfo(
                hwnd=hwnd, pid=info["pid"], exe=exe, title=info["title"],
                cls=info["cls"], fullscreen=fs, geom_missing=missing, rect=rect,
                maximized=mx, foreground=is_fg,
                cursor_hidden=bool(is_fg and hidden),
                monitor=mon,
            ))
            if is_fg and exe in self.game_exes:
                self.game_hwnd = hwnd
        if fg and not any(w.foreground for w in out):
            # 前台窗口不在缓存里（比如刚弹出）：补一条
            pid = win32.window_pid(fg)
            exe, cls = self._identify(fg, pid, now)
            mon = win32.monitor_rect(fg) or (0, 0, 0, 0)
            fs, mx = win32.is_fullscreen(fg, win32.window_rect(fg), mon)
            out.append(WindowInfo(
                hwnd=fg, pid=pid, exe=exe, title=win32.window_text(fg), cls=cls,
                foreground=True, cursor_hidden=hidden, fullscreen=fs,
                geom_missing=(win32.window_rect(fg) is None), maximized=mx,
                monitor=mon,
            ))
        return out

    def _identify(self, hwnd: int, pid: int, now: float) -> tuple[str, str]:
        cached = self._ident.get(hwnd)
        if cached and now - cached[2] < _EXE_TTL:
            return cached[0], cached[1]
        path = win32.process_image_name(pid) if pid > 0 else ""
        exe = os.path.basename(path).lower() if path else ""
        cls = win32.window_class(hwnd)
        self._ident[hwnd] = (exe, cls, now)
        return exe, cls

    def _cpu_sample(self, now: float, fg: int, fg_pid: int, windows) -> dict[str, float]:
        if not self.cfg.cpu_sampling or now - self._cpu_ts < 1.0:
            return self._cpu_out
        self._cpu_ts = now
        targets: dict[int, str] = {}
        if fg_pid:
            exe = next((w.exe for w in windows if w.hwnd == fg), "")
            targets[fg_pid] = exe
        for w in windows:
            if w.exe in self.game_exes and w.pid not in targets:
                targets[w.pid] = w.exe
        for pid, exe in targets.items():
            total = win32.process_times(pid)
            prev = self._cpu.get(pid)
            self._cpu[pid] = (total, now)
            if total is not None and prev and prev[0] is not None:
                wall = now - prev[1]
                if wall > 0.5:
                    pct = (total - prev[0]) / wall * 100.0
                    if pct > self._cpu_out.get(exe, -1.0):
                        self._cpu_out[exe] = pct
        return self._cpu_out

    def _screen_signal(self, now: float, fg: int) -> ScreenSignal | None:
        if self.screen is None or not fg or not self.cfg.screen_check:
            return None
        if now - self._screen_ts < self.cfg.screen_interval:
            return None
        info = self._wins.get(fg)
        if not info or info["exe"] not in self.game_exes:
            return None
        exe = info["exe"]
        if not self.screen.has(exe):
            return None
        self._screen_ts = now
        rect = win32.monitor_rect(fg) or None
        label, dist = self.screen.classify(exe, rect)
        return ScreenSignal(label=label, dist=dist, exe=exe)

    def _prune(self, now: float) -> None:
        self._ident = {k: v for k, v in self._ident.items() if now - v[2] < _EXE_TTL * 2}
        if len(self._cpu) > 64:
            self._cpu = {k: v for k, v in self._cpu.items() if now - v[1] < 60}

    # ------------------------------------------------------------ 自检
    def probe(self) -> dict:
        w = self.sample()
        fg = w.foreground
        return {
            "foreground_exe": fg.exe if fg else "",
            "foreground_title": fg.title if fg else "",
            "fullscreen": bool(fg.fullscreen) if fg else False,
            "cursor_hidden": bool(fg.cursor_hidden) if fg else False,
            "idle_seconds": round(w.idle_seconds, 1),
            "d3d_fullscreen": w.d3d_fullscreen,
            "windows": len(w.windows),
            "cpu": {k: round(v, 1) for k, v in w.cpu.items()},
            "lol": bool(w.lol and w.lol.in_game),
            "screen": (w.screen.label, round(w.screen.dist, 3)) if w.screen else None,
        }
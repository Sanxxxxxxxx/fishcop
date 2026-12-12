"""提醒弹窗：大肥鱼警长从屏幕右下角爬上来，敲两下屏幕，然后冒出气泡。

实现要点：
  · 无边框 Toplevel + `-transparentcolor` 抠色，窗口本身是透明的，只看得见鱼和气泡；
  · 鱼用 PIL 现画（或读 assets/fish 里的素材），一帧一帧 after() 播放；
  · 不抢焦点、不挡鼠标（气泡可点，其它区域穿透不了，但窗口很小）；
  · 只在「没有被对局压住」时才会被调用 —— 引擎对局中根本不会发提醒事件。
"""

from __future__ import annotations

import os
import tkinter as tk

from .. import win32
from ..events import ReminderDue
from ..util import fmt_hm
from . import theme

try:
    import winsound
except Exception:  # pragma: no cover
    winsound = None

MAGIC = "#FF00FE"      # 抠掉的透明色（几乎不会出现在界面里）
W, H = 460, 620
POPUP_SCALE = 0.72      # 相对面板 DPI 再缩一圈：面积约原来的一半
FONT_SCALE = 0.80       # 字号缩得少一点，保证还能看清


def _f(px, bold: bool = False):
    return theme.font(max(7, int(round(px * FONT_SCALE))), bold)


class Notifier:
    def __init__(self, root: tk.Tk, app):
        self.root = root
        self.app = app
        self.win: tk.Toplevel | None = None
        self.canvas: tk.Canvas | None = None
        self._timer: str | None = None
        self._left = 0
        self._reminder_id = 0
        self._frames: dict[str, object] = {}
        self._pending_hwnd = 0
        self._checkin_idle = 0.0
        self._checkin_attempt = 1
        self._frame_size = 0
        self._fish_item = None
        self._anim_job: str | None = None

    # ------------------------------------------------------------ 对外
    def show(self, ev: ReminderDue | None = None, test: bool = False,
             allow_minimize: bool = True, checkin_idle: float = 0.0) -> None:
        cfg = self.app.cfg

        # 独占全屏游戏会盖住一切窗口：先把它最小化，等系统切回桌面再弹
        fg = self.app.world.foreground if self.app.world is not None else None
        game_fg = (fg is not None and fg.hwnd and fg.pid != os.getpid()
                   and self.app.db.rule(fg.exe) is not None)
        covering = self._exclusive_fullscreen(fg)
        self.app.trace("show: fg=%r rule=%s covering=%s d3d=%s allow=%s" % (
            (fg.exe if fg else None), bool(game_fg), covering,
            bool(self.app.world.d3d_fullscreen if self.app.world else False), allow_minimize))
        if allow_minimize and cfg.force_front and game_fg and covering:
            self._pending_hwnd = fg.hwnd
            try:
                win32.minimize_window(fg.hwnd)
            except Exception:
                pass
            self.app.toast("警长把游戏叫到一边了，看完再切回去")
            self.app.fix_panel_geometry()
            # 全屏切换会改分辨率，等 1.2 秒让桌面稳定再摆弹窗
            self.root.after(1200, lambda: self.show(ev, test, False, checkin_idle))
            return

        # 有些游戏被最小化后会自己抢回前台，弹之前再确认一次
        hwnd = getattr(self, "_pending_hwnd", 0)
        if hwnd and win32.is_window(hwnd) and not win32.is_iconic(hwnd):
            try:
                win32.minimize_window(hwnd)
            except Exception:
                pass

        self.close()
        self._checkin_idle = float(checkin_idle)      # close() 会清空，所以放在它之后
        if cfg.sound and winsound is not None:
            try:
                winsound.MessageBeep(0x00000040)
            except Exception:
                pass
            try:
                if self.app.world is not None and self.app.world.d3d_fullscreen:
                    import threading

                    def _knock() -> None:
                        for freq in (760, 990, 1180):
                            try:
                                winsound.Beep(freq, 110)
                            except Exception:
                                break
                    threading.Thread(target=_knock, daemon=True).start()
            except Exception:
                pass

        s = (self.app.scale if hasattr(self.app, "scale") else 1.0) * POPUP_SCALE
        w, h = int(W * s), int(H * s)
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.configure(bg=MAGIC)
        win.attributes("-topmost", True)
        try:
            win.attributes("-transparentcolor", MAGIC)
        except Exception:
            win.configure(bg=theme.PAGE)
        canvas = tk.Canvas(win, width=w, height=h, bg=MAGIC,
                           highlightthickness=0, bd=0)
        canvas.pack()

        # 右下角。注意要用 Tk 自己的屏幕尺寸：这个窗口是虚拟化坐标，
        # 混用 GetSystemMetrics 的物理尺寸会算到屏幕外面去。
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        x = max(0, sw - w - int(16 * s))
        y = max(0, sh - h - int(52 * s))
        win.geometry(f"{w}x{h}+{x}+{y}")

        self.win = win
        self.canvas = canvas
        self._scale = s
        self._reminder_id = 0
        if ev is not None and not test:
            self._reminder_id = self.app.store.add_reminder(
                ev.sitting_seconds, ev.deferred, ev.deferred_seconds, ev.game
            )

        title, body, hint = self._texts(ev, test)
        # 弹出来之后实测一次：有没有被游戏盖住
        self.root.after(260, self._ensure_visible)

        if not cfg.fish_anim:
            self._bubble(title, body, hint, y_from=int(60 * s))
            return

        size = int(200 * s)
        self._frame_size = size
        fish_x = int(250 * s)
        fish_y_final = int(470 * s)
        self._fish_item = canvas.create_image(fish_x, h + size // 2,
                                              image=self._sprite("climb1", size),
                                              anchor="center")
        self._climb(fish_x, fish_y_final, h + size // 2,
                    lambda: self._tap(title, body, hint))

    def _exclusive_fullscreen(self, fg) -> bool:
        """只有真正的独占全屏才需要让游戏挪开。

        无边框全屏 / 窗口化的游戏，普通置顶窗口能画在它上面，别去动它。
        """
        world = self.app.world
        if fg is None or world is None or not world.d3d_fullscreen:
            return False
        rect = fg.rect or win32.window_rect(fg.hwnd)
        mon = fg.monitor
        if not rect or not mon or mon[2] <= mon[0] or mon[3] <= mon[1]:
            return False
        area = (rect[2] - rect[0]) * (rect[3] - rect[1])
        whole = (mon[2] - mon[0]) * (mon[3] - mon[1])
        return whole > 0 and area >= 0.95 * whole

    def _ensure_visible(self) -> None:
        """弹出来 0.26 秒后复查：只有独占全屏（会盖住一切窗口）才把游戏收起来。"""
        try:
            if self.win is None:
                return
            mine = int(self.win.winfo_id())
            world = self.app.world
            fg = world.foreground if world is not None else None
            if fg is None or not fg.hwnd or fg.pid == os.getpid():
                return
            try:
                self.app.trace("popup rect=%s screen=%s fg=%s d3d=%s" % (
                    win32.window_rect(mine), win32.screen_size(), fg.exe,
                    getattr(world, "d3d_fullscreen", None)))
            except Exception:
                pass
            # 只有独占全屏才动手；无边框/窗口化的游戏能画在它上面，不碰它
            if not self._exclusive_fullscreen(fg):
                return
            win32.minimize_window(fg.hwnd)
            self.win.lift()
            win32.force_foreground(mine)
        except Exception:
            pass

    def show_checkin(self, idle_seconds: float, attempt: int = 1) -> None:
        """长时间没操作时问一句还在不在（复用同一个鱼弹窗，最多问两次）。"""
        self._checkin_attempt = int(attempt)
        self.show(None, False, True, max(60.0, float(idle_seconds)))

    def _checkin_here(self) -> None:
        self._checkin_idle = 0.0
        self.close()
        try:
            self.app.engine.resolve_checkin(True)
        except Exception:
            pass
        self.app.toast("好，那就继续计时")

    def _checkin_rest(self) -> None:
        self._checkin_idle = 0.0
        self.close()
        try:
            self.app.engine.resolve_checkin(False)
        except Exception:
            pass
        self.app.toast("算你休息，计时有功")

    def close(self) -> None:
        for attr in ("_timer", "_anim_job"):
            job = getattr(self, attr, None)
            if job is not None:
                try:
                    self.root.after_cancel(job)
                except Exception:
                    pass
                setattr(self, attr, None)
        pending_checkin = self._checkin_idle
        self._checkin_idle = 0.0
        if pending_checkin:
            try:
                self.app.engine.resolve_checkin(False)
            except Exception:
                pass
        try:
            self._frames.clear()          # 释放 PIL 帧，弹窗关了就别占着
        except Exception:
            pass
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
            self.win = None
            self.canvas = None
            self._fish_item = None

    # ------------------------------------------------------------ 动画
    def _sprite(self, kind: str, size: int):
        """第一次弹提醒时才 import PIL，平时不占内存。"""
        key = f"{kind}:{size}"
        if key not in self._frames:
            from PIL import ImageTk

            from .fish import flatten_on, frame_image

            magic = tuple(int(MAGIC[i:i + 2], 16) for i in (1, 3, 5))
            img = flatten_on(frame_image(kind, size).convert("RGBA"), magic)
            self._frames[key] = ImageTk.PhotoImage(img)
        return self._frames[key]

    def _climb(self, x: int, y_to: int, y_from: int, done) -> None:
        if self.canvas is None:
            return
        steps = 9
        kinds = ["climb1", "climb2", "climb3"]
        s = self._scale
        delay = max(24, int(46 / max(0.5, self.app.cfg.fish_speed)))

        def step(i: int) -> None:
            if self.canvas is None:
                return
            frac = i / steps
            # 缓出：先快后慢，像真的爬上来
            ease = 1 - (1 - frac) ** 2
            y = int(y_from + (y_to - y_from) * ease)
            kind = kinds[min(len(kinds) - 1, i * len(kinds) // steps)]
            try:
                self.canvas.coords(self._fish_item, x + int(6 * s * (1 if i % 2 else -1)), y)
                self.canvas.itemconfigure(self._fish_item,
                                          image=self._sprite(kind, self._frame_size))
            except Exception:
                return
            if i >= steps:
                done()
            else:
                self._anim_job = self.root.after(delay, lambda: step(i + 1))

        step(0)

    def _tap(self, title: str, body: str, hint: str) -> None:
        if self.canvas is None:
            return
        s = self._scale
        base_y = int(470 * s)
        self._bubble(title, body, hint, y_from=int(60 * s))
        seq = ["tap", "idle", "tap", "climb3"]

        def frame(i: int) -> None:
            if self.canvas is None or self._fish_item is None:
                return
            try:
                self.canvas.itemconfigure(self._fish_item,
                                          image=self._sprite(seq[i], self._frame_size))
                self.canvas.coords(self._fish_item, int(250 * s),
                                   base_y + (int(6 * s) if seq[i] == "tap" else 0))
            except Exception:
                return
            if i + 1 < len(seq):
                self._anim_job = self.root.after(110, lambda: frame(i + 1))

        frame(0)

    # ------------------------------------------------------------ 气泡
    def _texts(self, ev: ReminderDue | None, test: bool) -> tuple[str, str, str]:
        if getattr(self, "_checkin_idle", 0):
            mins = max(1, int(self._checkin_idle // 60))
            if getattr(self, "_checkin_attempt", 1) >= 2:
                return (
                    "再问一次：还在吗？",
                    f"已经 {mins} 分钟没动静了。这次不理，我就不再打扰。",
                    "点「我还在」继续计时；不回就当你不在，之后不再问。",
                )
            return (
                "还在吗？",
                f"{mins} 分钟没动静了。还在就回我一句，起身走动就当休息。",
                "点「我还在」继续计时；不理我，十分钟后再问一次。",
            )
        if test:
            return ("敲一下屏幕！",
                    "这是一条测试提醒。真的久坐提醒会在你连续坐满设定时长后出现。",
                    "不用点任何按钮 —— 站起来走两步，警长会自己发现。")
        sitting = ev.sitting_seconds if ev else 0.0
        if ev is not None and ev.deferred and ev.game:
            m = fmt_hm(ev.match_seconds) if ev.match_seconds else "一局"
            return ("这局打完了，起来！",
                    f"刚才《{ev.game}》那局 {m}，警长一直蹲在角落没敢出声。"
                    f"现在你已经坐了 {fmt_hm(sitting)}。",
                    "对局中绝不打扰你，这是规矩。现在该动一动了。")
        if ev is not None and ev.reason == "renag":
            return ("还坐着呢？",
                    f"警长敲了第二遍。你已经连续坐了 {fmt_hm(sitting)}。",
                    "不用回消息，站一下就行。")
        return ("敲你屏幕！",
                f"椅子已经被你捂热 {fmt_hm(sitting)} 了，站起来走两步吧。",
                "不用点任何按钮 —— 你只要离开键盘，警长就当你起来了。")

    def _bubble(self, title: str, body: str, hint: str, y_from: int = 0) -> None:
        if self.canvas is None:
            return
        s = self._scale
        c = self.canvas
        w = int(440 * s)
        h = int(300 * s)
        x0, y0 = int(8 * s), y_from
        theme.round_rect(c, x0, y0, x0 + w, y0 + h, int(24 * s),
                         fill=theme.CARD, outline=theme.LINE, width=max(1, int(1.5 * s)))
        # 指向鱼的小尾巴
        c.create_polygon(
            [x0 + w * 0.58, y0 + h - 2, x0 + w * 0.74, y0 + h - 2,
             x0 + w * 0.66, y0 + h + int(26 * s)],
            fill=theme.CARD, outline=theme.LINE, width=max(1, int(1.5 * s)),
        )
        c.create_polygon(
            [x0 + w * 0.585, y0 + h - 4, x0 + w * 0.735, y0 + h - 4,
             x0 + w * 0.66, y0 + h + int(20 * s)],
            fill=theme.CARD, outline="",
        )

        pad = int(26 * s)
        c.create_text(x0 + pad, y0 + int(26 * s), anchor="nw",
                      text="摸鱼警长 · 查岗" if self._checkin_idle else "摸鱼警长 · 敲屏幕执法",
                      fill=theme.ACCENT, font=_f(9, True))
        c.create_text(x0 + pad, y0 + int(48 * s), anchor="nw", text=title,
                      fill=theme.INK, font=_f(17, True))
        c.create_text(x0 + pad, y0 + int(88 * s), anchor="nw", text=body,
                      fill=theme.MUTED, font=_f(10), width=w - 2 * pad)
        c.create_text(x0 + pad, y0 + int(160 * s), anchor="nw", text=hint,
                      fill=theme.DIM, font=_f(9), width=w - 2 * pad)

        btns = tk.Frame(c, bg=theme.CARD)
        c.create_window(x0 + pad, y0 + h - int(58 * s), anchor="nw", window=btns)
        if getattr(self, "_checkin_idle", 0):
            self._button(btns, "我还在", self._checkin_here, "primary", s)
            self._button(btns, "刚起来了", self._checkin_rest, "ghost", s)
        else:
            self._button(btns, "我起来了", self._ack, "primary", s)
            self._button(btns, f"{int(self.app.cfg.snooze_min)} 分钟后再喊", self._snooze,
                         "ghost", s)
            self._button(btns, "今天别喊了", self._dismiss, "soft", s)

        # 右上角：关闭按钮（×）+ 自动收起倒计时
        bx = x0 + w - int(22 * s)
        by = y0 + int(24 * s)
        rad = int(11 * s)
        ring = c.create_oval(bx - rad, by - rad, bx + rad, by + rad,
                             fill=theme.CARD_SOFT, outline="")
        cross = c.create_text(bx, by, text="×", fill=theme.MUTED,
                              font=_f(12, True))
        for item in (ring, cross):
            c.tag_bind(item, "<Button-1>", lambda e: self.close())
            c.tag_bind(item, "<Enter>", lambda e: c.configure(cursor="hand2"))
            c.tag_bind(item, "<Leave>", lambda e: c.configure(cursor=""))

        self._left = int(self.app.cfg.popup_seconds)
        self._count = c.create_text(x0 + w - pad - int(28 * s), y0 + int(26 * s),
                                    anchor="ne", text="", fill=theme.DIM,
                                    font=_f(8))
        self._tick_countdown()

    def _button(self, parent, text: str, command, kind: str, s: float) -> None:
        palette = {
            "primary": (theme.ACCENT, "#FFFFFF", theme.ACCENT_DARK),
            "ghost": (theme.CARD_SOFT, theme.INK, theme.LINE),
            "soft": (theme.CARD, theme.DIM, theme.CARD_SOFT),
        }
        bg, fg, hover = palette[kind]
        lbl = tk.Label(parent, text=text, bg=bg, fg=fg, font=_f(9, True),
                       padx=int(13 * s), pady=int(7 * s), cursor="hand2")
        lbl.pack(side="left", padx=(0, int(8 * s)))
        lbl.bind("<Button-1>", lambda e: command())
        lbl.bind("<Enter>", lambda e: lbl.configure(bg=hover))
        lbl.bind("<Leave>", lambda e: lbl.configure(bg=bg))

    # ------------------------------------------------------------ 计时
    def _tick_countdown(self) -> None:
        if self.win is None or self.canvas is None:
            return
        self._left -= 1
        if self._left <= 0:
            self.close()
            return
        try:
            self.canvas.itemconfigure(self._count, text=f"{self._left}s 后自动收起")
        except Exception:
            return
        self._timer = self.root.after(1000, self._tick_countdown)

    def _ack(self) -> None:
        self.close()
        self.app.ack(reminder_id=self._reminder_id)

    def _snooze(self) -> None:
        self.close()
        self.app.snooze(reminder_id=self._reminder_id)

    def _dismiss(self) -> None:
        self.close()
        self.app.dismiss_today()
"""设置窗口（浅色）。"""

from __future__ import annotations

import os
import tkinter as tk

from ..autostart import is_enabled as autostart_enabled
from ..config import GameRuleCfg
from . import theme


def _spin(parent, s, lo, hi, value, inc=1, width=6):
    var = tk.StringVar(value=str(int(value) if float(value).is_integer() else value))
    box = tk.Spinbox(
        parent, from_=lo, to=hi, increment=inc, textvariable=var, width=width,
        bg=theme.CARD_SOFT, fg=theme.INK, buttonbackground=theme.LINE,
        insertbackground=theme.INK, relief="flat", bd=0, justify="center",
        highlightthickness=1, highlightbackground=theme.LINE,
        highlightcolor=theme.ACCENT, font=theme.font(10),
    )
    return box, var


class SettingsDialog:
    def __init__(self, app):
        self.app = app
        self.cfg = app.cfg
        s = app.scale
        self.s = s
        top = tk.Toplevel(app.root)
        top.configure(bg=theme.PAGE)
        top.title("设置 · 摸鱼警长")
        top.resizable(False, False)
        top.transient(app.root)
        try:
            top.grab_set()
        except Exception:
            pass
        self.top = top
        self.width = int(640 * s)
        top.geometry(f"{self.width}x{int(680 * s)}+0+0")

        header = tk.Frame(top, bg=theme.PAGE, padx=int(22 * s), pady=int(14 * s))
        header.pack(fill="x")
        tk.Label(header, text="设置", bg=theme.PAGE, fg=theme.INK,
                 font=theme.font(15, True)).pack(anchor="w")
        tk.Label(header, text="全部数据只存本机，唯一联网动作是问一下 127.0.0.1。",
                 bg=theme.PAGE, fg=theme.DIM, font=theme.font(8)).pack(
            anchor="w", pady=(int(2 * s), int(8 * s)))

        bar = tk.Frame(top, bg=theme.PAGE, padx=int(22 * s), pady=int(8 * s))
        bar.pack(side="bottom", fill="x")

        self.canvas = tk.Canvas(top, bg=theme.PAGE, highlightthickness=0, bd=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        wrap = tk.Frame(self.canvas, bg=theme.PAGE, padx=int(22 * s), pady=int(4 * s))
        self._scroll_win = self.canvas.create_window((0, 0), window=wrap, anchor="nw")

        def _sync(_event=None):
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
            self.canvas.itemconfigure(self._scroll_win, width=self.canvas.winfo_width())

        wrap.bind("<Configure>", _sync)
        self.canvas.bind("<Configure>", _sync)
        top.bind_all("<MouseWheel>", self._on_wheel)
        top.bind("<Destroy>", lambda e: self._unbind_wheel(), add="+")

        self.vars: dict[str, tk.Variable] = {}

        # ---------------- 提醒 ----------------
        g1 = self._group(wrap, "提醒")
        self._field(g1, 0, 0, "坐多久喊一次（分钟）", "interval",
                    self.cfg.reminder_interval_min, 1, 180, 5)
        self._field(g1, 0, 1, "再等一会儿（分钟）", "snooze", self.cfg.snooze_min, 1, 120, 1)
        self._field(g1, 1, 0, "没起来就再喊（分钟）", "renag", self.cfg.renag_min, 1, 120, 1)
        self._field(g1, 1, 1, "弹窗停留（秒）", "popup", self.cfg.popup_seconds, 5, 600, 5)
        self._check(g1, 2, 0, "敲屏幕时带音效", "sound", self.cfg.sound)

        # ---------------- 起身判定 ----------------
        g2 = self._group(wrap, "起身判定（不用按任何键）")
        self._field(g2, 0, 0, "没输入多久 = 你起来了（秒）", "stand_idle",
                    self.cfg.stand_up_idle, 5, 120, 1)
        self._field(g2, 0, 1, "观察窗口（秒）", "stand_window",
                    self.cfg.stand_up_window, 20, 600, 5)
        self._check(g2, 1, 0, "鱼从右下角爬上来敲屏幕", "fish", self.cfg.fish_anim)
        self._check(g2, 1, 1, "独占全屏游戏才把游戏最小化（窗口化/无边框直接盖在上面提醒）", "force_front",
                    self.cfg.force_front)

        # ---------------- 人在不在 ----------------
        g3 = self._group(wrap, "人在不在")
        self._field(g3, 0, 0, "多久没输入算离开（分钟）", "idle",
                    self.cfg.idle_away_seconds / 60, 0.5, 60, 0.5)
        self._field(g3, 0, 1, "离开多久算休息（分钟）", "break",
                    self.cfg.break_reset_seconds / 60, 1, 120, 0.5)

        # ---------------- 游戏 ----------------
        g4 = self._group(wrap, "游戏")
        self._field(g4, 0, 0, "判定开局需要持续（秒）", "enter",
                    self.cfg.match_enter_confirm, 0, 60, 1)
        self._field(g4, 0, 1, "判定局末需要持续（秒）", "exit",
                    self.cfg.match_exit_confirm, 1, 120, 1)
        self._field(g4, 1, 0, "短于此时长不算一局（秒）", "minmatch",
                    self.cfg.min_match_seconds, 0, 1800, 10)
        self._field(g4, 1, 1, "局末延迟再喊（秒）", "post",
                    self.cfg.post_game_delay, 0, 60, 1)
        self._field(g4, 2, 0, "切出对局多久后允许喊（分钟）", "bg",
                    self.cfg.bg_match_grace / 60, 0, 30, 1)
        self._field(g4, 2, 1, "单场最多延后（分钟，0=不限）", "maxdefer",
                    self.cfg.max_defer_min, 0, 600, 10)
        self._check(g4, 3, 0, "在大厅也先不喊", "lobby", self.cfg.defer_during_lobby)
        self._check(g4, 3, 1, "隐身模式（对局中少看桌面）", "stealth",
                    self.cfg.stealth_mode)

        # ---------------- 屏幕特征 ----------------
        g5 = self._group(wrap, "屏幕特征（无畏契约 / 三角洲这类分不清大厅和对局的游戏）")
        self.screen_info = tk.Label(g5, text="正在读取…", bg=theme.CARD,
                                    fg=theme.MUTED, font=theme.font(8), anchor="w",
                                    justify="left")
        self.screen_info.grid(row=1, column=0, columnspan=4, sticky="w",
                              padx=int(14 * s), pady=(0, int(4 * s)))
        row = tk.Frame(g5, bg=theme.CARD)
        row.grid(row=2, column=0, columnspan=4, sticky="w", padx=int(14 * s),
                 pady=(0, int(8 * s)))
        self._mini(row, "记为「对局中」", lambda: self._record("match"),
                   theme.ACCENT, "#FFFFFF")
        self._mini(row, "记为「大厅」", lambda: self._record("lobby"),
                   theme.MINT_SOFT, theme.MINT)
        self._mini(row, "测一下距离", self._test, theme.CARD_SOFT, theme.INK)
        self._mini(row, "清除", self._clear, theme.CARD_SOFT, theme.DIM)
        self._check(g5, 3, 0, "启用屏幕特征比对", "screen", self.cfg.screen_check)

        # ---------------- 隐私与启动 ----------------
        g6 = self._group(wrap, "隐私与启动")
        self._check(g6, 0, 0, "记录窗口标题（默认只记录程序名）", "titles",
                    self.cfg.store_titles)
        self._check(g6, 0, 1, "采样游戏 CPU（关掉更隐蔽）", "cpu", self.cfg.cpu_sampling)
        self._check(g6, 1, 0, "开机自动启动", "autostart", autostart_enabled())
        self._check(g6, 1, 1, "启动时只留托盘图标", "minimized", self.cfg.start_minimized)
        self._check(g6, 2, 0, "启用英雄联盟官方本地数据", "lol", self.cfg.lol_api)

        # ---------------- 自定义游戏 ----------------
        g7 = self._group(wrap, "自定义游戏（识别不到的游戏加在这里）")
        row = tk.Frame(g7, bg=theme.CARD)
        row.grid(row=1, column=0, columnspan=4, sticky="w", pady=(int(2 * s), 0),
                 padx=int(14 * s))
        self.exe_var = tk.StringVar()
        self.name_var = tk.StringVar()
        for text, var, w in (("进程名", self.exe_var, 15), ("名称", self.name_var, 11)):
            tk.Label(row, text=text, bg=theme.CARD, fg=theme.MUTED,
                     font=theme.font(8)).pack(side="left", padx=(0, int(4 * s)))
            tk.Entry(row, textvariable=var, width=w, bg=theme.CARD_SOFT, fg=theme.INK,
                     insertbackground=theme.INK, relief="flat", bd=5,
                     highlightthickness=1, highlightbackground=theme.LINE,
                     font=theme.font(9)).pack(side="left", padx=(0, int(8 * s)))
        add = tk.Label(row, text="添加", bg=theme.CARD_SOFT, fg=theme.INK,
                       font=theme.font(9, True), padx=int(10 * s), pady=int(4 * s),
                       cursor="hand2")
        add.pack(side="left")
        add.bind("<Button-1>", lambda e: self._add_game())
        self.game_list = tk.Frame(g7, bg=theme.CARD)
        self.game_list.grid(row=2, column=0, columnspan=4, sticky="w",
                            padx=int(14 * s), pady=(int(4 * s), 0))
        self._render_games()

        # ---------------- 底部按钮 ----------------
        self._action(bar, "保存", self._save, theme.ACCENT, "#FFFFFF")
        self._action(bar, "取消", top.destroy, theme.CARD_SOFT, theme.INK)
        self._action(bar, "恢复默认", self._defaults, theme.CARD_SOFT, theme.MUTED)
        self._action(bar, "打开数据目录", self._open_dir, theme.CARD_SOFT, theme.MUTED)

        top.update_idletasks()
        sw, sh = top.winfo_screenwidth(), top.winfo_screenheight()
        height = int(min(640 * s, sh * 0.82))
        x = min(app.root.winfo_rootx() + int(36 * s),
                max(0, sw - self.width - int(20 * s)))
        y = min(app.root.winfo_rooty() + int(16 * s),
                max(0, sh - height - int(50 * s)))
        top.geometry(f"{self.width}x{height}+{max(0, x)}+{max(0, y)}")
        self._sync_scroll()

        self._poll_screen()

    def _on_wheel(self, event) -> None:
        try:
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        except Exception:
            pass

    def _unbind_wheel(self) -> None:
        try:
            self.top.unbind_all("<MouseWheel>")
        except Exception:
            pass

    def _sync_scroll(self) -> None:
        try:
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))
            self.canvas.itemconfigure(self._scroll_win, width=self.canvas.winfo_width())
        except Exception:
            pass

    # ------------------------------------------------------------ 小部件
    def _group(self, parent, title):
        s = self.s
        box = tk.Frame(parent, bg=theme.CARD, highlightthickness=1,
                       highlightbackground=theme.LINE)
        box.pack(fill="x", pady=(0, int(9 * s)))
        tk.Label(box, text=title, bg=theme.CARD, fg=theme.DIM, font=theme.font(8),
                 anchor="w").grid(row=0, column=0, columnspan=4, sticky="w",
                                  padx=int(14 * s), pady=(int(8 * s), int(2 * s)))
        box.columnconfigure(1, weight=1)
        box.columnconfigure(3, weight=1)
        return box

    def _field(self, parent, r, c, text, key, value, lo, hi, inc):
        s = self.s
        base = r + 1
        tk.Label(parent, text=text, bg=theme.CARD, fg=theme.MUTED,
                 font=theme.font(9), anchor="w").grid(
            row=base, column=c * 2, sticky="w",
            padx=(int(14 * s), int(6 * s)), pady=int(4 * s))
        box, var = _spin(parent, s, lo, hi, value, inc)
        box.grid(row=base, column=c * 2 + 1, sticky="w", padx=(0, int(16 * s)),
                 pady=int(4 * s))
        self.vars[key] = var

    def _check(self, parent, r, c, text, key, value):
        s = self.s
        var = tk.BooleanVar(value=bool(value))
        cb = tk.Checkbutton(
            parent, text=text, variable=var, bg=theme.CARD, fg=theme.INK,
            activebackground=theme.CARD, activeforeground=theme.INK,
            selectcolor=theme.PAGE, font=theme.font(9), anchor="w",
            highlightthickness=0, bd=0,
        )
        cb.grid(row=r + 1, column=c * 2, columnspan=2, sticky="w",
                padx=(int(12 * s), 0), pady=int(3 * s))
        self.vars[key] = var
        return cb

    def _mini(self, parent, text, cmd, bg, fg):
        s = self.s
        lbl = tk.Label(parent, text=text, bg=bg, fg=fg, font=theme.font(9, True),
                       padx=int(10 * s), pady=int(5 * s), cursor="hand2")
        lbl.pack(side="left", padx=(0, int(6 * s)))
        lbl.bind("<Button-1>", lambda e: cmd())
        return lbl

    def _action(self, parent, text, cmd, bg, fg):
        s = self.s
        lbl = tk.Label(parent, text=text, bg=bg, fg=fg, font=theme.font(9, True),
                       padx=int(14 * s), pady=int(6 * s), cursor="hand2")
        lbl.pack(side="left", padx=(0, int(8 * s)))
        lbl.bind("<Button-1>", lambda e: cmd())
        return lbl

    # ------------------------------------------------------------ 游戏列表
    def _render_games(self) -> None:
        s = self.s
        for child in self.game_list.winfo_children():
            child.destroy()
        rules = self.cfg.custom_games
        if not rules:
            tk.Label(self.game_list, text="还没有自定义游戏", bg=theme.CARD,
                     fg=theme.DIM, font=theme.font(8)).pack(anchor="w")
            return
        for i, rule in enumerate(rules):
            row = tk.Frame(self.game_list, bg=theme.CARD)
            row.pack(fill="x", pady=int(1 * s))
            tk.Label(row, text=f"{rule.name or rule.exe}  ·  {rule.exe}", bg=theme.CARD,
                     fg=theme.MUTED, font=theme.font(8)).pack(side="left")
            rm = tk.Label(row, text="✕", bg=theme.CARD, fg=theme.DIM,
                          font=theme.font(8), cursor="hand2")
            rm.pack(side="left", padx=(int(8 * s), 0))
            rm.bind("<Button-1>", lambda e, idx=i: self._remove_game(idx))

    def _add_game(self) -> None:
        exe = self.exe_var.get().strip().lower()
        if not exe:
            return
        if not exe.endswith(".exe"):
            exe += ".exe"
        name = self.name_var.get().strip() or exe[:-4]
        self.cfg.custom_games.append(GameRuleCfg(exe=exe, name=name, mode="auto"))
        self.exe_var.set("")
        self.name_var.set("")
        self._render_games()

    def _remove_game(self, idx: int) -> None:
        if 0 <= idx < len(self.cfg.custom_games):
            del self.cfg.custom_games[idx]
            self._render_games()

    # ------------------------------------------------------------ 屏幕特征
    def _poll_screen(self) -> None:
        try:
            st = self.app.screen_status()
        except Exception:
            st = {"ok": False, "reason": "读取失败"}
        try:
            if st.get("ok"):
                has = []
                if st["has_match"]:
                    has.append("对局")
                if st["has_lobby"]:
                    has.append("大厅")
                d = st.get("distance") or {}
                dist = "、".join(f"{k} {v}" for k, v in d.items()) or "—"
                text = (f"当前前台：{st['game']}（{st['exe']}）  已记录："
                        f"{'、'.join(has) or '无'}\n距参考：{dist}")
            else:
                text = st.get("reason", "前台不是游戏")
            self.screen_info.configure(text=text)
            self.top.after(1500, self._poll_screen)
        except Exception:
            pass

    def _record(self, label: str) -> None:
        res = self.app.record_screen(label)
        try:
            self.screen_info.configure(
                text=("记好了 ✓  " if res.get("ok") else "没能记录：") +
                     (res.get("reason") or f"《{res.get('game', '')}》"))
        except Exception:
            pass
        self._poll_screen()

    def _test(self) -> None:
        st = self.app.screen_status()
        try:
            if st.get("ok"):
                d = st.get("distance") or {}
                self.screen_info.configure(
                    text=f"{st['game']} 当前距离：对局 {d.get('match', '—')} / "
                         f"大厅 {d.get('lobby', '—')}（越小越像）")
            else:
                self.screen_info.configure(text=st.get("reason", "前台不是游戏"))
        except Exception:
            pass

    def _clear(self) -> None:
        self.app.clear_screen()
        try:
            self.screen_info.configure(text="已清除这个游戏的屏幕特征")
        except Exception:
            pass
        self._poll_screen()

    # ------------------------------------------------------------ 动作
    def _apply(self) -> None:
        cfg = self.cfg
        v = self.vars

        def num(key, default):
            try:
                return float(v[key].get())
            except (KeyError, ValueError, tk.TclError):
                return default

        cfg.reminder_interval_min = num("interval", 45)
        cfg.snooze_min = num("snooze", 10)
        cfg.renag_min = num("renag", 5)
        cfg.popup_seconds = num("popup", 25)
        cfg.sound = bool(v["sound"].get())
        cfg.stand_up_idle = num("stand_idle", 15)
        cfg.stand_up_window = num("stand_window", 75)
        cfg.fish_anim = bool(v["fish"].get())
        cfg.force_front = bool(v["force_front"].get())
        cfg.idle_away_seconds = num("idle", 3) * 60
        cfg.break_reset_seconds = num("break", 4) * 60
        cfg.match_enter_confirm = num("enter", 5)
        cfg.match_exit_confirm = num("exit", 8)
        cfg.min_match_seconds = num("minmatch", 60)
        cfg.post_game_delay = num("post", 4)
        cfg.bg_match_grace = num("bg", 3) * 60
        cfg.max_defer_min = num("maxdefer", 180)
        cfg.defer_during_lobby = bool(v["lobby"].get())
        cfg.stealth_mode = bool(v["stealth"].get())
        cfg.screen_check = bool(v["screen"].get())
        cfg.store_titles = bool(v["titles"].get())
        cfg.cpu_sampling = bool(v["cpu"].get())
        cfg.lol_api = bool(v["lol"].get())
        cfg.auto_start = bool(v["autostart"].get())
        cfg.start_minimized = bool(v["minimized"].get())
        cfg.normalized()

    def _save(self) -> None:
        self._apply()
        self.app.apply_config(self.cfg)
        self.top.destroy()

    def _defaults(self) -> None:
        from ..config import Config

        base = Config()
        self.vars["interval"].set(str(int(base.reminder_interval_min)))
        self.vars["snooze"].set(str(int(base.snooze_min)))
        self.vars["renag"].set(str(int(base.renag_min)))
        self.vars["popup"].set(str(int(base.popup_seconds)))
        self.vars["sound"].set(base.sound)
        self.vars["stand_idle"].set(str(int(base.stand_up_idle)))
        self.vars["stand_window"].set(str(int(base.stand_up_window)))
        self.vars["fish"].set(base.fish_anim)
        self.vars["force_front"].set(base.force_front)
        self.vars["idle"].set(str(base.idle_away_seconds / 60))
        self.vars["break"].set(str(base.break_reset_seconds / 60))
        self.vars["enter"].set(str(int(base.match_enter_confirm)))
        self.vars["exit"].set(str(int(base.match_exit_confirm)))
        self.vars["minmatch"].set(str(int(base.min_match_seconds)))
        self.vars["post"].set(str(int(base.post_game_delay)))
        self.vars["bg"].set(str(base.bg_match_grace / 60))
        self.vars["maxdefer"].set(str(int(base.max_defer_min)))
        self.vars["lobby"].set(base.defer_during_lobby)
        self.vars["stealth"].set(base.stealth_mode)
        self.vars["screen"].set(base.screen_check)
        self.vars["titles"].set(base.store_titles)
        self.vars["cpu"].set(base.cpu_sampling)
        self.vars["lol"].set(base.lol_api)
        self.vars["minimized"].set(base.start_minimized)

    def _open_dir(self) -> None:
        try:
            os.startfile(str(self.app.data_dir))  # noqa: S606
        except Exception:
            pass
"""主面板：白色、圆角、有点欠揍的久坐通缉令。"""

from __future__ import annotations

import math
from pathlib import Path
import tkinter as tk

from ..classify import color as cat_color
from ..classify import friendly_exe, label as cat_label
from ..util import clip, fmt_countdown, fmt_hm, fmt_hms
from . import theme
from .widgets import PillButton, RoundCard

ASSETS = Path(__file__).resolve().parent.parent.parent / "assets"

W, H = 760, 500
PAD = 16
LEFT_W = 268
BODY_H = 372
ACT_H = 108
GAME_H = 92

MEMES = [
    "腰：我先谢为敬",
    "椅子：你压到我了",
    "再坐下去要长出根了",
    "站起来，你可是要当海贼王的人",
    "血液循环：求你动一动",
    "别让椅子替你养老",
    "筋膜：再不动我要打结了",
]


class Panel:
    def __init__(self, root: tk.Tk, app):
        self.root = root
        self.app = app
        self.s = app.scale
        self._fish_img = None
        self._build()
        self.mini = MiniWindow(self, self.app)

    # ------------------------------------------------------------ 布局
    def _build(self) -> None:
        s = self.s
        root = self.root
        root.configure(bg=theme.PAGE)
        root.title("摸鱼警长")
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", self.app.on_close)

        outer = tk.Frame(root, bg=theme.PAGE, padx=int(PAD * s), pady=int(14 * s))
        outer.pack(fill="both", expand=True)

        # ---------- 头部 ----------
        head = tk.Frame(outer, bg=theme.PAGE)
        head.pack(fill="x")
        self.avatar = self._fish_photo(30)
        tk.Label(head, image=self.avatar, bg=theme.PAGE).pack(side="left")
        tk.Label(head, text="摸鱼警长", bg=theme.PAGE, fg=theme.INK,
                 font=theme.font(13, True)).pack(side="left", padx=(int(7 * s), 0))
        self.badge = tk.Label(head, text=" 盯—— ", bg=theme.ACCENT_SOFT,
                              fg=theme.ACCENT, font=theme.font(8, True),
                              padx=int(6 * s), pady=int(2 * s))
        self.badge.pack(side="left", padx=(int(9 * s), 0))

        right = tk.Frame(head, bg=theme.PAGE)
        right.pack(side="right")
        for text, cmd in (("✕", self.app.on_close),
                          ("设置", self.app.open_settings),
                          ("小窗", self.app.show_mini)):
            lbl = tk.Label(right, text=text, bg=theme.PAGE, fg=theme.MUTED,
                           font=theme.font(9), padx=int(7 * s), pady=int(2 * s),
                           cursor="hand2")
            lbl.pack(side="right")
            lbl.bind("<Button-1>", lambda e, c=cmd: c())
            lbl.bind("<Enter>", lambda e, w=lbl: w.configure(fg=theme.INK))
            lbl.bind("<Leave>", lambda e, w=lbl: w.configure(fg=theme.MUTED))

        tk.Frame(outer, bg=theme.PAGE, height=int(10 * s)).pack(fill="x")

        # ---------- 主体 ----------
        body = tk.Frame(outer, bg=theme.PAGE, height=int(BODY_H * s))
        body.pack(fill="x")
        body.pack_propagate(False)

        left = RoundCard(body, int(LEFT_W * s), int(BODY_H * s), int(20 * s),
                         page=theme.PAGE, pad=int(14 * s))
        left.pack(side="left")
        lb = left.body

        self.gauge = tk.Canvas(lb, width=int((LEFT_W - 28) * s),
                               height=int(238 * s), bg=theme.CARD,
                               highlightthickness=0, bd=0)
        self.gauge.pack()
        self.gauge_tag = tk.Label(lb, text="椅子封印", bg=theme.CARD,
                                  fg=theme.DIM, font=theme.font(8))
        self.gauge_tag.place(relx=0.5, y=int(58 * s), anchor="n")

        tk.Frame(lb, bg=theme.LINE, height=1).pack(fill="x", pady=(int(6 * s), int(8 * s)))
        stats = tk.Frame(lb, bg=theme.CARD)
        stats.pack(fill="x")
        self.quote = tk.Label(lb, text="", bg=theme.CARD, fg=theme.DIM,
                              font=theme.font(8), justify="center", anchor="center")
        self.quote.pack(side="bottom", pady=(0, int(2 * s)))
        self._stat = {}
        for key, title in (("today", "今天坐了"), ("matches", "今天开黑")):
            cell = tk.Frame(stats, bg=theme.CARD)
            cell.pack(side="left", expand=True, fill="x", padx=(int(4 * s), 0))
            tk.Label(cell, text=title, bg=theme.CARD, fg=theme.DIM,
                     font=theme.font(8)).pack(anchor="w")
            v = tk.Label(cell, text="—", bg=theme.CARD, fg=theme.INK,
                         font=theme.font(12, True))
            v.pack(anchor="w")
            self._stat[key] = v

        # ---------- 右列 ----------
        rightcol = tk.Frame(body, bg=theme.PAGE)
        rightcol.pack(side="left", padx=(int(12 * s), 0))

        act = RoundCard(rightcol, int(448 * s), int(ACT_H * s), int(18 * s),
                        page=theme.PAGE, pad=int(15 * s))
        act.pack(fill="x")
        ab = act.body
        head2 = tk.Frame(ab, bg=theme.CARD)
        head2.pack(fill="x")
        tk.Label(head2, text="现在在干嘛", bg=theme.CARD, fg=theme.DIM,
                 font=theme.font(8)).pack(side="left")
        self.act_since = tk.Label(head2, text="", bg=theme.CARD, fg=theme.DIM,
                                  font=theme.font(8))
        self.act_since.pack(side="right")
        row = tk.Frame(ab, bg=theme.CARD)
        row.pack(fill="x", pady=(int(6 * s), 0))
        self.act_dot = tk.Canvas(row, width=int(9 * s), height=int(9 * s),
                                 bg=theme.CARD, highlightthickness=0, bd=0)
        self.act_dot.pack(side="left", pady=(int(6 * s), 0))
        self.act_dot.item = self.act_dot.create_oval(
            0, 0, int(8 * s), int(8 * s), fill=theme.ACCENT, outline="")
        self.act_cat = tk.Label(row, text="—", bg=theme.CARD, fg=theme.INK,
                                font=theme.font(12, True))
        self.act_cat.pack(side="left", padx=(int(7 * s), 0))
        self.act_app = tk.Label(row, text="", bg=theme.CARD, fg=theme.MUTED,
                                font=theme.font(9))
        self.act_app.pack(side="left", padx=(int(7 * s), 0), pady=(int(4 * s), 0))
        self.act_title = tk.Label(ab, text="", bg=theme.CARD, fg=theme.MUTED,
                                  font=theme.font(9), anchor="w")
        self.act_title.pack(fill="x", pady=(int(3 * s), 0))

        tk.Frame(rightcol, bg=theme.PAGE, height=int(10 * s)).pack(fill="x")

        game = RoundCard(rightcol, int(448 * s), int(GAME_H * s), int(18 * s),
                         page=theme.PAGE, pad=int(15 * s))
        game.pack(fill="x")
        gb = game.body
        gh = tk.Frame(gb, bg=theme.CARD)
        gh.pack(fill="x")
        tk.Label(gh, text="游戏", bg=theme.CARD, fg=theme.DIM,
                 font=theme.font(8)).pack(side="left")
        self.game_stat = tk.Label(gh, text="", bg=theme.CARD, fg=theme.MUTED,
                                  font=theme.font(8, True))
        self.game_stat.pack(side="right")
        self.game_line = tk.Label(gb, text="没在打游戏", bg=theme.CARD, fg=theme.INK,
                                  font=theme.font(10, True), anchor="w")
        self.game_line.pack(fill="x", pady=(int(3 * s), 0))
        self.game_sub = tk.Label(gb, text="", bg=theme.CARD, fg=theme.MUTED,
                                 font=theme.font(8), anchor="w")
        self.game_sub.pack(fill="x")

        tk.Frame(rightcol, bg=theme.PAGE, height=int(10 * s)).pack(fill="x")

        # ---------- 今日 ----------
        today = RoundCard(rightcol, int(448 * s), int(152 * s), int(18 * s),
                          page=theme.PAGE, pad=int(15 * s))
        today.pack(fill="x")
        tb = today.body
        th = tk.Frame(tb, bg=theme.CARD)
        th.pack(fill="x")
        tk.Label(th, text="今日摸鱼报告", bg=theme.CARD, fg=theme.DIM,
                 font=theme.font(8)).pack(side="left")
        self.today_total = tk.Label(th, text="", bg=theme.CARD, fg=theme.MUTED,
                                    font=theme.font(8))
        self.today_total.pack(side="right")
        self.bars = tk.Canvas(tb, bg=theme.CARD, highlightthickness=0, bd=0,
                              height=int(84 * s))
        self.bars.pack(fill="x", pady=(int(4 * s), 0))
        self.today_foot = tk.Label(tb, text="", bg=theme.CARD, fg=theme.DIM,
                                   font=theme.font(8), anchor="w")
        self.today_foot.pack(fill="x")

        # ---------- 底部 ----------
        footer = tk.Frame(outer, bg=theme.PAGE)
        footer.pack(fill="x", pady=(int(12 * s), 0))
        self.btn_ack = PillButton(footer, "我起来了", self.app.ack, "primary",
                                  height=int(36 * s), page=theme.PAGE,
                                  font=theme.font(10, True))
        self.btn_ack.pack(side="left", padx=(0, int(8 * s)))
        self.btn_snooze = PillButton(footer, "再等 10 分钟", self.app.snooze, "ghost",
                                     height=int(36 * s), page=theme.PAGE,
                                     font=theme.font(9))
        self.btn_snooze.pack(side="left", padx=(0, int(8 * s)))
        self.btn_pause = PillButton(footer, "暂停 30 分钟", self.app.toggle_pause,
                                    "soft", height=int(36 * s), page=theme.PAGE,
                                    font=theme.font(9))
        self.btn_pause.pack(side="left")

        self.tip = tk.Label(footer, text="", bg=theme.PAGE, fg=theme.DIM,
                            font=theme.font(8))
        self.tip.pack(side="right", pady=(int(6 * s), 0))

        root.update_idletasks()
        w = max(int(W * s), root.winfo_reqwidth())
        h = max(int(H * s), root.winfo_reqheight())
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, int(sh * 0.26))}")

    def _fish_photo(self, size: int):
        """直接读现成的小 PNG，启动时不加载 PIL。"""
        from pathlib import Path

        s = self.s
        px = int(size * s)
        for name in ("fish_avatar", "fish_sticker"):
            path = Path(ASSETS).resolve() / f"{name}.png"
            if not path.exists():
                continue
            try:
                img = tk.PhotoImage(file=str(path))
                target = max(16, px)
                factor = max(1, int(round(img.width() / target)))
                if factor > 1:
                    img = img.subsample(factor, factor)
                self._fish_img = img
                return img
            except Exception:
                continue
        self._fish_img = None
        return None

    # ------------------------------------------------------------ 渲染
    def render(self, st: dict) -> None:
        self._render_badge(st)
        self._render_gauge(st)

        act = st["activity"]
        cat = act.category
        self.act_dot.itemconfigure(self.act_dot.item, fill=cat_color(cat))
        if st["paused"]:
            self.act_cat.configure(text="警长下班了", fg=theme.MUTED)
            self.act_app.configure(text="")
            self.act_title.configure(text="暂停期间不提醒，也不记录")
            self.act_since.configure(text="")
        elif st["away"]:
            self.act_cat.configure(text="人不在电脑前", fg=theme.MUTED)
            self.act_app.configure(text="")
            self.act_title.configure(
                text=f"已经离开 {fmt_hm(st['idle'])}，这波算休息过了")
            self.act_since.configure(text="")
        else:
            self.act_cat.configure(text=cat_label(cat), fg=theme.INK)
            if cat == "game" and st.get("match") is not None:
                name = st["match"].game
            else:
                name = friendly_exe(act.exe) if act.exe else ""
            self.act_app.configure(text=f"· {name}" if name else "")
            self.act_title.configure(text=clip(act.title, 52) or "—")
            since = st["now"] - act.since if act.since else 0
            self.act_since.configure(text=f"已经 {fmt_hm(since)}")

        m = st["match"]
        if m is None:
            self.game_line.configure(text="没在打游戏", fg=theme.INK)
            self.game_sub.configure(text="开了游戏会自动认出来，对局中一声不吭")
            self.game_stat.configure(text="")
        elif m.state == "match":
            self.game_line.configure(text=f"{m.game} · 对局中 {fmt_hms(m.seconds)}",
                                     fg=theme.PINK)
            self.game_sub.configure(text=(m.detail or "警长蹲在角落，一声不吭"))
            self.game_stat.configure(text="对局中不打扰")
        elif m.state == "bg":
            self.game_line.configure(
                text=f"{m.game} · 对局中（切到后台）{fmt_hms(m.seconds)}", fg=theme.PINK)
            self.game_sub.configure(text="切出去不算打完，回来继续不打扰")
            self.game_stat.configure(text="对局中不打扰")
        else:
            self.game_line.configure(text=f"{m.game} · 大厅", fg=theme.INK)
            self.game_sub.configure(
                text="在大厅，可以正常喊你" if not st["defer"] else "大厅也算，先记账")
            self.game_stat.configure(text="")

        today = st["today"]
        self._stat["today"].configure(text=fmt_hm(today["total_seconds"]))
        self._stat["matches"].configure(
            text=(f"{today['matches']} 局" if today["matches"] else "—"))
        self.today_total.configure(text=f"已记录 {fmt_hm(today['total_seconds'])}")
        self._render_bars(today["categories"])
        foot = f"提醒 {today['reminders']} 次 · 起身 {today['stood']} 次"
        rest_min = int(today.get("rest_seconds", 0.0) // 60)
        if rest_min:
            foot += f" · 休息 {rest_min} 分钟"
        if today["deferred"]:
            foot += f" · 局末补发 {today['deferred']} 次"
        self.today_foot.configure(text=foot)

        self.quote.configure(text=self._meme(st))
        self.btn_pause.set_text("恢复监测" if st["paused"] else "暂停 30 分钟")
        self.btn_snooze.set_text(f"再等 {int(self.app.cfg.snooze_min)} 分钟")

        if st.get("toast"):
            self.tip.configure(text=st["toast"], fg=theme.MINT)
        else:
            self.tip.configure(
                text=f"不用按键：起身 {int(self.app.cfg.stand_up_idle)} 秒没输入就算活动过了",
                fg=theme.DIM)

        if self.mini.win is not None:
            self.mini.render(st)

    def _meme(self, st: dict) -> str:
        if st["paused"]:
            return "警长下班了\n等你回来再上岗"
        if st["away"]:
            return "人不在\n椅子终于松了口气"
        if st["pending"]:
            return "这局打完再跟你算账\n（警长已就位）"
        if st.get("stand"):
            return "别碰键鼠\n让警长看看你起没起"
        if st["defer"]:
            return "对局中\n警长按兵不动"
        idx = int(st["sitting"] // 60) % len(MEMES)
        return MEMES[idx]

    def _render_badge(self, st: dict) -> None:
        if st["paused"]:
            text, bg, fg = " 下班了 ", theme.CARD_SOFT, theme.MUTED
        elif st["pending"]:
            text, bg, fg = " 记小本本 ", theme.YELLOW_SOFT, "#B8860B"
        elif st["match"] is not None and st["match"].state in ("match", "bg"):
            text, bg, fg = " 按兵不动 ", theme.PINK_SOFT, theme.PINK
        elif st.get("stand"):
            text, bg, fg = " 盯你起身 ", theme.MINT_SOFT, theme.MINT
        elif st["away"]:
            text, bg, fg = " 人不在 ", theme.CARD_SOFT, theme.MUTED
        else:
            text, bg, fg = " 盯—— ", theme.ACCENT_SOFT, theme.ACCENT
        self.badge.configure(text=text, bg=bg, fg=fg)

    def _render_gauge(self, st: dict) -> None:
        s = self.s
        c = self.gauge
        c.delete("all")
        size = int((LEFT_W - 28) * s)
        d = int(178 * s)
        x0 = (size - d) / 2
        y0 = int(26 * s)
        box = (x0, y0, x0 + d, y0 + d)
        width = max(4, int(13 * s))
        c.create_arc(*box, start=90, extent=-359.9, style="arc",
                     outline=theme.CARD_SOFT, width=width)
        resting = bool(st.get("resting"))
        interval = max(1.0, st["interval"])
        frac = min(1.0, st["sitting"] / interval)
        col = theme.MINT if resting else theme.ACCENT
        if st["paused"]:
            col = theme.LINE
        elif st["pending"] or st["defer"]:
            col = theme.YELLOW
        elif st.get("stand"):
            col = theme.MINT
        if resting:
            c.create_arc(*box, start=90, extent=-359.9, style="arc",
                         outline=theme.MINT, width=width)
        elif frac > 0.004:
            c.create_arc(*box, start=90, extent=-359.9 * frac, style="arc",
                         outline=col, width=width)
        cx, cy = size / 2, y0 + d / 2
        big = fmt_hms(st["rest_seconds"]) if resting else fmt_hms(st["sitting"])
        c.create_text(cx, cy - int(12 * s), text=big,
                      fill=theme.INK, font=theme.font(26, True))
        if resting:
            sub = "离开键盘 · 有输入就继续"
        elif st["paused"]:
            sub = f"{fmt_countdown(st['paused_left'])} 后回来"
        elif st["pending"]:
            sub = "局末再喊你"
        elif st.get("stand"):
            sub = "起身就自动算"
        elif st["next_due"] is None:
            sub = "等你回来"
        else:
            sub = f"下次喊你 {fmt_countdown(st['next_due'])}"
        c.create_text(cx, cy + int(22 * s), text=sub,
                      fill=theme.DIM if st["paused"] else col,
                      font=theme.font(9, True))

        try:
            self.gauge_tag.configure(
                text="休息中" if resting else "椅子封印",
                fg=theme.MINT if resting else theme.DIM)
        except Exception:
            pass

        # 鱼贴在进度末端
        if not resting and frac > 0.01 and self._fish_img is not None:
            ang = math.radians(90 - 359.9 * frac)
            r = d / 2
            c.create_image(cx + r * math.cos(ang), cy - r * math.sin(ang),
                           image=self._fish_img)

    def _render_bars(self, cats) -> None:
        s = self.s
        c = self.bars
        c.delete("all")
        w = max(c.winfo_width(), int(360 * s))
        if not cats:
            c.create_text(int(2 * s), int(22 * s), anchor="w",
                          text="还没有记录，蹬一会儿键盘就出来了",
                          fill=theme.DIM, font=theme.font(9))
            return
        total = sum(v for _, v in cats) or 1.0
        row_h = int(20 * s)
        bar_x = int(66 * s)
        bar_w = max(int(60 * s), w - bar_x - int(58 * s))
        for i, (cat, sec) in enumerate(cats[:4]):
            y = i * row_h + int(2 * s)
            c.create_text(0, y + int(6 * s), anchor="w", text=cat_label(cat),
                          fill=theme.MUTED, font=theme.font(9))
            theme.round_rect(c, bar_x, y + int(1 * s), bar_x + bar_w,
                             y + int(11 * s), int(5 * s), fill=theme.CARD_SOFT,
                             outline="")
            fw = max(int(6 * s), int(bar_w * sec / total))
            theme.round_rect(c, bar_x, y + int(1 * s), bar_x + fw,
                             y + int(11 * s), int(5 * s), fill=cat_color(cat),
                             outline="")
            c.create_text(w, y + int(6 * s), anchor="e", text=fmt_hm(sec),
                          fill=theme.INK, font=theme.font(9))


class MiniWindow:
    """桌面小窗：悬浮在最上层，只有倒计时和一个鱼头。"""

    def __init__(self, panel: Panel, app):
        self.panel = panel
        self.app = app
        self.win: tk.Toplevel | None = None
        self._drag = (0, 0)

    def show(self) -> None:
        if self.win is not None:
            return
        s = self.app.scale
        w, h = int(286 * s), int(84 * s)
        win = tk.Toplevel(self.app.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=theme.LINE)
        inner = tk.Frame(win, bg=theme.CARD)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        self.avatar = self.panel._fish_photo(44)
        av = tk.Label(inner, image=self.avatar, bg=theme.CARD) if self.avatar else tk.Label(
            inner, text="鱼", bg=theme.CARD, fg=theme.ACCENT, font=theme.font(14, True))
        av.pack(side="left", padx=(int(10 * s), 0), pady=int(10 * s))

        col = tk.Frame(inner, bg=theme.CARD)
        col.pack(side="left", padx=(int(6 * s), 0), pady=int(12 * s), fill="both",
                 expand=True)
        self.t1 = tk.Label(col, text="0:00", bg=theme.CARD, fg=theme.INK,
                           font=theme.font(16, True), anchor="w")
        self.t1.pack(anchor="w")
        self.t2 = tk.Label(col, text="", bg=theme.CARD, fg=theme.MUTED,
                           font=theme.font(8), anchor="w")
        self.t2.pack(anchor="w")

        close = tk.Label(inner, text="✕", bg=theme.CARD, fg=theme.DIM,
                         font=theme.font(9), cursor="hand2")
        close.pack(side="right", padx=(0, int(8 * s)), pady=(int(8 * s), 0), anchor="n")
        close.bind("<Button-1>", lambda e: self.hide())

        sw = win.winfo_screenwidth()
        win.geometry(f"{w}x{h}+{sw - w - int(20 * s)}+{int(20 * s)}")

        for widget in (win, inner, col, self.t1, self.t2, av):
            widget.bind("<Button-1>", self._start_drag)
            widget.bind("<B1-Motion>", self._on_drag)
        self.win = win

    def hide(self) -> None:
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
            self.win = None
        try:
            self.app.root.deiconify()
            self.app.root.lift()
        except Exception:
            pass

    def _start_drag(self, event) -> None:
        self._drag = (event.x_root, event.y_root)

    def _on_drag(self, event) -> None:
        if self.win is None:
            return
        dx = event.x_root - self._drag[0]
        dy = event.y_root - self._drag[1]
        self.win.geometry(f"+{self.win.winfo_x() + dx}+{self.win.winfo_y() + dy}")
        self._drag = (event.x_root, event.y_root)

    def render(self, st: dict) -> None:
        if self.win is None:
            return
        self.t1.configure(text=fmt_hms(st["sitting"]))
        if st["paused"]:
            text, col = f"警长下班了 · {fmt_countdown(st['paused_left'])}", theme.DIM
        elif st["pending"]:
            text, col = "局末再喊你", theme.YELLOW
        elif st["away"]:
            text, col = "人不在，计时停了", theme.MUTED
        elif st["match"] is not None and st["match"].state in ("match", "bg"):
            text, col = f"{st['match'].game} 对局中 · 不打扰", theme.PINK
        elif st.get("stand"):
            text, col = "等你起身…", theme.MINT
        else:
            text, col = f"下次喊你 {fmt_countdown(st['next_due'])}", theme.MUTED
        self.t2.configure(text=text, fg=col)

"""小部件：圆角卡片、胶囊按钮。全部用 Canvas 画，Tk 原生控件太方了。"""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont

from . import theme


class RoundCard(tk.Canvas):
    """圆角白卡片：Canvas 画底，内容塞进内嵌 Frame。"""

    def __init__(self, master, width: int, height: int, radius: int = 18,
                 bg: str = theme.CARD, outline: str = theme.LINE,
                 page: str = theme.PAGE, pad: int | None = None):
        super().__init__(master, width=width, height=height, bg=page,
                         highlightthickness=0, bd=0)
        self._cw, self._ch, self._cr = width, height, radius
        theme.round_rect(self, 1, 1, width - 1, height - 1, radius,
                         fill=bg, outline=outline, width=1)
        pad = radius if pad is None else pad
        self.body = tk.Frame(self, bg=bg)
        self.create_window(pad, pad, anchor="nw", window=self.body,
                           width=width - 2 * pad, height=height - 2 * pad)

    def recolor(self, bg: str, outline: str) -> None:
        self.delete("all")
        theme.round_rect(self, 1, 1, self._cw - 1, self._ch - 1, self._cr,
                         fill=bg, outline=outline, width=1)
        self.tag_lower("all")


class PillButton(tk.Canvas):
    """圆角胶囊按钮，带 hover。"""

    def __init__(self, master, text: str, command, kind: str = "primary",
                 width: int | None = None, height: int = 38, radius: int | None = None,
                 page: str = theme.PAGE, font=None):
        palette = {
            "primary": (theme.ACCENT, "#FFFFFF", theme.ACCENT_DARK),
            "ghost": (theme.CARD, theme.INK, theme.CARD_SOFT),
            "soft": (theme.CARD_SOFT, theme.MUTED, theme.LINE),
            "dark": (theme.INK, "#FFFFFF", "#33363D"),
            "mint": (theme.MINT_SOFT, theme.MINT, "#D4F7EC"),
        }
        bg, fg, hover = palette.get(kind, palette["primary"])
        f = font or theme.font(10, True)
        try:
            text_w = tkfont.Font(font=f).measure(text)
        except Exception:
            text_w = len(text) * 14
        w = width or (text_w + 34)
        super().__init__(master, width=w, height=height, bg=page,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._bg, self._hover, self._fg = bg, hover, fg
        self._cr = radius if radius is not None else height // 2
        self._text = text
        self._font = f
        self._cw, self._ch = w, height
        self._draw(bg)
        self.bind("<Button-1>", lambda e: command())
        self.bind("<Enter>", lambda e: self._draw(self._hover))
        self.bind("<Leave>", lambda e: self._draw(self._bg))

    def _draw(self, fill: str) -> None:
        self.delete("all")
        theme.round_rect(self, 1, 1, self._cw - 1, self._ch - 1, self._cr,
                         fill=fill, outline="", width=0)
        self.create_text(self._cw / 2, self._ch / 2 + 1, text=self._text,
                         fill=self._fg, font=self._font)

    def set_text(self, text: str) -> None:
        self._text = text
        self._draw(self._bg)


class Dot(tk.Canvas):
    def __init__(self, master, size: int = 8, color: str = theme.ACCENT,
                 bg: str = theme.CARD):
        super().__init__(master, width=size, height=size, bg=bg,
                         highlightthickness=0, bd=0)
        self._size, self._bg = size, bg
        self.item = self.create_oval(0, 0, size - 1, size - 1, fill=color, outline="")

    def set_color(self, color: str) -> None:
        self.itemconfigure(self.item, fill=color)
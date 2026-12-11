"""界面配色与字体（浅色、年轻、干净）。"""

from __future__ import annotations

PAGE = "#F6F7F9"        # 页面底色
CARD = "#FFFFFF"
CARD_SOFT = "#EEF1F6"
LINE = "#E8EAF0"
INK = "#1A1C21"
MUTED = "#7B8394"
DIM = "#AEB4C0"

ACCENT = "#FF6B4A"        # 主色：珊瑚橘
ACCENT_DARK = "#E4502F"
ACCENT_SOFT = "#FFF0EB"
MINT = "#12C79A"
MINT_SOFT = "#E4FBF4"
BLUE = "#3B7BF6"
BLUE_SOFT = "#EAF1FF"
YELLOW = "#FFC63D"
YELLOW_SOFT = "#FFF7DF"
PINK = "#FF6FAE"
PINK_SOFT = "#FFEDF5"
PURPLE = "#8B7CF6"

FONT_FAMILY = "Microsoft YaHei UI"


def font(size: int = 10, bold: bool = False, family: str | None = None):
    return (family or FONT_FAMILY, size, "bold" if bold else "normal")


def round_rect(canvas, x1, y1, x2, y2, r, **kw):
    """在 Canvas 上画圆角矩形（用多边形近似，兼容所有 Tk 版本）。"""
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    points = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    return canvas.create_polygon(points, smooth=True, splinesteps=24, **kw)
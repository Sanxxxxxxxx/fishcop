"""生成 README 用的干净预览图：不包含真实桌面/聊天内容。

做法：
  1. 先铺一层纯色渐变背景（Tk + PIL 画的），挡住真实桌面；
  2. 再把面板 / 弹窗放上去，用 ImageGrab 抓屏，按窗口矩形裁剪。
"""

from __future__ import annotations

import sys
import time
import tkinter as tk
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageGrab, ImageTk  # noqa: E402

from sitguard.app import App  # noqa: E402
from sitguard.ui import theme  # noqa: E402

OUT = ROOT / "assets"


def gradient(w: int, h: int) -> Image.Image:
    img = Image.new("RGB", (w, h))
    px = img.load()
    top = (246, 248, 252)
    bottom = (222, 228, 238)
    for y in range(h):
        f = y / max(1, h - 1)
        r = int(top[0] + (bottom[0] - top[0]) * f)
        g = int(top[1] + (bottom[1] - top[1]) * f)
        b = int(top[2] + (bottom[2] - top[2]) * f)
        for x in range(w):
            px[x, y] = (r, g, b)
    return img


def backdrop(root: tk.Tk) -> tk.Toplevel:
    w, h = root.winfo_screenwidth(), root.winfo_screenheight()
    top = tk.Toplevel(root)
    top.overrideredirect(True)
    top.geometry(f"{w}x{h}+0+0")
    img = gradient(w, h)
    photo = ImageTk.PhotoImage(img)
    lbl = tk.Label(top, image=photo, bd=0, highlightthickness=0)
    lbl.image = photo
    lbl.pack()
    top.attributes("-topmost", True)
    return top


def grab(box, path: Path) -> None:
    time.sleep(1.2)
    shot = ImageGrab.grab()
    shot.crop(box).save(path)
    print("saved", path.name, shot.crop(box).size)


def main() -> int:
    app = App(selftest=True)
    app.root.geometry("+40+40")
    root = app.root
    root.update()
    back = backdrop(root)

    from tools.preview import state as fake_state

    app.panel.render(fake_state(app, "game"))
    root.geometry("+120+90")
    root.update()
    root.lift()
    back.lower(root)
    root.attributes("-topmost", True)
    root.update()
    time.sleep(0.6)
    x, y = root.winfo_rootx(), root.winfo_rooty()
    w, h = root.winfo_width(), root.winfo_height()
    grab((x, y, x + w, y + h), OUT / "preview_panel.png")
    root.attributes("-topmost", False)

    # 弹窗预览：放在渐变背景上
    app.notifier.show_checkin(18 * 60)
    root.update()
    end = time.time() + 4
    while time.time() < end:
        root.update()
        time.sleep(0.05)
    if app.notifier.win is not None:
        win = app.notifier.win
        wx, wy = win.winfo_rootx(), win.winfo_rooty()
        ww, wh = win.winfo_width(), win.winfo_height()
        grab((wx - 20, wy - 20, wx + ww + 20, wy + wh + 20), OUT / "preview_popup.png")
    root.destroy()
    return 0


if __name__ == "__main__":
    sys.exit(main())
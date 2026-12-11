"""生成托盘/窗口图标：大肥鱼警长（运行一次即可，产物在 assets/）。"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sitguard.ui.fish import draw  # noqa: E402

OUT = ROOT / "assets"
S = 1024


def build(size: int) -> Image.Image:
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # 奶油底 + 珊瑚边
    d.rounded_rectangle((26, 26, S - 26, S - 26), radius=230,
                        fill=(255, 246, 240, 255), outline=(255, 107, 74, 255),
                        width=18)
    fish = draw(int(S * 0.86), squash=1.0, arm=0.25, tilt=-3)
    img.alpha_composite(fish, ((S - fish.width) // 2, int(S * 0.075)))
    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    sizes = [16, 24, 32, 48, 64, 128, 256]
    imgs = [build(s) for s in (256, 128, 64, 48, 32, 24, 16)]
    imgs[0].save(OUT / "icon.ico", format="ICO", sizes=[(s, s) for s in sizes],
                 append_images=imgs[1:])
    build(256).save(OUT / "icon.png")
    # 界面里用的小图：头像 + 进度环上的贴纸
    for name, px in (("fish_avatar", 192), ("fish_sticker", 192)):
        canvas = Image.new("RGBA", (px, px), (0, 0, 0, 0))
        fish = draw(px, squash=1.0, arm=0.2, tilt=-3)
        canvas.alpha_composite(fish)
        canvas.save(OUT / f"{name}.png")
    print("saved", OUT / "icon.ico", OUT / "icon.png")


if __name__ == "__main__":
    sys.exit(main())
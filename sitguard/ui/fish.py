"""大肥鱼警长：用 PIL 直接把角色画出来（不依赖任何美术素材）。

下次你可以把 `assets/fish/` 里的帧图换掉，程序会优先用你的素材：
  assets/fish/climb_1.png ... climb_3.png   往上爬
  assets/fish/tap.png                       敲屏幕
  assets/fish/idle.png                      待机
找不到素材就用手绘的这一套。

边缘特意不做抗锯齿（alpha 只有 0/255），因为弹窗用「透明色抠图」，
半透明像素会和透明色混出难看的彩边。
"""

from __future__ import annotations

import math
from pathlib import Path



# 配色
BODY = (72, 197, 240, 255)
BODY_DARK = (44, 160, 205, 255)
BELLY = (255, 250, 236, 255)
OUTLINE = (24, 27, 34, 255)
CAP = (43, 58, 85, 255)
GOLD = (255, 198, 61, 255)
BLUSH = (255, 150, 170, 255)
WHITE = (255, 255, 255, 255)
INKDOT = (24, 27, 34, 255)

ASSET_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "fish"


def star(d, cx: float, cy: float, r: float, fill, outline=None):
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.45
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    d.polygon(pts, fill=fill, outline=outline)


def draw(size: int = 200, squash: float = 1.0, arm: float = 0.0,
         tilt: float = 0.0, tap: bool = False):
    """画一只 Q 版大肥鱼（警长）。

    squash: 竖向压扁（敲击时用）
    arm:    0~1，鳍抬起的高度
    tilt:   整体倾斜角度
    """
    from PIL import Image, ImageDraw

    S = size
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    cx, cy = S * 0.52, S * 0.56
    bw, bh = S * 0.34, S * 0.30 * squash
    ow = max(3, int(S * 0.022))

    # 尾巴
    d.polygon([(cx - bw * 0.82, cy - bh * 0.28),
               (cx - bw * 1.45, cy - bh * 0.75),
               (cx - bw * 1.30, cy),
               (cx - bw * 1.45, cy + bh * 0.75),
               (cx - bw * 0.82, cy + bh * 0.28)],
              fill=BODY_DARK, outline=OUTLINE)
    # 背鳍
    d.polygon([(cx - bw * 0.15, cy - bh * 0.92),
               (cx + bw * 0.12, cy - bh * 1.42),
               (cx + bw * 0.42, cy - bh * 0.86)],
              fill=BODY_DARK, outline=OUTLINE)

    # 身体
    d.ellipse([cx - bw, cy - bh, cx + bw, cy + bh], fill=BODY,
              outline=OUTLINE, width=ow)
    # 肚皮
    d.ellipse([cx - bw * 0.58, cy - bh * 0.10, cx + bw * 0.72, cy + bh * 0.86],
              fill=BELLY, outline=None)

    # 侧鳍（敲屏幕的那只手）：抬起时向右上挥
    lift = arm * bh * 0.55
    d.polygon([(cx + bw * 0.78, cy + bh * 0.06),
               (cx + bw * 1.34, cy - bh * 0.06 - lift),
               (cx + bw * 1.24, cy + bh * 0.34 - lift * 0.8),
               (cx + bw * 0.86, cy + bh * 0.40)],
              fill=BODY, outline=OUTLINE, width=ow)
    # 另一侧小鳍
    d.ellipse([cx - bw * 0.72, cy + bh * 0.18, cx - bw * 0.34, cy + bh * 0.52],
              fill=BODY_DARK, outline=OUTLINE, width=ow)

    # 眼睛
    eye_r = bw * 0.30
    for sx in (-0.42, 0.18):
        ex = cx + bw * sx
        ey = cy - bh * 0.34
        d.ellipse([ex - eye_r, ey - eye_r, ex + eye_r, ey + eye_r],
                  fill=WHITE, outline=OUTLINE, width=ow)
        pr = eye_r * 0.52
        px = ex + (eye_r * 0.16 if sx > 0 else -eye_r * 0.1)
        d.ellipse([px - pr, ey - pr * 0.9, px + pr, ey + pr * 1.1], fill=INKDOT)
        d.ellipse([px - pr * 0.35, ey - pr * 0.55, px + pr * 0.05, ey - pr * 0.1],
                  fill=WHITE)

    # 腮红
    d.ellipse([cx + bw * 0.34, cy + bh * 0.02, cx + bw * 0.56, cy + bh * 0.18],
              fill=BLUSH)
    d.ellipse([cx - bw * 0.62, cy + bh * 0.02, cx - bw * 0.40, cy + bh * 0.18],
              fill=BLUSH)

    # 嘴：敲击时张大
    my = cy + bh * 0.30
    if tap:
        d.ellipse([cx - bw * 0.12, my - bh * 0.10, cx + bw * 0.16, my + bh * 0.20],
                  fill=(120, 60, 70, 255), outline=OUTLINE, width=ow)
    else:
        d.arc([cx - bw * 0.14, my - bh * 0.12, cx + bw * 0.14, my + bh * 0.12],
              start=20, end=160, fill=OUTLINE, width=max(2, ow - 1))

    # 警帽
    cap_y = cy - bh * 0.98
    d.ellipse([cx - bw * 0.52, cap_y - bh * 0.34, cx + bw * 0.40, cap_y + bh * 0.10],
              fill=CAP, outline=OUTLINE, width=ow)
    d.rectangle([cx - bw * 0.60, cap_y + bh * 0.02, cx + bw * 0.50, cap_y + bh * 0.14],
                fill=CAP, outline=OUTLINE, width=ow)
    star(d, cx - bw * 0.06, cap_y - bh * 0.10, bw * 0.13, GOLD, OUTLINE)

    # 胸前小警徽
    star(d, cx - bw * 0.30, cy + bh * 0.62, bw * 0.10, GOLD, OUTLINE)

    if tap:
        # 敲击的冲击线
        for i, (dx, dy) in enumerate([(-0.15, -0.55), (0.12, -0.62), (0.02, -0.45)]):
            x1 = cx + bw * (1.15 + dx)
            y1 = cy + bh * (0.05 + dy)
            d.line([x1, y1, x1 + bw * 0.14, y1 - bh * 0.10],
                   fill=OUTLINE, width=max(3, ow))

    if tilt:
        img = img.rotate(tilt, resample=Image.NEAREST, center=(cx, cy))

    return img


def frame_image(kind: str, size: int = 200):
    """优先读 assets/fish 里用户自己的素材。"""
    name = {"climb1": "climb_1", "climb2": "climb_2", "climb3": "climb_3",
            "tap": "tap", "idle": "idle", "wave": "wave"}.get(kind, kind)
    for ext in (".png", ".webp"):
        p = ASSET_DIR / f"{name}{ext}"
        if p.exists():
            try:
                from PIL import Image

                im = Image.open(p).convert("RGBA")
                return im.resize((size, size), Image.NEAREST)
            except Exception:
                pass
    return {
        "climb1": lambda: draw(size, squash=1.04, arm=0.35, tilt=-6),
        "climb2": lambda: draw(size, squash=0.98, arm=0.7, tilt=4),
        "climb3": lambda: draw(size, squash=1.0, arm=1.0, tilt=-2),
        "tap": lambda: draw(size, squash=0.86, arm=1.0, tap=True),
        "wave": lambda: draw(size, squash=1.0, arm=0.55, tilt=6),
        "idle": lambda: draw(size),
    }.get(kind, lambda: draw(size))()


def flatten_on(img, magic: tuple[int, int, int]):
    """把半透明像素压成硬边（alpha<128 → 透明色，>=128 → 原色）。

    弹窗用「透明色抠图」，半透明像素会和透明色混出彩边，所以先硬边化。
    用户提供的素材也走这一步，保证不会出现一圈粉色描边。
    """
    from PIL import Image

    out = Image.new("RGB", img.size, magic)
    px = img.load()
    op = out.load()
    w, h = img.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a >= 128:
                op[x, y] = (r, g, b)
    return out


def sprite_sheet(path: str) -> None:
    """开发用：把几张帧拼成一张图看效果。"""
    from PIL import Image

    kinds = ["climb1", "climb2", "climb3", "tap", "idle"]
    imgs = [frame_image(k, 220) for k in kinds]
    sheet = Image.new("RGBA", (220 * len(imgs), 220), (246, 247, 249, 255))
    for i, im in enumerate(imgs):
        sheet.alpha_composite(im, (i * 220, 0))
    sheet.save(path)


if __name__ == "__main__":
    import sys

    out = sys.argv[1] if len(sys.argv) > 1 else "fish_sheet.png"
    sprite_sheet(out)
    print("saved", out)
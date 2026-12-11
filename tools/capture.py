"""开发用：启动预览窗口 → 截图 → 按窗口位置裁剪。"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    state = sys.argv[1] if len(sys.argv) > 1 else "game"
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "assets" / f"preview_{state}.png"
    rect_file = Path(tempfile.gettempdir()) / "sitguard_rect.json"
    if rect_file.exists():
        rect_file.unlink()
    proc = subprocess.Popen([sys.executable, str(ROOT / "tools" / "preview.py"),
                             "--state", state, "--seconds", "25"], cwd=str(ROOT))
    try:
        for _ in range(40):
            time.sleep(0.25)
            if rect_file.exists():
                break
        time.sleep(1.2)
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                        "-File", str(ROOT / "tools" / "shot.ps1")],
                       capture_output=True, check=False)
        info = json.loads(rect_file.read_text(encoding="utf-8"))
        m = re.match(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", info["geometry"])
        w, h, x, y = (int(v) for v in m.groups())
        shot = Image.open(Path(os.environ["TEMP"]) / "sitguard_shot.png")
        # 标题栏在客户区上方，多留一点
        top = max(0, y - int(38 * info["scale"]))
        box = (max(0, x - 8), top - 8, min(shot.width, x + w + 8), min(shot.height, y + h + 10))
        shot.crop(box).save(out)
        print(out, box)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except Exception:
            proc.kill()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

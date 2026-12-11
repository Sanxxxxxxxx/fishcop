"""一键打包：绿色版 zip + 单文件安装包 exe。

前置：先跑 PyInstaller 生成 dist/FishCop（build_exe.bat 或命令见 README）。
用法：python tools/package.py
产物：
  dist/FishCop-2.0.0-portable.zip   解压后双击 install.bat
  dist/FishCop-Setup.exe            单文件安装包
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
PACK = ROOT / "pack"
FOLDER = "FishCop-2.0.0"
SEVENZ = Path(r"C:\Program Files\7-Zip\7z.exe")


def copy_app() -> Path:
    src = DIST / "FishCop"
    if not (src / "FishCop.exe").exists():
        sys.exit("先构建 dist/FishCop（见 README 的打包命令）")
    dest = PACK / FOLDER
    scripts = {}
    if dest.exists():
        for name in ("install.bat", "uninstall.bat", "make_shortcut.ps1",
                     "remove_shortcut.ps1", "使用说明.txt"):
            if (dest / name).exists():
                scripts[name] = (dest / name).read_bytes()
        shutil.rmtree(dest)
    shutil.copytree(src, dest)
    for name, data in scripts.items():
        (dest / name).write_bytes(data)
    for junk in ("data", "fishcop-boot.log", "startup-error.log"):
        p = dest / junk
        if p.is_dir():
            shutil.rmtree(p)
        elif p.exists():
            p.unlink()
    return dest


def make_zip(folder: Path) -> Path:
    out = DIST / f"{FOLDER}-portable.zip"
    if out.exists():
        out.unlink()
    if SEVENZ.exists():
        subprocess.run([str(SEVENZ), "a", "-tzip", "-mx=9", str(out), FOLDER],
                       cwd=str(PACK), check=True, capture_output=True)
    else:
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for p in sorted(folder.rglob("*")):
                if p.is_file():
                    z.write(p, (Path(FOLDER) / p.relative_to(folder)).as_posix())
    return out


def make_installer(folder: Path) -> Path:
    payload = PACK / "payload.zip"
    if payload.exists():
        payload.unlink()
    with zipfile.ZipFile(payload, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(folder.rglob("*")):
            if p.is_file() and p.name != "install.bat":     # 安装包用自己的入口
                z.write(p, p.relative_to(folder).as_posix())
    subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile",
         "--windowed", "--name", "FishCop-Setup", "--icon", "assets/icon.ico",
         "--add-data", "pack/payload.zip;.", "--exclude-module", "numpy",
         "--exclude-module", "pandas", "tools/installer.py"],
        cwd=str(ROOT), check=True,
    )
    return DIST / "FishCop-Setup.exe"


def main() -> int:
    folder = copy_app()
    z = make_zip(folder)
    exe = make_installer(folder)
    for p in (z, exe):
        print(f"{p.name}  {p.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
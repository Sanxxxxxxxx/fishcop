"""屏幕特征：给「无畏契约 / 三角洲」这类分不清大厅与对局的游戏用。

做法：把显示器缩成 10×10 的缩略图当作指纹，用户在游戏里点一次「记录对局画面」，
之后每隔几秒抓一次缩略图跟指纹比距离，就能可靠区分「在对局」和「在大厅」。

为什么安全：
  · 只用 GDI 的 StretchBlt 从桌面 DC 抓 100 个像素，不碰游戏进程；
  · 不注入、不挂 DirectX、不做覆盖层，和截图工具/直播软件一个原理；
  · 抓不到（被反作弊挡住）就返回 None，自动退回窗口特征判断。
"""

from __future__ import annotations

import ctypes
import json
import time
from ctypes import wintypes
from pathlib import Path

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

SRCCOPY = 0x00CC0020
CAPTUREBLT = 0x40000000
HALFTONE = 4
DIB_RGB_COLORS = 0
SM_CXSCREEN = 0
SM_CYSCREEN = 1

GRID = 10
BLACK = 8  # 平均亮度低于它认为没抓到画面


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long), ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class RGBQUAD(ctypes.Structure):
    _fields_ = [("rgbBlue", ctypes.c_ubyte), ("rgbGreen", ctypes.c_ubyte),
                ("rgbRed", ctypes.c_ubyte), ("rgbReserved", ctypes.c_ubyte)]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", RGBQUAD * 1)]


def _bind() -> None:
    user32.GetDC.argtypes = [wintypes.HWND]
    user32.GetDC.restype = wintypes.HDC
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
    gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
    gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
    gdi32.DeleteDC.argtypes = [wintypes.HDC]
    gdi32.SetStretchBltMode.argtypes = [wintypes.HDC, ctypes.c_int]
    gdi32.StretchBlt.argtypes = [
        wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.DWORD,
    ]
    gdi32.StretchBlt.restype = wintypes.BOOL
    gdi32.GetDIBits.argtypes = [
        wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
        ctypes.c_void_p, ctypes.POINTER(BITMAPINFO), wintypes.UINT,
    ]
    gdi32.GetDIBits.restype = ctypes.c_int


_bind()


def grab(rect: tuple[int, int, int, int] | None = None, grid: int = GRID) -> list[tuple[int, int, int]] | None:
    """把一块屏幕区域缩成 grid×grid 的平均色指纹。"""
    if rect is None:
        rect = (0, 0, user32.GetSystemMetrics(SM_CXSCREEN),
                user32.GetSystemMetrics(SM_CYSCREEN))
    left, top, right, bottom = rect
    w = max(1, right - left)
    h = max(1, bottom - top)
    hdc = None
    memdc = None
    bmp = None
    old = None
    try:
        hdc = user32.GetDC(None)
        if not hdc:
            return None
        memdc = gdi32.CreateCompatibleDC(hdc)
        bmp = gdi32.CreateCompatibleBitmap(hdc, grid, grid)
        if not memdc or not bmp:
            return None
        old = gdi32.SelectObject(memdc, bmp)
        gdi32.SetStretchBltMode(memdc, HALFTONE)
        ok = gdi32.StretchBlt(memdc, 0, 0, grid, grid, hdc, left, top, w, h,
                              SRCCOPY | CAPTUREBLT)
        if not ok:
            return None
        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = grid
        bmi.bmiHeader.biHeight = -grid  # 自上而下
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0
        buf = (ctypes.c_ubyte * (grid * grid * 4))()
        if gdi32.GetDIBits(memdc, bmp, 0, grid, buf, ctypes.byref(bmi),
                           DIB_RGB_COLORS) == 0:
            return None
        out = []
        for i in range(grid * grid):
            b, g, r = buf[i * 4], buf[i * 4 + 1], buf[i * 4 + 2]
            out.append((r, g, b))
        return out
    except Exception:
        return None
    finally:
        try:
            if memdc and old:
                gdi32.SelectObject(memdc, old)
        except Exception:
            pass
        try:
            if bmp:
                gdi32.DeleteObject(bmp)
            if memdc:
                gdi32.DeleteDC(memdc)
            if hdc:
                user32.ReleaseDC(None, hdc)
        except Exception:
            pass


def distance(a: list, b: list) -> float:
    if not a or not b or len(a) != len(b):
        return 1.0
    total = 0
    for pa, pb in zip(a, b):
        total += abs(pa[0] - pb[0]) + abs(pa[1] - pb[1]) + abs(pa[2] - pb[2])
    return total / (len(a) * 3 * 255.0)


def is_black(sig: list | None) -> bool:
    if not sig:
        return True
    lum = sum((r + g + b) / 3 for r, g, b in sig) / len(sig)
    return lum < BLACK


class ScreenProbe:
    """每个游戏可以存两张指纹：对局中 / 大厅。"""

    def __init__(self, root: Path | str):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._cache: dict[str, dict] = {}
        self._last_ts = 0.0
        self._last = None  # (exe, label, dist)

    # ---------------- 指纹存取 ----------------
    def _path(self, exe: str) -> Path:
        safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in exe.lower())
        return self.root / f"{safe}.json"

    def load(self, exe: str) -> dict:
        exe = (exe or "").lower()
        if exe in self._cache:
            return self._cache[exe]
        data = {}
        try:
            data = json.loads(self._path(exe).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        self._cache[exe] = data
        return data

    def has(self, exe: str) -> bool:
        d = self.load(exe)
        return bool(d.get("match") or d.get("lobby"))

    def record(self, exe: str, label: str,
               rect: tuple[int, int, int, int] | None = None) -> dict:
        """把当前屏幕记为该游戏的「match」或「lobby」。"""
        exe = (exe or "").lower()
        sig = grab(rect)
        if is_black(sig):
            return {"ok": False, "reason": "没抓到画面（可能是独占全屏或反作弊拦截）"}
        data = self.load(exe)
        data[label] = [list(p) for p in sig]
        data["ts"] = time.time()
        try:
            self._path(exe).write_text(json.dumps(data), encoding="utf-8")
        except OSError:
            return {"ok": False, "reason": "写入失败"}
        self._cache[exe] = data
        return {"ok": True, "distance": self.compare(exe, sig)}

    def compare(self, exe: str, sig) -> dict:
        data = self.load(exe)
        out = {}
        for label in ("match", "lobby"):
            ref = data.get(label)
            if ref:
                out[label] = round(distance(sig, [tuple(p) for p in ref]), 3)
        return out

    def clear(self, exe: str) -> None:
        exe = (exe or "").lower()
        try:
            self._path(exe).unlink(missing_ok=True)
        except OSError:
            pass
        self._cache.pop(exe, None)

    # ---------------- 实时判定 ----------------
    def classify(self, exe: str, rect, threshold: float = 0.14) -> tuple[str, float]:
        """返回 ("match"|"lobby"|"", 距离)。"""
        data = self.load(exe)
        if not data:
            return "", 1.0
        sig = grab(rect)
        if is_black(sig):
            return "", 1.0
        d_match = distance(sig, [tuple(p) for p in data["match"]]) if data.get("match") else 1.0
        d_lobby = distance(sig, [tuple(p) for p in data["lobby"]]) if data.get("lobby") else 1.0
        if data.get("match") and data.get("lobby"):
            if min(d_match, d_lobby) > 0.40:
                return "", min(d_match, d_lobby)
            return ("match" if d_match <= d_lobby else "lobby"), min(d_match, d_lobby)
        if data.get("match"):
            return ("match", d_match) if d_match <= threshold else ("", d_match)
        if data.get("lobby"):
            return ("lobby", d_lobby) if d_lobby <= threshold else ("", d_lobby)
        return "", 1.0
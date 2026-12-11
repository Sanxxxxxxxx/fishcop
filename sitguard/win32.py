"""Win32 传感器：只使用「看一眼」级别的公开 API。

明确不做（这些都是反作弊的高危特征）：
  ✗ 进程注入 / CreateRemoteThread / DLL 注入
  ✗ ReadProcessMemory 读游戏内存
  ✗ SetWindowsHookEx 全局键盘鼠标钩子（会进到游戏的输入链路）
  ✗ DirectX / Vulkan 覆盖层、画面捕获
  ✗ 修改游戏文件、调试权限（SeDebugPrivilege）

只做：
  ✓ EnumWindows + GetWindowText 看窗口（每个普通程序都这么干）
  ✓ QueryFullProcessImageNameW 拿进程名（只需要 LIMITED_INFORMATION 权限）
  ✓ GetLastInputInfo 判断有没有人动键鼠（系统全局计数器，不挂钩子）
  ✓ GetCursorInfo 看光标有没有被游戏藏起来（对局中的常见特征）
  ✓ GetProcessTimes 看 CPU 时间差（可选，可关）
  ✓ SHQueryUserNotificationState 问系统「现在有全屏游戏吗」
"""

from __future__ import annotations

import ctypes
import os
import sys
from ctypes import wintypes

IS_WINDOWS = sys.platform == "win32"

# ---------------------------------------------------------------- 常量
GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_EX_TOOLWINDOW = 0x00000080

MONITOR_DEFAULTTONEAREST = 2
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
CURSOR_SHOWING = 0x00000001

QUNS_NOT_PRESENT = 1
QUNS_BUSY = 2
QUNS_RUNNING_D3D_FULL_SCREEN = 3
QUNS_PRESENTATION_MODE = 4
QUNS_ACCEPTS_NOTIFICATIONS = 5
QUNS_QUIET_TIME = 6
QUNS_APP = 7

if IS_WINDOWS:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
else:  # pragma: no cover - 仅为导入不炸
    user32 = kernel32 = shell32 = None


def _bind() -> None:
    if not IS_WINDOWS:
        return
    # --- user32
    user32.EnumWindows.argtypes = [ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM), wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.IsIconic.restype = wintypes.BOOL
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowRect.restype = wintypes.BOOL
    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.MonitorFromWindow.restype = wintypes.HANDLE
    user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
    user32.GetMonitorInfoW.restype = wintypes.BOOL
    if hasattr(user32, "GetWindowLongPtrW"):
        user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    user32.GetCursorInfo.argtypes = [ctypes.c_void_p]
    user32.GetCursorInfo.restype = wintypes.BOOL
    user32.IsWindow.argtypes = [wintypes.HWND]
    user32.IsWindow.restype = wintypes.BOOL
    user32.GetParent.argtypes = [wintypes.HWND]
    user32.GetParent.restype = wintypes.HWND
    # --- kernel32
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
    ]
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    user32.GetLastInputInfo.argtypes = [ctypes.c_void_p]
    user32.GetLastInputInfo.restype = wintypes.BOOL
    user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
    user32.AttachThreadInput.restype = wintypes.BOOL
    user32.BringWindowToTop.argtypes = [wintypes.HWND]
    user32.BringWindowToTop.restype = wintypes.BOOL
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    kernel32.GetCurrentThreadId.restype = wintypes.DWORD
    user32.GetTopWindow.argtypes = [wintypes.HWND]
    user32.GetTopWindow.restype = wintypes.HWND
    user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetWindow.restype = wintypes.HWND
    user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                    wintypes.UINT]
    user32.SetWindowPos.restype = wintypes.BOOL
    kernel32.GetTickCount64.restype = ctypes.c_ulonglong
    kernel32.GetProcessTimes.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.FILETIME), ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME), ctypes.POINTER(wintypes.FILETIME),
    ]
    kernel32.GetProcessTimes.restype = wintypes.BOOL
    # --- shell32
    shell32.SHQueryUserNotificationState.argtypes = [ctypes.POINTER(ctypes.c_int)]
    shell32.SHQueryUserNotificationState.restype = ctypes.c_long


_bind()


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", RECT),
                ("rcWork", RECT), ("dwFlags", wintypes.DWORD)]


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


class CURSORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("hCursor", wintypes.HANDLE), ("ptScreenPos", wintypes.POINT)]


# ---------------------------------------------------------------- API
def enum_windows() -> list[int]:
    if not IS_WINDOWS:
        return []
    out: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _cb(hwnd, _lparam):
        try:
            if user32.IsWindowVisible(hwnd):
                ex = _window_exstyle(hwnd)
                if not (ex & WS_EX_TOOLWINDOW):
                    out.append(int(hwnd))
        except Exception:
            pass
        return True

    try:
        user32.EnumWindows(_cb, 0)
    except Exception:
        pass
    return out


def _window_long(hwnd: int, index: int) -> int:
    try:
        return int(user32.GetWindowLongPtrW(hwnd, index))
    except Exception:
        return 0


def _window_exstyle(hwnd: int) -> int:
    return _window_long(hwnd, GWL_EXSTYLE)


def foreground_window() -> int:
    try:
        return int(user32.GetForegroundWindow())
    except Exception:
        return 0


def window_pid(hwnd: int) -> int:
    try:
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value)
    except Exception:
        return 0


def window_text(hwnd: int) -> str:
    try:
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 2)
        user32.GetWindowTextW(hwnd, buf, length + 2)
        return buf.value
    except Exception:
        return ""


def window_class(hwnd: int) -> str:
    try:
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, buf, 256)
        return buf.value
    except Exception:
        return ""


def window_rect(hwnd: int):
    # 注意：GetWindowRect 的 argtypes 是 POINTER(wintypes.RECT)，
    # 这里必须用 wintypes.RECT，用自定义 RECT 会抛 TypeError 被吞掉。
    try:
        r = wintypes.RECT()
        if not user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(r)):
            return None
        return (r.left, r.top, r.right, r.bottom)
    except Exception:
        return None


def monitor_rect(hwnd: int):
    try:
        mon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
        if not mon:
            return None
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if not user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
            return None
        r = mi.rcMonitor
        return (r.left, r.top, r.right, r.bottom)
    except Exception:
        return None


def is_window(hwnd: int) -> bool:
    try:
        return bool(user32.IsWindow(hwnd))
    except Exception:
        return False


def is_iconic(hwnd: int) -> bool:
    try:
        return bool(user32.IsIconic(hwnd))
    except Exception:
        return False


def is_fullscreen(hwnd: int, rect, mon) -> tuple[bool, bool]:
    """返回 (像全屏, 像最大化)。"""
    if rect is None or mon is None:
        return False, False
    try:
        covers = (
            abs(rect[0] - mon[0]) <= 2 and abs(rect[1] - mon[1]) <= 2
            and abs(rect[2] - mon[2]) <= 2 and abs(rect[3] - mon[3]) <= 2
        )
        if not covers:
            return False, False
        style = _window_long(hwnd, GWL_STYLE)
        chrome = bool(style & WS_CAPTION) or bool(style & WS_THICKFRAME)
        if chrome:
            return False, True
        return True, False
    except Exception:
        return False, False


def idle_seconds() -> float:
    if not IS_WINDOWS:
        return 0.0
    try:
        info = LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if not user32.GetLastInputInfo(ctypes.byref(info)):
            return 0.0
        now = int(kernel32.GetTickCount64())
        elapsed = (now - int(info.dwTime)) & 0xFFFFFFFF
        return elapsed / 1000.0
    except Exception:
        return 0.0


def cursor_hidden() -> bool:
    if not IS_WINDOWS:
        return False
    try:
        ci = CURSORINFO()
        ci.cbSize = ctypes.sizeof(CURSORINFO)
        if not user32.GetCursorInfo(ctypes.byref(ci)):
            return False
        return not bool(ci.flags & CURSOR_SHOWING)
    except Exception:
        return False


def shell_notification_state() -> int:
    if not IS_WINDOWS:
        return QUNS_ACCEPTS_NOTIFICATIONS
    try:
        state = ctypes.c_int(0)
        hr = shell32.SHQueryUserNotificationState(ctypes.byref(state))
        if hr != 0:
            return QUNS_ACCEPTS_NOTIFICATIONS
        return int(state.value)
    except Exception:
        return QUNS_ACCEPTS_NOTIFICATIONS


def process_image_name(pid: int) -> str:
    """进程完整路径（只申请 QUERY_LIMITED_INFORMATION，不申请读内存）。"""
    if not IS_WINDOWS or pid <= 0 or pid == 4:
        return ""
    handle = None
    try:
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return ""
        size = wintypes.DWORD(2048)
        buf = ctypes.create_unicode_buffer(2048)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    except Exception:
        return ""
    finally:
        if handle:
            try:
                kernel32.CloseHandle(handle)
            except Exception:
                pass


def process_times(pid: int) -> float | None:
    """返回进程累计 CPU 秒数（kernel+user）。"""
    if not IS_WINDOWS or pid <= 0 or pid == 4:
        return None
    handle = None
    try:
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return None
        creation, exit_, kernel, user = (wintypes.FILETIME() for _ in range(4))
        if not kernel32.GetProcessTimes(
            handle, ctypes.byref(creation), ctypes.byref(exit_),
            ctypes.byref(kernel), ctypes.byref(user)
        ):
            return None
        total = (kernel.dwHighDateTime << 32 | kernel.dwLowDateTime) + \
                (user.dwHighDateTime << 32 | user.dwLowDateTime)
        return total / 1e7
    except Exception:
        return None
    finally:
        if handle:
            try:
                kernel32.CloseHandle(handle)
            except Exception:
                pass


def get_parent(hwnd: int) -> int:
    try:
        return int(user32.GetParent(wintypes.HWND(hwnd)) or 0)
    except Exception:
        return 0


def minimize_window(hwnd: int) -> bool:
    """让窗口最小化。用 WM_SYSCOMMAND/SC_MINIMIZE 走“用户点最小化”的那条路，
    很多全屏游戏会忽略 ShowWindow(SW_MINIMIZE)，但对这条消息是买账的。"""
    try:
        h = wintypes.HWND(hwnd)
        if user32.IsIconic(h):
            return True
        # PostMessage 不阻塞：SendMessage 遇到卡住的游戏线程会把 UI 一起冻住
        user32.PostMessageW(h, 0x0112, 0xF020, 0)       # WM_SYSCOMMAND / SC_MINIMIZE
        return True
    except Exception:
        return False


def window_above(mine: int, other: int) -> bool:
    """other 是否排在 mine 上面（z 序更靠前）。"""
    try:
        h = user32.GetTopWindow(None)
        guard = 0
        while h and guard < 400:
            guard += 1
            if h == mine:
                return False
            if h == other:
                return True
            h = user32.GetWindow(wintypes.HWND(h), 2)   # GW_HWNDNEXT
        return False
    except Exception:
        return False


def force_foreground(hwnd: int) -> bool:
    """把窗口顶到最前并激活——全屏游戏（独占全屏）里弹窗会被盖住，
    只有让游戏让出前台才会显示出来。"""
    if not IS_WINDOWS or not hwnd:
        return False
    try:
        h = wintypes.HWND(hwnd)
        user32.ShowWindow(h, 5)              # SW_SHOW
        user32.SetWindowPos(h, wintypes.HWND(-1), 0, 0, 0, 0,
                            0x0001 | 0x0002 | 0x0040)   # NOSIZE|NOMOVE|SHOWWINDOW
        fg = int(user32.GetForegroundWindow() or 0)
        if fg and fg != hwnd:
            tid_fg = user32.GetWindowThreadProcessId(wintypes.HWND(fg), None)
            tid_me = kernel32.GetCurrentThreadId()
            attached = bool(user32.AttachThreadInput(tid_fg, tid_me, True))
            user32.BringWindowToTop(h)
            ok = bool(user32.SetForegroundWindow(h))
            if attached:
                user32.AttachThreadInput(tid_fg, tid_me, False)
            return ok
        return bool(user32.SetForegroundWindow(h))
    except Exception:
        return False


def dark_titlebar(hwnd: int) -> bool:
    """让系统标题栏跟着变深色（Win10 1809+）。"""
    if not IS_WINDOWS or not hwnd:
        return False
    try:
        dwm = ctypes.WinDLL("dwmapi")
        dwm.DwmSetWindowAttribute.argtypes = [
            wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        dwm.DwmSetWindowAttribute.restype = ctypes.c_long
        value = ctypes.c_int(1)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE / 旧编号
            if dwm.DwmSetWindowAttribute(
                wintypes.HWND(hwnd), attr, ctypes.byref(value), ctypes.sizeof(value)
            ) == 0:
                # 属性设好后要强制重画一次非客户区，否则标题栏还是白的
                swp = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020
                user32.SetWindowPos(wintypes.HWND(hwnd), None, 0, 0, 0, 0, swp)
                return True
    except Exception:
        pass
    return False


def set_dpi_aware() -> None:
    if not IS_WINDOWS:
        return
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
        return
    except Exception:
        pass
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def screen_size() -> tuple[int, int]:
    """物理像素尺寸（和窗口坐标同一套坐标系）。"""
    try:
        return (int(user32.GetSystemMetrics(SM_CXSCREEN)),
                int(user32.GetSystemMetrics(SM_CYSCREEN)))
    except Exception:
        return (1920, 1080)


def cpu_count() -> int:
    try:
        return max(1, os.cpu_count() or 1)
    except Exception:
        return 1
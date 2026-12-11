"""世界快照：引擎只依赖这里的纯数据，不依赖任何 Win32 调用。"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class WindowInfo:
    """一个顶层可视窗口。"""

    hwnd: int = 0
    pid: int = 0
    exe: str = ""            # 小写可执行文件名，如 "code.exe"；读不到时为 ""
    title: str = ""
    cls: str = ""            # 窗口类名，读不到进程时用于兜底识别
    fullscreen: bool = False
    geom_missing: bool = False   # GetWindowRect 失败（独占全屏常见）
    rect: tuple[int, int, int, int] | None = None
    maximized: bool = False
    foreground: bool = False
    cursor_hidden: bool = False
    monitor: tuple[int, int, int, int] = (0, 0, 0, 0)


@dataclass(frozen=True)
class LolSnapshot:
    """英雄联盟官方 Live Client Data API 的快照（只在载入对局时存在）。"""

    in_game: bool = False
    game_time: float = 0.0
    mode: str = ""
    champion: str = ""
    player: str = ""
    ts: float = 0.0


@dataclass(frozen=True)
class ScreenSignal:
    """屏幕指纹判定结果：match / lobby / ""。"""

    label: str = ""
    dist: float = 1.0
    exe: str = ""


@dataclass(frozen=True)
class World:
    t: float = 0.0
    idle_seconds: float = 0.0
    windows: tuple[WindowInfo, ...] = ()
    cpu: dict[str, float] = field(default_factory=dict)
    d3d_fullscreen: bool = False
    lol: LolSnapshot | None = None
    screen: ScreenSignal | None = None

    @property
    def foreground(self) -> WindowInfo | None:
        for win in self.windows:
            if win.foreground:
                return win
        return None

    def window_of(self, exe: str) -> WindowInfo | None:
        exe = exe.lower()
        best: WindowInfo | None = None
        for win in self.windows:
            if win.exe == exe:
                if win.foreground:
                    return win
                best = best or win
        return best
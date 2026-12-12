"""事件：引擎输出给 UI / 通知层的东西。全部是纯数据。"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ReminderDue:
    at: float
    sitting_seconds: float
    due_sitting_seconds: float = 0.0     # 到点那一刻已经坐了多少
    deferred: bool = False               # 是否因为在对局中被延后
    deferred_seconds: float = 0.0        # 延后了多久
    game: str = ""
    match_seconds: float = 0.0
    reason: str = "due"                  # due | deferred | renag | max_defer | snooze
    kind: str = field(default="reminder", init=False)


@dataclass
class StoodUp:
    """提醒之后检测到「没有输入」——人应该站起来了，不用按任何键。"""

    at: float
    idle_seconds: float
    sitting_seconds: float = 0.0
    kind: str = field(default="stood_up", init=False)


@dataclass
class StillSitting:
    """观察窗口结束，人还坐着（键盘鼠标一直在动）。"""

    at: float
    sitting_seconds: float
    next_remind_in: float = 0.0
    kind: str = field(default="still_sitting", init=False)


@dataclass
class MatchStart:
    at: float
    game: str
    detail: str = ""
    kind: str = field(default="match_start", init=False)


@dataclass
class MatchEnd:
    at: float
    game: str
    seconds: float
    sitting_seconds: float = 0.0
    counted: bool = True
    kind: str = field(default="match_end", init=False)


@dataclass
class BreakDetected:
    at: float
    away_seconds: float
    sitting_seconds: float = 0.0
    reason: str = "away"                 # away | sleep
    kind: str = field(default="break", init=False)


@dataclass
class ActivityChanged:
    at: float
    category: str
    exe: str
    title: str = ""
    kind: str = field(default="activity", init=False)


Event = object  # 仅供类型注解的宽松别名

@dataclass
class RestEnded:
    """离开键盘的一段时间结束（有输入了）。"""

    at: float
    seconds: float

    kind = "rest_end"

@dataclass
class CheckIn:
    """长时间没有操作（不是在提醒流程里）——问一句还在不在。"""

    at: float
    idle_seconds: float
    attempt: int = 1        # 1=第一次问，2=十分钟后再问一次

    kind = "checkin"

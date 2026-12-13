"""配置：JSON 持久化，带取值范围钳制，坏值不会让程序崩。"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

APP_NAME = "FishCop"
APP_TITLE = "摸鱼警长"
APP_TAGLINE = "久坐通缉令"
APP_VERSION = "2.0.0"


def default_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return Path(base) / APP_NAME


def _clamp(value, lo, hi):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return lo
    return max(lo, min(hi, value))


@dataclass
class GameRuleCfg:
    """用户自定义的游戏规则（比 games.json 优先级高，用于覆盖/新增）。"""

    exe: str = ""
    name: str = ""
    mode: str = "auto"           # auto | presence | hints | screen
    hints_start: list[str] = field(default_factory=list)
    hints_end: list[str] = field(default_factory=list)
    title_contains: list[str] = field(default_factory=list)
    min_match_seconds: float = 60.0
    enabled: bool = True


@dataclass
class Config:
    # ---- 提醒 ----
    reminder_interval_min: float = 45.0   # 连续久坐多久提醒一次
    snooze_min: float = 10.0              # 「稍后提醒」延时
    renag_min: float = 5.0                # 提醒后没起身，再过多久喊一次
    sound: bool = True
    popup_seconds: float = 25.0           # 弹窗停留时间

    # ---- 起身判定（不按任何键）----
    stand_up_idle: float = 15.0
    stand_up_confirm: float = 45.0       # 连续这么久没输入才算「真的起身」（短停顿不算）
    min_rest_seconds: float = 60.0
    checkin_min: float = 10.0            # 多久没操作就弹「还在吗」（0 = 关）
    checkin_repeat_min: float = 10.0     # 第一次没回应，隔这么久再问一次（之后不再问）
    checkin_enabled: bool = True        # 短于这个不算“休息”（只是随手停了一下）           # 提醒后多久没输入 = 你起来了
    stand_up_window: float = 75.0         # 观察窗口：这段时间内没起身就再喊

    # ---- 人在不在 ----
    idle_away_seconds: float = 180.0      # 无键鼠输入多久算离开
    break_reset_seconds: float = 120.0    # 离开多久算真正休息、久坐归零

    # ---- 游戏识别 ----
    match_enter_confirm: float = 5.0      # 信号持续多久判定「开局」
    match_exit_confirm: float = 8.0       # 信号持续多久判定「单局结束」
    min_match_seconds: float = 60.0       # 短于此时长不计为一局
    match_enter_score: float = 0.6
    match_exit_score: float = 0.4
    bg_match_grace: float = 90.0         # 对局中切出去多久后开始允许提醒
    post_game_delay: float = 4.0          # 局末先等几秒（退出全屏/结算动画）再弹提醒
    max_match_minutes: float = 75.0       # 单局最长时长，超过就当识别卡住了
    max_defer_min: float = 180.0          # 单场最多延后多久，0=不限
    defer_during_lobby: bool = False      # 大厅里是否也延后（默认不延后）

    # ---- 屏幕特征（给无畏契约/三角洲这类分不清大厅与对局的游戏）----
    screen_check: bool = True             # 是否启用屏幕特征比对
    screen_interval: float = 2.5          # 比对间隔（秒）

    # ---- 采集/性能 ----
    poll_seconds: float = 2.0             # 平时只看前台窗口
    game_poll_seconds: float = 3.0        # 对局中降低采样
    full_scan_seconds: float = 10.0       # 每多少秒扫一次全部窗口
    stealth_mode: bool = True             # 对局中只盯那一个游戏窗口
    lol_api: bool = True                  # 英雄联盟官方本地只读接口
    cpu_sampling: bool = True             # 采样前台/游戏进程 CPU
    paused_games: list[str] = field(default_factory=list)

    # ---- 界面/隐私 ----
    auto_start: bool = False
    start_minimized: bool = False
    store_titles: bool = False
    force_front: bool = True              # 全屏游戏时把提醒顶到最前（游戏会让出前台）
    fish_anim: bool = True                # 大肥鱼爬屏动画
    fish_speed: float = 1.0
    theme: str = "light"
    mini_mode: bool = False

    # ---- 自定义游戏规则 ----
    custom_games: list[GameRuleCfg] = field(default_factory=list)

    # ---- 运行态（会持久化，但用户一般不直接改）----
    paused_until: float = 0.0
    today_dismissed: str = ""

    def normalized(self) -> "Config":
        self.reminder_interval_min = _clamp(self.reminder_interval_min, 1, 180)
        self.snooze_min = _clamp(self.snooze_min, 1, 120)
        self.renag_min = _clamp(self.renag_min, 1, 120)
        self.popup_seconds = _clamp(self.popup_seconds, 5, 600)
        self.stand_up_idle = _clamp(self.stand_up_idle, 5, 120)
        self.stand_up_window = _clamp(self.stand_up_window, 20, 600)
        self.idle_away_seconds = _clamp(self.idle_away_seconds, 30, 3600)
        self.break_reset_seconds = max(
            self.break_reset_seconds, self.idle_away_seconds + 30
        )
        self.break_reset_seconds = _clamp(self.break_reset_seconds, 60, 7200)
        self.match_enter_confirm = _clamp(self.match_enter_confirm, 0, 60)
        self.match_exit_confirm = _clamp(self.match_exit_confirm, 1, 120)
        self.min_match_seconds = _clamp(self.min_match_seconds, 0, 1800)
        self.match_enter_score = _clamp(self.match_enter_score, 0.3, 1.0)
        self.match_exit_score = min(
            _clamp(self.match_exit_score, 0.0, 0.9), self.match_enter_score - 0.05
        )
        self.bg_match_grace = _clamp(self.bg_match_grace, 0, 1800)
        self.post_game_delay = _clamp(self.post_game_delay, 0, 60)
        self.max_match_minutes = _clamp(self.max_match_minutes, 10, 600)
        self.max_defer_min = _clamp(self.max_defer_min, 0, 600)
        self.screen_interval = _clamp(self.screen_interval, 1.0, 30)
        self.poll_seconds = _clamp(self.poll_seconds, 1.0, 10)
        self.game_poll_seconds = _clamp(self.game_poll_seconds, 1.0, 30)
        self.full_scan_seconds = _clamp(self.full_scan_seconds, 3, 120)
        self.fish_speed = _clamp(self.fish_speed, 0.5, 3.0)
        self.paused_games = [str(x).lower() for x in self.paused_games]
        return self

    # ---------- 磁盘 ----------
    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Config":
        cfg = cls()
        known = {f.name for f in fields(cls)}
        for key, value in (data or {}).items():
            if key not in known:
                continue
            if key == "custom_games":
                rules = []
                for item in value or []:
                    if not isinstance(item, dict):
                        continue
                    rule = GameRuleCfg()
                    for f in fields(GameRuleCfg):
                        if f.name in item:
                            setattr(rule, f.name, item[f.name])
                    rules.append(rule)
                cfg.custom_games = rules
            else:
                setattr(cfg, key, value)
        return cfg.normalized()


class ConfigStore:
    def __init__(self, data_dir: Path | None = None):
        self.data_dir = Path(data_dir) if data_dir else default_data_dir()
        self.path = self.data_dir / "config.json"

    def load(self) -> Config:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return Config().normalized()
        return Config.from_dict(raw)

    def save(self, cfg: Config) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps(cfg.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(tmp, self.path)
"""核心引擎：久坐计时 + 对局延后 + 局末补发 + 「不用按键」的起身判定。纯逻辑。

规则一句话：
  · 连续坐着（有输入）累计满 N 分钟就提醒；
  · 正在一局游戏里 → 压住不弹，标记「待补发」，局末立刻补发；
  · 提醒之后 **不按任何键**：只要键盘鼠标停下来 ≥ stand_up_idle 秒，就认为你去活动了，
    久坐归零；如果一直有输入说明你还坐着，隔 renag_min 分钟再喊一次；
  · 人离开 ≥ break_reset 秒 → 也算休息过，久坐归零。
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from .classify import classify
from .config import Config
from .events import (
    CheckIn,
    RestEnded,
    ActivityChanged,
    BreakDetected,
    MatchEnd,
    MatchStart,
    ReminderDue,
    StillSitting,
    StoodUp,
)
from .games import GameDB, GameTracker, MatchInfo
from .world import World

_dt_cap = 30.0  # 单拍最多计入的时长；超过视为休眠/时钟跳变


@dataclass
class _Pending:
    at: float
    sitting: float
    deliver_at: float = 0.0
    game: str = ""
    match_seconds: float = 0.0


@dataclass
class Activity:
    category: str = "other"
    exe: str = ""
    title: str = ""
    since: float = 0.0
    key: tuple = ()


class Engine:
    def __init__(self, cfg: Config, db: GameDB, wall_fn=time.time, day_fn=None):
        self.cfg = cfg
        self.db = db
        self.tracker = GameTracker(cfg, db)
        self.wall_fn = wall_fn
        self.day_fn = day_fn or (
            lambda: time.strftime("%Y-%m-%d", time.localtime(wall_fn()))
        )

        self.now = 0.0
        self.last_t: float | None = None
        self.sitting_seconds = 0.0
        self.sitting_start = 0.0
        self.threshold = cfg.reminder_interval_min * 60.0

        self.away = False
        self.away_since: float | None = None
        self.rest_start: float | None = None
        self.awaiting_checkin = False
        self.checkin_count = 0          # 这次离开已经问了几次（最多 2 次）
        self.checkin_next_at = 0.0      # 下一次允许询问的时间点        # 正在休息（离开键盘）的起点
        self.rest_seconds_today = 0.0

        self.awaiting_ack = False
        self.awaiting_stand = False
        self.stand_from = 0.0
        self.stand_deadline = 0.0
        self.renag_at: float | None = None
        self.pending: _Pending | None = None

        self.pause_until = 0.0
        self.paused = False

        self.activity = Activity()
        self.acc: dict[tuple[str, str], float] = {}
        self.defer_seconds = 0.0
        self.last_reminder_at: float | None = None
        self.last_stood_up_at: float | None = None
        self.last_still_at: float | None = None
        self.reminders_fired = 0
        self.deferred_count = 0
        self.stand_up_count = 0
        self.match_count_today = 0
        self.match_seconds_today = 0.0
        self.day = self.day_fn()
        self.today_dismissed = cfg.today_dismissed == self.day

    # ------------------------------------------------------------------ 对外
    @property
    def match(self) -> MatchInfo | None:
        return self.tracker.match_info(self.now)

    # ------------------------------------------------------------ 存档
    def save_state(self) -> dict:
        """当前这一轮计时状态（用于进程重启后续上）。"""
        return {
            "sitting": round(self.sitting_seconds, 1),
            "threshold": round(self.threshold, 1),
            "wall": time.time(),
            "day": time.strftime("%Y-%m-%d"),
            "rest": round(self.rest_seconds, 1) if self.resting else 0.0,
        }

    def restore_state(self, data: dict | None, max_gap: float = 300.0) -> bool:
        """恢复计时。离开太久（关机/隔夜）就不接了，从 0 重新算。"""
        if not data:
            return False
        try:
            gap = time.time() - float(data.get("wall", 0))
            sitting = float(data.get("sitting", 0))
            threshold = float(data.get("threshold", 0))
        except Exception:
            return False
        if gap < 0 or gap > max_gap or sitting <= 0:
            return False
        if data.get("day") and data["day"] != time.strftime("%Y-%m-%d"):
            return False
        self.sitting_seconds = sitting
        self.threshold = max(sitting + 60.0, threshold)
        return True

    @property
    def resting(self) -> bool:
        return self.rest_start is not None

    @property
    def rest_seconds(self) -> float:
        """本次已经休息了多久（秒）。"""
        if self.rest_start is None:
            return 0.0
        return max(0.0, self.now - self.rest_start)

    def _start_rest(self, now: float) -> None:
        if self.rest_start is None:
            self.rest_start = now

    def _end_rest(self, now: float) -> float:
        if self.rest_start is None:
            return 0.0
        dur = max(0.0, now - self.rest_start)
        self.rest_start = None
        if dur >= self.cfg.min_rest_seconds:
            self.rest_seconds_today += dur
            return dur
        return 0.0

    @property
    def next_due_in(self) -> float | None:
        if self.paused or self.today_dismissed:
            return None
        if self.pending is not None:
            return 0.0
        if self.awaiting_stand or self.awaiting_ack:
            return None
        return max(0.0, self.threshold - self.sitting_seconds)

    @property
    def defer_active(self) -> bool:
        if self.cfg.defer_during_lobby and self.tracker.lobby_active:
            return True
        return self.tracker.defer_active

    @property
    def stand_remaining(self) -> float:
        if not self.awaiting_stand:
            return 0.0
        return max(0.0, self.stand_deadline - self.now)

    def pause(self, minutes: float) -> None:
        self.pause_until = self.now + max(0.0, minutes) * 60.0
        self.paused = self.pause_until > self.now
        self.cfg.paused_until = self.wall_fn() + max(0.0, minutes) * 60.0

    def resume(self) -> None:
        self.pause_until = 0.0
        self.paused = False
        self.cfg.paused_until = 0.0
        self._reset_sitting(self.now)

    def acknowledge(self) -> None:
        """手动点「我起来了」：久坐归零。"""
        self._reset_sitting(self.now)
        self.away = False
        self.away_since = None
        self.stand_up_count += 1
        self.last_stood_up_at = self.now

    def snooze(self) -> None:
        self.awaiting_ack = False
        self.awaiting_stand = False
        self.renag_at = None
        self.pending = None
        self.threshold = self.sitting_seconds + self.cfg.snooze_min * 60.0
        self.defer_seconds = 0.0

    def dismiss_today(self) -> None:
        self.today_dismissed = True
        self.cfg.today_dismissed = self.day
        self.pending = None
        self.awaiting_ack = False
        self.awaiting_stand = False
        self.renag_at = None

    def set_config(self, cfg: Config) -> None:
        self.cfg = cfg.normalized()
        self.tracker.cfg = self.cfg
        if not self.awaiting_ack and self.pending is None:
            self.threshold = self.sitting_seconds + self.cfg.reminder_interval_min * 60.0
        self.day = self.day_fn()
        self.today_dismissed = self.cfg.today_dismissed == self.day

    def pop_stats(self) -> dict[tuple[str, str], float]:
        data = self.acc
        self.acc = {}
        return data

    # ------------------------------------------------------------------ 一拍
    def tick(self, w: World) -> list:
        events: list = []
        now = w.t
        dt = 0.0 if self.last_t is None else now - self.last_t
        self.last_t = now
        if dt < 0:
            dt = 0.0
        if dt > _dt_cap:
            if self.sitting_seconds > 60:
                events.append(BreakDetected(
                    at=now, away_seconds=dt,
                    sitting_seconds=self.sitting_seconds, reason="sleep",
                ))
            self._reset_sitting(now)
            dt = 0.0
        self.now = now
        self._day_rollover()

        if now < self.pause_until:
            self.paused = True
            self.activity = Activity(category="paused", since=self.activity.since,
                                     key=("paused",))
            return events
        if self.paused:
            self.paused = False
            self._reset_sitting(now)

        # ---- 游戏（开局 / 单局结束）----
        for ev in self.tracker.update(w):
            if isinstance(ev, MatchStart):
                events.append(ev)
            elif isinstance(ev, MatchEnd):
                if ev.counted:
                    self.match_count_today += 1
                    self.match_seconds_today += ev.seconds
                events.append(ev)
                if self.pending is not None:
                    self.pending.deliver_at = now + self.cfg.post_game_delay
                    self.pending.game = ev.game
                    self.pending.match_seconds = ev.seconds
                    self.pending.sitting = max(self.pending.sitting, self.sitting_seconds)

        # ---- 人在不在 ----
        away = w.idle_seconds >= self.cfg.idle_away_seconds and not self.tracker.in_match
        if away:
            if not self.away:
                self.away = True
                self.away_since = now
            if w.idle_seconds >= self.cfg.break_reset_seconds:
                if self.sitting_seconds > 60:
                    events.append(BreakDetected(
                        at=now, away_seconds=w.idle_seconds,
                        sitting_seconds=self.sitting_seconds, reason="away",
                    ))
                self._reset_sitting(now)
        else:
            if self.away:
                self.away = False
                self.away_since = None

        # ---- 长时间没操作：最多问两次，不理就不再打扰 ----
        idle = float(getattr(w, "idle_seconds", 0.0) or 0.0)
        if idle < self.cfg.stand_up_idle:
            # 有输入 = 人回来了，查岗清零，下次离开重新开始
            self.checkin_count = 0
            self.checkin_next_at = 0.0
            self.awaiting_checkin = False
        elif (self.cfg.checkin_enabled and self.cfg.checkin_min > 0
              and not self.tracker.in_match and self.pending is None
              and not self.awaiting_checkin and self.checkin_count < 2):
            if self.checkin_count == 0:
                due = idle >= self.cfg.checkin_min * 60.0
            else:
                due = now >= self.checkin_next_at
            if due:
                self.checkin_count += 1
                self.awaiting_checkin = True
                if self.checkin_count == 1:
                    self.checkin_next_at = now + self.cfg.checkin_repeat_min * 60.0
                events.append(CheckIn(at=now, idle_seconds=idle,
                                      attempt=self.checkin_count))

        # ---- 起身判定：不按任何键 ----
        stand_events = self._watch_stand(w)
        events.extend(stand_events)

        # ---- 休息计时 ----
        if any(isinstance(e, (StoodUp, BreakDetected)) for e in stand_events + events):
            self._start_rest(now)
        if self.rest_start is not None and w.idle_seconds < self.cfg.stand_up_idle:
            rest = self._end_rest(now)
            if rest > 0:
                events.append(RestEnded(at=now, seconds=rest))
                self._reset_sitting(now)

        # ---- 久坐累计（休息中不计）----
        if not self.away and not self.resting:
            self.sitting_seconds += dt

        # ---- 活动识别（展示 + 统计）----
        events.extend(self._track_activity(w, dt))

        # ---- 提醒 ----
        events.extend(self._reminders(now))

        self.defer_seconds = (now - self.pending.at) if self.pending is not None else 0.0
        return events

    # ------------------------------------------------------------------ 内部
    def _watch_stand(self, w: World) -> list:
        if not self.awaiting_stand or self.tracker.in_match:
            return []
        # 只有连续 stand_up_confirm 秒没有输入，才算真的起身；
        # 15~45 秒的停顿（看弹窗、发呆）不算，久坐时长保留。
        if w.idle_seconds >= self.cfg.stand_up_confirm:
            sitting = self.sitting_seconds
            self.awaiting_stand = False
            self.awaiting_ack = False
            self._reset_sitting(self.now)
            self.stand_up_count += 1
            self.last_stood_up_at = self.now
            return [StoodUp(at=self.now, idle_seconds=w.idle_seconds,
                            sitting_seconds=sitting)]
        if self.now - self.stand_from >= self.cfg.stand_up_window:
            self.awaiting_stand = False
            self.awaiting_ack = False
            self.threshold = self.sitting_seconds + self.cfg.renag_min * 60.0
            self.last_still_at = self.now
            return [StillSitting(
                at=self.now, sitting_seconds=self.sitting_seconds,
                next_remind_in=self.cfg.renag_min * 60.0,
            )]
        return []

    def _reminders(self, now: float) -> list:
        events: list = []
        if self.today_dismissed:
            return events
        defer = self.defer_active

        # 1) 被压住的提醒：局末补发
        if self.pending is not None:
            p = self.pending
            due = now >= p.deliver_at
            over = (
                self.cfg.max_defer_min > 0
                and (now - p.at) >= self.cfg.max_defer_min * 60.0
                and not self.tracker.in_match
            )
            if due and (not defer or over):
                self.pending = None
                events.append(ReminderDue(
                    at=now,
                    sitting_seconds=self.sitting_seconds,
                    due_sitting_seconds=p.sitting,
                    deferred=True,
                    deferred_seconds=max(0.0, now - p.at),
                    game=p.game,
                    match_seconds=p.match_seconds,
                    reason="max_defer" if over else "deferred",
                ))
                self._after_fire(now)
            elif due:
                p.sitting = max(p.sitting, self.sitting_seconds)
            return events

        if self.awaiting_stand:
            return events

        # 2) 到点
        if not self.awaiting_ack and self.sitting_seconds >= self.threshold:
            if defer:
                self.pending = _Pending(
                    at=now,
                    sitting=self.threshold,
                    deliver_at=now + self.cfg.post_game_delay,
                    game=self.tracker.current_game_name(),
                    match_seconds=self.tracker.current_match_seconds(),
                )
                self.deferred_count += 1
                self.defer_seconds = 0.0
            else:
                events.append(ReminderDue(
                    at=now,
                    sitting_seconds=self.sitting_seconds,
                    due_sitting_seconds=self.threshold,
                    reason="due",
                ))
                self._after_fire(now)
            return events

        # 3) 手动 snooze 的兜底
        if self.awaiting_ack and self.renag_at is not None and now >= self.renag_at and not defer:
            self.renag_at = now + self.cfg.renag_min * 60.0
            events.append(ReminderDue(
                at=now, sitting_seconds=self.sitting_seconds,
                due_sitting_seconds=self.threshold, reason="renag",
            ))
            self.last_reminder_at = now
        return events

    def _after_fire(self, now: float) -> None:
        self.awaiting_ack = True
        self.last_reminder_at = now
        self.reminders_fired += 1
        self.renag_at = None
        self.threshold = self.sitting_seconds + self.cfg.reminder_interval_min * 60.0
        # 进入「起身观察窗口」：只认键鼠有没有停下来，不要求按任何键
        if self.cfg.stand_up_window > 0:
            self.awaiting_stand = True
            self.stand_from = now
            self.stand_deadline = now + self.cfg.stand_up_window

    def resolve_checkin(self, still_here: bool) -> float:
        """回应「还在吗」。

        still_here=True：人一直在，查岗清零、从头计时；
        False：没回应 / 不在，算休息，十分钟后还可以再问一次（第二次之后不再问）。
        """
        self.awaiting_checkin = False
        if not still_here:
            self._start_rest(self.now)
            return 0.0
        self.checkin_count = 0
        self.checkin_next_at = 0.0
        self._reset_sitting(self.now)
        return 0.0

    def _reset_sitting(self, now: float) -> None:
        self.sitting_seconds = 0.0
        self.sitting_start = now
        self.threshold = self.cfg.reminder_interval_min * 60.0
        self.awaiting_ack = False
        self.awaiting_stand = False
        self.renag_at = None
        self.pending = None
        self.defer_seconds = 0.0

    def _track_activity(self, w: World, dt: float) -> list:
        events: list = []
        if self.away:
            key = ("away", "")
            cat, exe, title = "away", "", ""
        else:
            fg = w.foreground
            exe = fg.exe if fg else ""
            title = fg.title if fg else ""
            rule = self.db.rule(exe) if exe else None
            if rule is None and exe == "" and fg is not None:
                rule = self.db.rule_by_title(title)
            if rule is not None and self._in_game_session(rule.exe):
                cat = "game"
            else:
                cat = classify(exe, title)
            key = (cat, exe)
        if key != self.activity.key:
            self.activity = Activity(category=cat, exe=exe, title=title,
                                     since=self.now, key=key)
            events.append(ActivityChanged(
                at=self.now, category=cat, exe=exe,
                title=title if self.cfg.store_titles else "",
            ))
        else:
            self.activity.title = title

        # 离开/暂停/认不出来的空窗口不写进统计
        if dt > 0 and not (cat in ("away", "paused") or (cat == "other" and not exe)):
            acc_key = (cat, exe or "")
            self.acc[acc_key] = self.acc.get(acc_key, 0.0) + dt
        return events

    def _in_game_session(self, exe: str) -> bool:
        for name, t in self.tracker.tracks.items():
            if name == exe and t.state in ("match", "bg"):
                return True
        return False

    def _day_rollover(self) -> None:
        day = self.day_fn()
        if day != self.day:
            self.day = day
            self.match_count_today = 0
            self.match_seconds_today = 0.0
            self.reminders_fired = 0
            self.deferred_count = 0
            self.stand_up_count = 0
            self.today_dismissed = self.cfg.today_dismissed == day
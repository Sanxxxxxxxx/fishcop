"""游戏识别与「开局 / 单局结束」状态机。

设计原则（也是不触发反作弊的核心）：
  只通过 Windows 公开 API 观察「窗口是否全屏、光标是否隐藏、进程有没有在跑、
  CPU 占用」这些外部迹象，绝不注入、不读游戏内存、不挂钩子、不画覆盖层。
  有官方本地接口的游戏（如英雄联盟 Live Client Data API）优先用官方接口。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .config import Config, GameRuleCfg
from .events import MatchEnd, MatchStart
from .world import LolSnapshot, World

IDLE = "idle"
MATCH = "match"
BG = "bg"          # 对局进行中，但窗口不在前台（切出去了）

STATE_LABELS = {IDLE: "未开始", MATCH: "对局中", BG: "对局中(后台)"}


@dataclass
class GameRule:
    exe: str = ""
    name: str = ""
    mode: str = "auto"          # auto | presence | hints
    detector: str = ""          # lol | ""
    hints_start: list[str] = field(default_factory=list)
    hints_end: list[str] = field(default_factory=list)
    title_contains: list[str] = field(default_factory=list)
    min_match_seconds: float | None = None
    cursor_in_game: bool = False    # 对局中光标也会露出来（买装备 / 打字）
    note: str = ""

    @property
    def label(self) -> str:
        return self.name or self.exe or "游戏"


class GameDB:
    """内置游戏库 + 用户自定义规则（用户覆盖内置）。"""

    def __init__(self) -> None:
        self.by_exe: dict[str, GameRule] = {}
        self.by_title: list[GameRule] = []

    def load_file(self, path: Path) -> None:
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        for item in data.get("games", []):
            if not isinstance(item, dict):
                continue
            if item.get("enabled", True) is False:
                continue
            rule = GameRule(
                exe=str(item.get("exe", "")).lower(),
                name=str(item.get("name", "")),
                mode=str(item.get("mode", "auto")),
                detector=str(item.get("detector", "")),
                hints_start=[str(x) for x in item.get("hints_start", [])],
                hints_end=[str(x) for x in item.get("hints_end", [])],
                title_contains=[str(x) for x in item.get("title_contains", [])],
                min_match_seconds=item.get("min_match_seconds"),
                cursor_in_game=bool(item.get("cursor_in_game", False)),
                note=str(item.get("note", "")),
            )
            self.add(rule)

    def add(self, rule: GameRule) -> None:
        if rule.exe:
            self.by_exe[rule.exe] = rule
        if rule.title_contains:
            self.by_title.append(rule)

    def apply_custom(self, rules: list[GameRuleCfg]) -> None:
        for c in rules:
            if not c.enabled:
                continue
            self.add(GameRule(
                exe=c.exe.lower(),
                name=c.name or c.exe,
                mode=c.mode or "auto",
                hints_start=list(c.hints_start),
                hints_end=list(c.hints_end),
                title_contains=list(c.title_contains),
                min_match_seconds=c.min_match_seconds,
                note="用户自定义",
            ))

    def rule(self, exe: str) -> GameRule | None:
        return self.by_exe.get((exe or "").lower())

    def rule_by_title(self, title: str) -> GameRule | None:
        low = (title or "").lower()
        if not low:
            return None
        for rule in self.by_title:
            if any(t.lower() in low for t in rule.title_contains):
                return rule
        return None

    def is_game(self, exe: str) -> bool:
        return (exe or "").lower() in self.by_exe


@dataclass
class MatchInfo:
    game: str
    exe: str
    state: str
    seconds: float = 0.0
    detail: str = ""
    since: float = 0.0

    @property
    def label(self) -> str:
        return STATE_LABELS.get(self.state, self.state)


@dataclass
class _Sig:
    in_match: bool = False
    exit_hint: bool = False
    definitive: bool = False
    detail: str = ""
    score: float = 0.0


@dataclass
class _Track:
    rule: GameRule
    state: str = IDLE
    start_t: float = 0.0
    enter_since: float | None = None
    exit_since: float | None = None
    bg_since: float | None = None
    detail: str = ""
    started: bool = False
    _now: float = 0.0


class GameTracker:
    def __init__(self, cfg: Config, db: GameDB):
        self.cfg = cfg
        self.db = db
        self.tracks: dict[str, _Track] = {}
        self.active_exe: str = ""
        self.now: float = 0.0

    # ---------------- 对外 ----------------
    @property
    def in_match(self) -> bool:
        return any(t.state in (MATCH, BG) for t in self.tracks.values())

    @property
    def defer_active(self) -> bool:
        for t in self.tracks.values():
            if t.state == MATCH:
                return True
            if t.state == BG:
                grace = self.cfg.bg_match_grace
                if t.bg_since is not None and (self.now - t.bg_since) < grace:
                    return True
        return False

    def match_info(self, now: float) -> MatchInfo | None:
        best: _Track | None = None
        for t in self.tracks.values():
            if t.state in (MATCH, BG):
                best = t
                break
        if best is None:
            # 没有对局时告诉 UI 正在跑哪个游戏
            for exe, t in self.tracks.items():
                if exe and t.rule:
                    best = t
                    break
        if best is None:
            return None
        seconds = (best._now - best.start_t) if best.state in (MATCH, BG) else 0.0
        return MatchInfo(
            game=best.rule.label,
            exe=best.rule.exe,
            state=best.state,
            seconds=max(0.0, seconds),
            detail=best.detail,
            since=best.start_t,
        )

    def reset(self) -> None:
        self.tracks.clear()
        self.active_exe = ""

    @property
    def lobby_active(self) -> bool:
        """有游戏在跑但不在对局里（大厅/菜单）。"""
        return any(t.state == IDLE for t in self.tracks.values())

    def current_game_name(self) -> str:
        for t in self.tracks.values():
            if t.state in (MATCH, BG):
                return t.rule.label
        return ""

    def current_match_seconds(self) -> float:
        for t in self.tracks.values():
            if t.state in (MATCH, BG):
                return max(0.0, self.now - t.start_t)
        return 0.0

    # ---------------- 每拍 ----------------
    def update(self, w: World) -> list[MatchEvent]:
        events: list[MatchEvent] = []
        running: dict[str, tuple[GameRule, object]] = {}
        self.now = w.t

        for win in w.windows:
            exe = (win.exe or "").lower()
            rule = self.db.rule(exe) if exe else None
            if rule is None and not exe:
                rule = self.db.rule_by_title(win.title)
            if rule is None:
                continue
            if rule.exe in self.cfg.paused_games:
                continue
            prev = running.get(rule.exe)
            if prev is None or win.foreground:
                running[rule.exe] = (rule, win)

        # 进程/窗口消失 = 对局结束（最强的结束信号）
        for exe in list(self.tracks):
            if exe not in running:
                track = self.tracks.pop(exe)
                if track.state in (MATCH, BG):
                    events.append(self._end(track, w.t, reason="closed"))
                if self.active_exe == exe:
                    self.active_exe = ""

        for exe, (rule, win) in running.items():
            track = self.tracks.get(exe)
            if track is None:
                track = _Track(rule=rule, _now=w.t)
                self.tracks[exe] = track
            track._now = w.t
            track.rule = rule
            sig = self._evaluate(w, win, track)
            if sig.detail:
                track.detail = sig.detail

            if track.state == IDLE:
                if sig.in_match:
                    if track.enter_since is None:
                        track.enter_since = w.t
                    need = 0.0 if sig.definitive else self.cfg.match_enter_confirm
                    if w.t - track.enter_since >= need or sig.definitive:
                        track.state = MATCH if getattr(win, "foreground", False) else BG
                        track.start_t = track.enter_since if not sig.definitive else w.t
                        track.started = True
                        track.exit_since = None
                        track.bg_since = None if getattr(win, "foreground", False) else w.t
                        self.active_exe = exe
                        events.append(MatchStart(at=w.t, game=rule.label, detail=track.detail))
                else:
                    track.enter_since = None
            else:
                # 对局中：超过单局最长时长就认为识别卡住了（比如大厅长得像对局）
                limit = self.cfg.max_match_minutes * 60.0
                if limit > 0 and (w.t - track.start_t) > limit:
                    events.append(self._end(track, w.t, reason="timeout"))
                    track.state = IDLE
                    track.started = False
                    track.started = False
                    continue
                if sig.in_match or not sig.exit_hint:
                    track.exit_since = None
                else:
                    if track.exit_since is None:
                        track.exit_since = w.t
                    if w.t - track.exit_since >= self._exit_need(track, win, sig):
                        events.append(self._end(track, w.t, reason="signal"))
                        track.state = IDLE
                        track.started = False
                        continue
                # 前台/后台切换
                if getattr(win, "foreground", False):
                    track.state = MATCH
                    track.bg_since = None
                else:
                    if track.state == MATCH:
                        track.state = BG
                        track.bg_since = w.t
                if track.state == MATCH and self.active_exe != exe:
                    self.active_exe = exe

        return events

    def _exit_need(self, track: _Track, win, sig: _Sig) -> float:
        if not getattr(win, "foreground", False) and not sig.definitive:
            return self.cfg.match_exit_confirm * 2
        return self.cfg.match_exit_confirm

    def _end(self, track: _Track, now: float, reason: str = "") -> MatchEnd:
        seconds = max(0.0, now - track.start_t) if track.started else 0.0
        minimum = track.rule.min_match_seconds
        if minimum is None:
            minimum = self.cfg.min_match_seconds
        counted = seconds >= float(minimum)
        return MatchEnd(
            at=now,
            game=track.rule.label,
            seconds=seconds,
            counted=counted,
        )

    # ---------------- 打分 ----------------
    def _evaluate(self, w: World, win, track: _Track) -> _Sig:
        rule = track.rule
        exe = rule.exe
        lol: LolSnapshot | None = w.lol

        # 官方本地接口（英雄联盟）：最精确
        if lol is not None and rule.detector == "lol":
            if lol.in_game:
                detail = " · ".join(x for x in [
                    lol.mode, lol.champion, lol.player,
                ] if x)
                return _Sig(in_match=True, definitive=True, detail=detail)
            # 接口不可用（还没进对局 / 已结束 / 被关掉）：交由「进程是否存在」判断，
            # 不能用接口失败来结束对局，否则会被误判。

        # 屏幕指纹（给无畏契约/三角洲这类分不清大厅与对局的游戏）
        scr = w.screen
        if scr is not None and scr.exe == exe and scr.label:
            if scr.label == "match":
                return _Sig(in_match=True, detail="屏幕特征 · 对局中", score=1.0)
            if track.state in (MATCH, BG):
                return _Sig(in_match=False, exit_hint=True, detail="屏幕特征 · 大厅")

        if rule.mode == "presence":
            # 例如「League of Legends.exe」只在对局中存在
            return _Sig(in_match=True, definitive=True, score=1.0)

        title = (win.title or "")
        low = title.lower()
        hit_end = any(h.lower() in low for h in rule.hints_end) if rule.hints_end else False
        hit_start = any(h.lower() in low for h in rule.hints_start) if rule.hints_start else False

        if hit_end:
            return _Sig(in_match=False, exit_hint=True, detail=title[:48])

        if rule.mode == "hints":
            if hit_start:
                return _Sig(in_match=True, detail=title[:48], score=1.0)
            if track.state in (MATCH, BG):
                return _Sig(in_match=False, exit_hint=True)
            return _Sig()

        fg = bool(getattr(win, "foreground", False))

        score = 0.0
        if fg:
            # 全屏本身分不高（大厅也全屏），光标藏没藏才是关键
            if getattr(win, "fullscreen", False) or getattr(win, "geom_missing", False):
                score += 0.25
            cpu = float(w.cpu.get(exe, 0.0) or 0.0)
            if getattr(win, "cursor_hidden", False):
                score += 0.55
            elif rule.cursor_in_game and cpu >= 200.0:
                # 对局中也会出现光标（买装备、打字），但游戏还在满负荷跑
                score += 0.20
            else:
                score -= 0.10          # 光标露出来 = 大概率在菜单
            if cpu >= 25.0:
                score += 0.10
            elif cpu >= 8.0:
                score += 0.05
            if w.d3d_fullscreen:
                score += 0.08
        else:
            score -= 0.30
        if hit_start:
            score += 0.40

        in_match = score >= self.cfg.match_enter_score
        if not fg and track.state in (MATCH, BG):
            # 切出去不算结束：保留对局状态，等游戏进程自己退或标题给出结束信号
            in_match = True
            score = max(score, self.cfg.match_enter_score)

        return _Sig(
            in_match=in_match,
            exit_hint=score <= self.cfg.match_exit_score,
            detail=title[:48],
            score=score,
        )


MatchEvent = MatchStart | MatchEnd
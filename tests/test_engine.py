"""核心引擎的场景测试：对局中不提醒、局末补发、离开重置、休眠重置。

运行：python -m unittest discover -s tests -v
"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sitguard.config import Config
from sitguard.engine import Engine
from sitguard.events import (
    BreakDetected, CheckIn, MatchEnd, MatchStart, ReminderDue, RestEnded,
    StillSitting, StoodUp,
)
from sitguard.games import GameDB, GameRule
from sitguard.world import LolSnapshot, WindowInfo, World

ROOT = Path(__file__).resolve().parent.parent


def make_db() -> GameDB:
    db = GameDB()
    db.load_file(ROOT / "games.json")
    # 测试用假游戏
    db.add(GameRule(exe="game.exe", name="游戏", mode="auto", min_match_seconds=10))
    return db


def make_cfg(**kw) -> Config:
    base = dict(
        reminder_interval_min=1,
        snooze_min=5,
        renag_min=0,
        idle_away_seconds=30,
        break_reset_seconds=120,
        match_enter_confirm=5,
        match_exit_confirm=5,
        min_match_seconds=10,
        post_game_delay=2,
        bg_match_grace=60,
        poll_seconds=1,
        stand_up_idle=8,
        stand_up_window=40,
    )
    base.update(kw)
    return Config(**base).normalized()


class Sim:
    def __init__(self, cfg: Config | None = None):
        self.cfg = cfg or make_cfg()
        self.db = make_db()
        self.engine = Engine(self.cfg, self.db, wall_fn=lambda: 1_700_000_000.0)
        self.t = 0.0
        self.events: list = []
        self.tick(dt=0.0)  # 预热：第一拍只建立基线

    def tick(self, dt=1.0, exe="code.exe", title="engine.py", idle=0.0,
             fullscreen=False, cursor_hidden=False, cpu=0.0, d3d=False,
             lol=None, windows=None):
        self.t += dt
        if windows is None:
            windows = (WindowInfo(
                hwnd=1, pid=100, exe=exe, title=title, fullscreen=fullscreen,
                foreground=True, cursor_hidden=cursor_hidden,
            ),)
        world = World(
            t=self.t, idle_seconds=idle, windows=tuple(windows),
            cpu={exe: cpu} if exe else {}, d3d_fullscreen=d3d, lol=lol,
        )
        out = self.engine.tick(world)
        self.events.extend(out)
        return out

    def run(self, seconds, **kw):
        out = []
        for _ in range(int(seconds)):
            out.extend(self.tick(1.0, **kw))
        return out

    def kinds(self):
        return [e.kind for e in self.events]

    def game(self, dt=1.0, **kw):
        params = dict(exe="game.exe", title="Some Game", fullscreen=True,
                      cursor_hidden=True, cpu=40.0, d3d=True)
        params.update(kw)
        return self.tick(dt=dt, **params)


class ReminderTests(unittest.TestCase):
    def test_basic_periodic_reminder(self):
        sim = Sim()
        sim.run(59)
        self.assertNotIn("reminder", sim.kinds())
        out = sim.tick(1.0)
        self.assertTrue(any(isinstance(e, ReminderDue) for e in out))
        due = [e for e in out if isinstance(e, ReminderDue)][0]
        self.assertEqual(due.reason, "due")
        self.assertFalse(due.deferred)

    def test_acknowledge_resets(self):
        sim = Sim()
        sim.run(61)
        self.assertIn("reminder", sim.kinds())
        sim.engine.acknowledge()
        sim.run(30)
        self.assertEqual(sum(1 for e in sim.events if isinstance(e, ReminderDue)), 1)
        sim.run(31)
        self.assertEqual(sum(1 for e in sim.events if isinstance(e, ReminderDue)), 2)

    def test_snooze(self):
        sim = Sim()
        sim.run(61)
        sim.engine.snooze()
        sim.run(60 * 5 - 5)
        self.assertEqual(sum(1 for e in sim.events if isinstance(e, ReminderDue)), 1)
        sim.run(10)
        self.assertEqual(sum(1 for e in sim.events if isinstance(e, ReminderDue)), 2)

    def test_pause(self):
        sim = Sim()
        sim.engine.pause(10)
        out = sim.run(120)
        self.assertFalse(any(isinstance(e, ReminderDue) for e in out))
        sim.engine.resume()
        sim.run(61)
        self.assertTrue(any(isinstance(e, ReminderDue) for e in sim.events))

    def test_away_resets_sitting(self):
        sim = Sim(cfg=make_cfg(reminder_interval_min=5))
        sim.run(90)
        before = sum(1 for e in sim.events if isinstance(e, ReminderDue))
        out = sim.tick(idle=130.0)
        self.assertTrue(any(isinstance(e, BreakDetected) for e in out))
        self.assertLess(sim.engine.sitting_seconds, 5)
        sim.run(20)
        after = sum(1 for e in sim.events if isinstance(e, ReminderDue))
        self.assertEqual(before, after)

    def test_sleep_gap_resets(self):
        sim = Sim()
        sim.run(90)
        out = sim.tick(dt=300.0)
        self.assertTrue(any(isinstance(e, BreakDetected) for e in out))
        self.assertLess(sim.engine.sitting_seconds, 5)


class StandUpTests(unittest.TestCase):
    def test_no_keypress_needed(self):
        sim = Sim()
        sim.run(61)
        self.assertTrue(any(isinstance(e, ReminderDue) for e in sim.events))
        self.assertTrue(sim.engine.awaiting_stand)
        # 提醒后只是停下不再敲键盘 —— 不点任何按钮
        out = sim.tick(idle=9.0)
        self.assertTrue(any(isinstance(e, StoodUp) for e in out))
        self.assertLess(sim.engine.sitting_seconds, 3)
        self.assertFalse(sim.engine.awaiting_stand)

    def test_still_sitting_re_reminds_in_5min(self):
        sim = Sim()
        sim.run(61)
        # 一直在打字，观察窗口结束后判定没起身
        out = sim.run(50)
        self.assertTrue(any(isinstance(e, StillSitting) for e in out))
        self.assertFalse(sim.engine.awaiting_stand)
        # 5 分钟后应该再喊一次
        out = sim.run(60 * 5)
        self.assertTrue(any(isinstance(e, ReminderDue) for e in out))

    def test_stand_up_not_triggered_inside_match(self):
        sim = Sim()
        sim.run(6, exe="game.exe", title="Game", fullscreen=True,
                cursor_hidden=True, cpu=40.0, d3d=True)
        sim.run(80, exe="game.exe", title="Game", fullscreen=True,
                cursor_hidden=True, cpu=40.0, d3d=True)
        self.assertIsNotNone(sim.engine.pending)
        # 对局中就算长时间没输入也不算「起身」
        self.assertFalse(any(isinstance(e, StoodUp) for e in sim.events))

    def test_snooze_stops_stand_watch(self):
        sim = Sim()
        sim.run(61)
        sim.engine.snooze()
        sim.run(30, idle=0.0)
        self.assertFalse(any(isinstance(e, StoodUp) for e in sim.events))
        self.assertFalse(sim.engine.awaiting_stand)


class GameTests(unittest.TestCase):
    def test_match_defer_then_fire_at_match_end(self):
        sim = Sim()
        # 先玩 30 秒
        sim.run(30)
        # 开局：全屏 + 光标隐藏 + 高 CPU
        out = sim.run(6, exe="game.exe", title="Game", fullscreen=True,
                      cursor_hidden=True, cpu=40.0, d3d=True)
        self.assertTrue(any(isinstance(e, MatchStart) for e in out))
        # 对局中到点：不弹，压住
        out = sim.run(40, exe="game.exe", title="Game", fullscreen=True,
                      cursor_hidden=True, cpu=40.0, d3d=True)
        self.assertFalse(any(isinstance(e, ReminderDue) for e in out))
        self.assertIsNotNone(sim.engine.pending)
        # 单局结束：回到桌面
        out = sim.tick(exe="code.exe", title="main.py")
        self.assertTrue(any(isinstance(e, MatchEnd) for e in out))
        self.assertFalse(any(isinstance(e, ReminderDue) for e in out))
        # 局末延迟后补发
        out = sim.run(3, exe="code.exe", title="main.py")
        due = [e for e in out if isinstance(e, ReminderDue)]
        self.assertEqual(len(due), 1)
        self.assertTrue(due[0].deferred)
        self.assertEqual(due[0].game, "游戏")
        self.assertGreater(due[0].match_seconds, 30)

    def test_no_reminder_inside_match(self):
        sim = Sim()
        # 开局后连续玩 5 分钟，期间绝不能弹提醒
        sim.run(6, exe="game.exe", title="Game", fullscreen=True,
                cursor_hidden=True, cpu=40.0, d3d=True)
        out = sim.run(300, exe="game.exe", title="Game", fullscreen=True,
                      cursor_hidden=True, cpu=40.0, d3d=True)
        self.assertFalse(any(isinstance(e, ReminderDue) for e in out))
        self.assertEqual(sim.engine.deferred_count, 1)

    def test_alt_tab_keeps_match(self):
        sim = Sim()
        sim.run(6, exe="game.exe", title="Game", fullscreen=True,
                cursor_hidden=True, cpu=40.0, d3d=True)

        def both(fg):
            return (
                WindowInfo(hwnd=1, pid=1, exe=fg, title=fg, foreground=True),
                WindowInfo(hwnd=2, pid=2, exe="game.exe", title="Game",
                           fullscreen=True, cursor_hidden=True,
                           foreground=(fg == "game.exe")),
            )

        # 切出去看网页：游戏窗口还在，只是不在前台
        out = sim.run(10, exe="chrome.exe", windows=both("chrome.exe"))
        self.assertFalse(any(isinstance(e, MatchEnd) for e in out))
        # 切回来
        out = sim.tick(exe="game.exe", windows=both("game.exe"), cpu=40.0, d3d=True)
        self.assertFalse(any(isinstance(e, MatchEnd) for e in out))
        self.assertTrue(sim.engine.tracker.in_match)

    def test_alt_tab_beyond_grace_allows_reminder(self):
        sim = Sim(cfg=make_cfg(bg_match_grace=20))
        sim.run(6, exe="game.exe", title="Game", fullscreen=True,
                cursor_hidden=True, cpu=40.0, d3d=True)
        sim.run(60, exe="game.exe", title="Game", fullscreen=True,
                cursor_hidden=True, cpu=40.0, d3d=True)
        self.assertIsNotNone(sim.engine.pending)
        # 切出去很久：宽限期过后允许补发
        out = sim.run(40, exe="chrome.exe", title="docs", fullscreen=False)
        self.assertTrue(any(isinstance(e, ReminderDue) for e in out))

    def test_lobby_does_not_defer_by_default(self):
        sim = Sim()
        # 游戏开着但不在对局（窗口化、低 CPU）
        out = sim.run(70, exe="game.exe", title="Game Lobby", fullscreen=False, cpu=2.0)
        self.assertTrue(any(isinstance(e, ReminderDue) for e in out))

    def test_valorant_rect_missing_but_cursor_hidden(self):
        sim = Sim()
        sim.run(10)
        win = WindowInfo(hwnd=9, pid=9, exe="valorant-win64-shipping.exe",
                         title="VALORANT", fullscreen=False, geom_missing=True,
                         foreground=True, cursor_hidden=True)
        out = sim.run(8, windows=(win,), exe="valorant-win64-shipping.exe", cpu=600.0,
                      d3d=True)
        self.assertTrue(any(isinstance(e, MatchStart) for e in out))
        self.assertTrue(sim.engine.tracker.in_match)

    def test_valorant_lobby_with_cursor_visible(self):
        sim = Sim()
        win_match = WindowInfo(hwnd=9, pid=9, exe="valorant-win64-shipping.exe",
                               title="VALORANT", geom_missing=True, foreground=True,
                               cursor_hidden=True)
        sim.run(10, windows=(win_match,), exe="valorant-win64-shipping.exe", cpu=600.0)
        self.assertTrue(sim.engine.tracker.in_match)
        # 回到大厅：光标露出来、CPU 掉下来
        win_lobby = WindowInfo(hwnd=9, pid=9, exe="valorant-win64-shipping.exe",
                               title="VALORANT", geom_missing=True, foreground=True,
                               cursor_hidden=False)
        out = sim.run(30, windows=(win_lobby,), exe="valorant-win64-shipping.exe", cpu=5.0)
        self.assertTrue(any(isinstance(e, MatchEnd) for e in out))
        self.assertFalse(sim.engine.tracker.in_match)

    def test_valorant_buy_menu_cursor_visible_keeps_match(self):
        """对局中买装备 / 打字时出现光标，但 CPU 还在高位：不能算对局结束。"""
        sim = Sim()
        win_match = WindowInfo(hwnd=9, pid=9, exe="valorant-win64-shipping.exe",
                               title="VALORANT", geom_missing=True, foreground=True,
                               cursor_hidden=True)
        sim.run(10, windows=(win_match,), exe="valorant-win64-shipping.exe", cpu=600.0, d3d=True)
        self.assertTrue(sim.engine.tracker.in_match)
        win_buy = WindowInfo(hwnd=9, pid=9, exe="valorant-win64-shipping.exe",
                             title="VALORANT", geom_missing=True, foreground=True,
                             cursor_hidden=False)
        out = sim.run(40, windows=(win_buy,), exe="valorant-win64-shipping.exe", cpu=600.0, d3d=True)
        self.assertFalse(any(isinstance(e, MatchEnd) for e in out))
        self.assertTrue(sim.engine.tracker.in_match)

    def test_valorant_lobby_cursor_visible_cpu_115_exits(self):
        """真回到大厅：光标可见 + CPU 只有 ~115% → 判定局末。"""
        sim = Sim()
        win_match = WindowInfo(hwnd=9, pid=9, exe="valorant-win64-shipping.exe",
                               title="VALORANT", geom_missing=True, foreground=True,
                               cursor_hidden=True)
        sim.run(10, windows=(win_match,), exe="valorant-win64-shipping.exe", cpu=600.0, d3d=True)
        self.assertTrue(sim.engine.tracker.in_match)
        win_lobby = WindowInfo(hwnd=9, pid=9, exe="valorant-win64-shipping.exe",
                               title="VALORANT", geom_missing=True, foreground=True,
                               cursor_hidden=False)
        out = sim.run(30, windows=(win_lobby,), exe="valorant-win64-shipping.exe", cpu=115.0, d3d=True)
        self.assertTrue(any(isinstance(e, MatchEnd) for e in out))
        self.assertFalse(sim.engine.tracker.in_match)

    def test_counter_survives_restart(self):
        """杀掉进程再启动，这一轮的久坐时长要能接上。"""
        sim = Sim()
        sim.run(20 * 60)
        snap = sim.engine.save_state()
        self.assertGreater(snap["sitting"], 600)
        fresh = Sim()
        self.assertTrue(fresh.engine.restore_state(snap))
        self.assertGreater(fresh.engine.sitting_seconds, 600)

    def test_stale_counter_not_resumed(self):
        """隔了很久（关机/隔夜）就不接了。"""
        sim = Sim()
        sim.run(20 * 60)
        snap = sim.engine.save_state()
        snap["wall"] -= 3600
        fresh = Sim()
        self.assertFalse(fresh.engine.restore_state(snap))
        self.assertEqual(fresh.engine.sitting_seconds, 0.0)

    def test_rest_timer_stops_sitting_and_resumes_on_input(self):
        """提醒后离开键盘：久坐停、休息开始；回来有输入：休息结束、久坐归零。"""
        sim = Sim()
        sim.cfg.reminder_interval_min = 20
        sim.cfg.min_rest_seconds = 30
        sim.engine.cfg.reminder_interval_min = 20
        sim.engine.cfg.min_rest_seconds = 30
        sim.engine.threshold = 20 * 60.0
        # 坐到到点提醒
        out = sim.run(20 * 60 + 5)
        self.assertTrue(any(isinstance(e, ReminderDue) for e in out))
        # 离开键盘 20 秒
        sim.run(30, idle=20.0)
        self.assertTrue(sim.engine.resting)
        self.assertLess(sim.engine.sitting_seconds, 2.0)
        # 休息 6 分钟
        sim.run(6 * 60, idle=120.0)
        self.assertGreater(sim.engine.rest_seconds, 300)
        self.assertLess(sim.engine.sitting_seconds, 2.0)
        # 回来
        out = sim.run(5, idle=0.5)
        self.assertTrue(any(isinstance(e, RestEnded) for e in out))
        self.assertFalse(sim.engine.resting)
        self.assertGreater(sim.engine.rest_seconds_today, 300)

    def test_checkin_when_idle_without_reminder(self):
        """没有提醒、只是长时间没操作，也要问一句「还在吗」。"""
        sim = Sim()
        sim.engine.cfg.checkin_min = 10
        sim.engine.cfg.checkin_enabled = True
        sim.run(60)
        out = sim.run(11 * 60, idle=650.0)
        self.assertTrue(any(isinstance(e, CheckIn) for e in out))
        self.assertTrue(sim.engine.awaiting_checkin)
        sim.engine.resolve_checkin(True)
        self.assertFalse(sim.engine.awaiting_checkin)

    def test_checkin_asks_twice_then_stops(self):
        """离开期间最多问两次：第一次 + 10 分钟后一次，之后不再打扰；回来才重置。"""
        sim = Sim()
        sim.engine.cfg.checkin_min = 10
        sim.engine.cfg.checkin_repeat_min = 10
        sim.run(60)
        asks = []
        for _ in range(60 * 60):          # 一小时没人
            out = sim.tick(1.0, idle=3000.0)
            for e in out:
                if isinstance(e, CheckIn):
                    asks.append((round(sim.t, 0), e.attempt))
            if sim.engine.awaiting_checkin:
                sim.engine.resolve_checkin(False)      # 超时没人理
        self.assertEqual([a[1] for a in asks], [1, 2])
        # 第二次在第一次之后约 10 分钟
        self.assertGreaterEqual((asks[1][0] - asks[0][0]) / 60.0, 9.5)
        # 回来有输入 → 重新计数
        sim.tick(1.0, idle=0.0)
        self.assertEqual(sim.engine.checkin_count, 0)

    def test_checkin_off_when_zero(self):
        sim = Sim()
        sim.engine.cfg.checkin_min = 0
        sim.run(60)
        out = sim.run(20 * 60, idle=1300.0)
        self.assertFalse(any(isinstance(e, CheckIn) for e in out))

    def test_lol_presence_mode(self):
        sim = Sim()
        sim.run(10)
        win = WindowInfo(hwnd=7, pid=9, exe="league of legends.exe",
                         title="League of Legends (TM) Client", fullscreen=True,
                         foreground=True)
        out = sim.tick(windows=(win,), exe="league of legends.exe", cpu=30.0)
        self.assertTrue(any(isinstance(e, MatchStart) for e in out))
        self.assertTrue(sim.engine.tracker.in_match)
        # 官方 API 提供细节
        lol = LolSnapshot(in_game=True, game_time=600, mode="CLASSIC",
                          champion="Yasuo", player="tester")
        sim.tick(windows=(win,), exe="league of legends.exe", cpu=30.0, lol=lol)
        info = sim.engine.tracker.match_info(sim.t)
        self.assertIn("Yasuo", info.detail)
        # 对局进程消失 = 单局结束
        out = sim.tick(exe="code.exe", title="main.py")
        self.assertTrue(any(isinstance(e, MatchEnd) for e in out))

    def test_presence_counts_duration(self):
        sim = Sim()
        win = WindowInfo(hwnd=7, pid=9, exe="league of legends.exe",
                         title="LoL", foreground=True)
        sim.tick(windows=(win,), exe="league of legends.exe")
        sim.run(120, windows=(win,), exe="league of legends.exe")
        out = sim.tick(exe="code.exe", title="x")
        end = [e for e in out if isinstance(e, MatchEnd)][0]
        self.assertGreaterEqual(end.seconds, 110)
        self.assertTrue(end.counted)

    def test_short_session_not_counted(self):
        sim = Sim()
        win = WindowInfo(hwnd=7, pid=9, exe="league of legends.exe",
                         title="LoL", foreground=True)
        sim.tick(windows=(win,), exe="league of legends.exe")
        out = sim.tick(dt=3, exe="code.exe", title="x")
        end = [e for e in out if isinstance(e, MatchEnd)][0]
        self.assertFalse(end.counted)

    def test_renag_suppressed_during_game(self):
        sim = Sim(cfg=make_cfg(renag_min=1))
        sim.run(61)                          # 先弹一次
        self.assertTrue(any(isinstance(e, ReminderDue) for e in sim.events))
        sim.run(6, exe="game.exe", title="Game", fullscreen=True,
                cursor_hidden=True, cpu=40.0, d3d=True)   # 开局
        out = sim.run(120, exe="game.exe", title="Game", fullscreen=True,
                      cursor_hidden=True, cpu=40.0, d3d=True)
        self.assertFalse(any(isinstance(e, ReminderDue) for e in out))


class ConfigTests(unittest.TestCase):
    def test_clamp(self):
        cfg = Config(reminder_interval_min=999, match_exit_score=0.99).normalized()
        self.assertEqual(cfg.reminder_interval_min, 180)
        self.assertLess(cfg.match_exit_score, cfg.match_enter_score)

    def test_roundtrip(self):
        cfg = Config(reminder_interval_min=30, store_titles=True)
        back = Config.from_dict(cfg.to_dict())
        self.assertEqual(back.reminder_interval_min, 30)
        self.assertTrue(back.store_titles)


if __name__ == "__main__":
    unittest.main(verbosity=2)
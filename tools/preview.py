"""开发用预览：把界面渲染成假数据，方便截图/验收（不写真实数据）。"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sitguard.app import App
from sitguard.events import ReminderDue
from sitguard.games import MatchInfo
from sitguard.util import today_key


def fake_today() -> dict:
    cats = [("coding", 7620), ("game", 5340), ("browser", 1860), ("office", 900)]
    return {
        "day": today_key(),
        "categories": cats,
        "total_seconds": sum(v for _, v in cats),
        "reminders": 3,
        "deferred": 2,
        "matches": 4,
        "match_seconds": 5340,
        "stood": 2,
    }


def state(app: App, kind: str) -> dict:
    eng = app.engine
    base = {
        "now": eng.now,
        "sitting": 47 * 60 + 183,
        "interval": 45 * 60,
        "next_due": 0.0,
        "paused": False,
        "paused_left": 0.0,
        "away": False,
        "idle": 0.0,
        "activity": eng.activity,
        "match": None,
        "defer": False,
        "pending": False,
        "stand": False,
        "stand_left": 0.0,
        "resting": False,
        "rest_seconds": 0.0,
        "toast": "",
        "today": fake_today(),
    }
    from sitguard.engine import Activity

    if kind == "game":
        base["activity"] = Activity(category="game", exe="valorant-win64-shipping.exe",
                                    title="VALORANT  ·  Ascent  ·  第 12 回合",
                                    since=eng.now - 900)
        base["match"] = MatchInfo(game="无畏契约", exe="valorant-win64-shipping.exe",
                                  state="match", seconds=754,
                                  detail="竞技模式 · 亚索 · 第 12 回合")
        base["defer"] = True
        base["pending"] = True
        base["next_due"] = 0.0
    elif kind == "stand":
        base["activity"] = Activity(category="coding", exe="code.exe",
                                    title="sitguard — engine.py — Visual Studio Code",
                                    since=eng.now - 4200)
        base["stand"] = True
        base["stand_left"] = 48
        base["sitting"] = 49 * 60
    elif kind == "rest":
        base["activity"] = Activity(category="away")
        base["resting"] = True
        base["rest_seconds"] = 6 * 60 + 42
        base["sitting"] = 0
        base["next_due"] = 45 * 60
        base["today"]["rest_seconds"] = 23 * 60
    elif kind == "away":
        base["activity"] = Activity(category="away")
        base["away"] = True
        base["idle"] = 620
        base["sitting"] = 0
        base["next_due"] = 45 * 60
    else:
        base["activity"] = Activity(
            category="coding", exe="code.exe",
            title="sitguard — engine.py — Visual Studio Code",
            since=eng.now - 3120)
        base["sitting"] = 26 * 60 + 40
        base["next_due"] = 45 * 60 - base["sitting"]
    return base


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default="game")
    ap.add_argument("--seconds", type=float, default=14)
    args = ap.parse_args()

    app = App(selftest=True)
    app.root.update_idletasks()
    app.root.update()
    if args.state == "settings":
        from sitguard.ui.settings import SettingsDialog
        app.settings_dialog = SettingsDialog(app)
        app.settings_dialog.top.lift()
        app.settings_dialog.top.attributes("-topmost", True)
        app.root.update()
    app.root.update()
    target = getattr(getattr(app, "settings_dialog", None), "top", app.root)
    info = {"scale": app.scale, "geometry": target.winfo_geometry()}
    tmp = Path(os.environ.get("TEMP", ".")) / "sitguard_rect.json"
    tmp.write_text(json.dumps(info), encoding="utf-8")
    print("scale", app.scale, "geom", app.root.winfo_geometry(), flush=True)
    if args.state != "settings":
        app.root.attributes("-topmost", True)
    app.panel.render(state(app, args.state))

    if args.state == "reminder":
        app.notifier.show(ReminderDue(
            at=0, sitting_seconds=47 * 60 + 183, due_sitting_seconds=45 * 60,
            deferred=True, deferred_seconds=320, game="英雄联盟", match_seconds=1920,
            reason="deferred"), test=False)

    app.root.after(int(args.seconds * 1000), app.quit)
    app.root.mainloop()


if __name__ == "__main__":
    main()
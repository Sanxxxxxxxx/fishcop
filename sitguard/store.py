"""本地 SQLite 记录：今天干了多久、弹了几次提醒、打了几局游戏。

默认只存「分类 + 进程名」，不存窗口标题（可在设置里打开）。
全程本地文件，不联网、不上传。
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS activity(
  day TEXT NOT NULL,
  category TEXT NOT NULL,
  exe TEXT NOT NULL,
  seconds REAL NOT NULL DEFAULT 0,
  PRIMARY KEY(day, category, exe)
);
CREATE TABLE IF NOT EXISTS reminders(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  day TEXT NOT NULL, ts REAL NOT NULL,
  sitting REAL NOT NULL DEFAULT 0,
  deferred INTEGER NOT NULL DEFAULT 0,
  deferred_seconds REAL NOT NULL DEFAULT 0,
  game TEXT NOT NULL DEFAULT '',
  acked INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS matches(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  day TEXT NOT NULL, game TEXT NOT NULL,
  start_ts REAL NOT NULL, end_ts REAL NOT NULL, seconds REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS rests(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day TEXT NOT NULL,
    ts REAL NOT NULL,
    seconds REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS stands(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  day TEXT NOT NULL, ts REAL NOT NULL, sitting REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS state(
    k TEXT PRIMARY KEY,
    v TEXT
);

CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  day TEXT NOT NULL, ts REAL NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_activity_day ON activity(day);
CREATE INDEX IF NOT EXISTS idx_matches_day ON matches(day);
"""


def day_key(ts: float | None = None) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(ts if ts is not None else time.time()))


class Store:
    def __init__(self, data_dir: Path | str):
        self.path = Path(data_dir) / "sitguard.db"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.conn = sqlite3.connect(str(self.path), check_same_thread=False)
        except sqlite3.Error as exc:
            raise RuntimeError(f"打不开数据库：{self.path}（{exc}）") from exc
        self.conn.execute("PRAGMA journal_mode=WAL")
        # 更省内存/IO：缓存降到 512KB，同步模式 NORMAL（WAL 下足够安全）
        self.conn.execute("PRAGMA cache_size=-512")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.execute("PRAGMA wal_autocheckpoint=256")
        self.conn.executescript(_SCHEMA)
        self.conn.commit()

    # ------------------------------------------------------------ 写入
    def add_activity(self, items: dict[tuple[str, str], float], day: str | None = None) -> None:
        if not items:
            return
        day = day or day_key()
        rows = [(day, cat, exe, float(sec)) for (cat, exe), sec in items.items() if sec > 0.2]
        if not rows:
            return
        try:
            self.conn.executemany(
                """INSERT INTO activity(day, category, exe, seconds) VALUES(?,?,?,?)
                   ON CONFLICT(day, category, exe) DO UPDATE SET seconds = seconds + excluded.seconds""",
                rows,
            )
            self.conn.commit()
        except sqlite3.Error:
            pass

    def add_reminder(self, sitting: float, deferred: bool = False,
                     deferred_seconds: float = 0.0, game: str = "") -> int:
        day = day_key()
        try:
            cur = self.conn.execute(
                "INSERT INTO reminders(day, ts, sitting, deferred, deferred_seconds, game) VALUES(?,?,?,?,?,?)",
                (day, time.time(), float(sitting), int(bool(deferred)),
                 float(deferred_seconds), game),
            )
            self.conn.commit()
            return int(cur.lastrowid)
        except sqlite3.Error:
            return 0

    def mark_acked(self, rid: int) -> None:
        if not rid:
            return
        try:
            self.conn.execute("UPDATE reminders SET acked=1 WHERE id=?", (rid,))
            self.conn.commit()
        except sqlite3.Error:
            pass

    def mark_all_acked(self) -> None:
        try:
            self.conn.execute("UPDATE reminders SET acked=1 WHERE acked=0")
            self.conn.commit()
        except sqlite3.Error:
            pass

    def add_match(self, game: str, start_ts: float, end_ts: float, seconds: float) -> None:
        try:
            self.conn.execute(
                "INSERT INTO matches(day, game, start_ts, end_ts, seconds) VALUES(?,?,?,?,?)",
                (day_key(end_ts), game, float(start_ts), float(end_ts), float(seconds)),
            )
            self.conn.commit()
        except sqlite3.Error:
            pass

    def add_stand(self, sitting: float) -> None:
        try:
            self.conn.execute(
                "INSERT INTO stands(day, ts, sitting) VALUES(?,?,?)",
                (day_key(), time.time(), float(sitting)),
            )
            self.conn.commit()
        except sqlite3.Error:
            pass

    def add_rest(self, seconds: float, day: str | None = None) -> None:
        if seconds <= 0:
            return
        try:
            self.conn.execute(
                "INSERT INTO rests(day, ts, seconds) VALUES(?,?,?)",
                (day or day_key(), time.time(), float(seconds)),
            )
            self.conn.commit()
        except Exception:
            pass

    def add_event(self, kind: str, payload: str = "") -> None:
        try:
            self.conn.execute(
                "INSERT INTO events(day, ts, kind, payload) VALUES(?,?,?,?)",
                (day_key(), time.time(), kind, payload),
            )
            self.conn.commit()
        except sqlite3.Error:
            pass

    # ------------------------------------------------------------ 读取
    def today(self, day: str | None = None) -> dict:
        day = day or day_key()
        out = {
            "day": day,
            "categories": [],
            "total_seconds": 0.0,
            "reminders": 0,
            "deferred": 0,
            "matches": 0,
            "match_seconds": 0.0,
            "stood": 0,
            "rest_seconds": 0.0,
        }
        try:
            rows = self.conn.execute(
                "SELECT category, SUM(seconds) s FROM activity WHERE day=? GROUP BY category ORDER BY s DESC",
                (day,),
            ).fetchall()
            out["categories"] = [(str(r[0]), float(r[1] or 0.0)) for r in rows]
            out["total_seconds"] = sum(v for _, v in out["categories"])
            r = self.conn.execute(
                "SELECT COUNT(*), SUM(deferred) FROM reminders WHERE day=?", (day,)
            ).fetchone()
            out["reminders"] = int(r[0] or 0) if r else 0
            out["deferred"] = int(r[1] or 0) if r else 0
            r = self.conn.execute(
                "SELECT COUNT(*), SUM(seconds) FROM matches WHERE day=?", (day,)
            ).fetchone()
            out["matches"] = int(r[0] or 0) if r else 0
            out["match_seconds"] = float(r[1] or 0.0) if r else 0.0
            r = self.conn.execute("SELECT SUM(seconds) FROM rests WHERE day=?", (day,)).fetchone()
            out["rest_seconds"] = float(r[0] or 0.0) if r else 0.0
            r = self.conn.execute("SELECT COUNT(*) FROM stands WHERE day=?", (day,)).fetchone()
            out["stood"] = int(r[0] or 0) if r else 0
        except sqlite3.Error:
            pass
        return out

    def recent_matches(self, limit: int = 5) -> list[tuple[str, float, float]]:
        try:
            return [
                (str(g), float(s), float(e))
                for g, s, e in self.conn.execute(
                    "SELECT game, start_ts, end_ts FROM matches ORDER BY id DESC LIMIT ?", (limit,)
                ).fetchall()
            ]
        except sqlite3.Error:
            return []

    # ------------------------------------------------------------ 维护
    def save_engine(self, payload: dict) -> None:
        """把“这一轮坐了多久”存下来，杀进程/重启后能接着算。"""
        try:
            self.conn.execute(
                "INSERT INTO state(k, v) VALUES('engine', ?) "
                "ON CONFLICT(k) DO UPDATE SET v = excluded.v",
                (json.dumps(payload, ensure_ascii=False),),
            )
            self.conn.commit()
        except Exception:
            pass

    def load_engine(self) -> dict | None:
        try:
            row = self.conn.execute(
                "SELECT v FROM state WHERE k = 'engine'"
            ).fetchone()
            return json.loads(row[0]) if row else None
        except Exception:
            return None

    def prune(self, keep_days: int = 120) -> None:
        cutoff = day_key(time.time() - keep_days * 86400)
        try:
            for table in ("activity", "reminders", "matches", "events", "stands"):
                self.conn.execute(f"DELETE FROM {table} WHERE day < ?", (cutoff,))
            self.conn.commit()
        except sqlite3.Error:
            pass

    def close(self) -> None:
        try:
            self.conn.commit()
            self.conn.close()
        except sqlite3.Error:
            pass
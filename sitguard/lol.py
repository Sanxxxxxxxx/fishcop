"""英雄联盟官方本地接口：Live Client Data API（127.0.0.1:2999）。

这是 Riot 官方给主播/小程序用的只读接口，只在「正在对局」时存在，
不接触游戏进程、不注入、不读写内存，对反作弊零影响。
拿到它就能精确知道：是否在对局、对局模式、英雄、对局时长。
"""

from __future__ import annotations

import json
import ssl
import threading
import time
import urllib.request

from .world import LolSnapshot

BASE = "https://127.0.0.1:2999/liveclientdata/allgamedata"

_CTX = ssl.create_default_context()
_CTX.check_hostname = False
_CTX.verify_mode = ssl.CERT_NONE


class LoLClient:
    def __init__(self, enabled: bool = True, interval: float = 3.0):
        self.enabled = enabled
        self.interval = interval
        self._snap = LolSnapshot()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # ---------------- 线程 ----------------
    def start(self) -> None:
        if not self.enabled or self._thread is not None:
            return
        self._thread = threading.Thread(target=self._loop, name="lol-api", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.is_set():
            snap = self.poll_once()
            with self._lock:
                self._snap = snap
            wait = self.interval if snap.in_game else self.interval * 2
            self._stop.wait(wait)

    # ---------------- 采样 ----------------
    def snapshot(self) -> LolSnapshot:
        with self._lock:
            return self._snap

    def poll_once(self) -> LolSnapshot:
        if not self.enabled:
            return LolSnapshot()
        try:
            req = urllib.request.Request(BASE, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=0.8, context=_CTX) as resp:
                raw = resp.read(512 * 1024)
            data = json.loads(raw.decode("utf-8", "replace"))
        except Exception:
            return LolSnapshot(ts=time.time())
        try:
            gd = data.get("gameData") or {}
            ap = data.get("activePlayer") or {}
            player = str(ap.get("summonerName") or ap.get("riotIdGameName") or "")
            champion = ""
            for p in data.get("allPlayers") or []:
                name = str(p.get("summonerName") or p.get("riotIdGameName") or "")
                if name and name == player:
                    champion = str(p.get("championName") or "")
                    break
            return LolSnapshot(
                in_game=bool(gd),
                game_time=float(gd.get("gameTime") or 0.0),
                mode=str(gd.get("gameMode") or ""),
                champion=champion,
                player=player,
                ts=time.time(),
            )
        except Exception:
            return LolSnapshot(ts=time.time())
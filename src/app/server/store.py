"""Promotions kept in memory for the UI and written to Delta in the background (survives app restarts)."""

from __future__ import annotations

import json
import threading
import time
import traceback

from citizenops.state import State

from . import config


class Store:
    def __init__(self):
        self.promotions: dict[str, dict] = {}
        self.lock = threading.RLock()
        self._flush_lock = threading.Lock()
        self._dirty: set[str] = set()
        self.state: State | None = None
        self.orchestrator = config.ORCHESTRATOR
        self._cache: dict[str, tuple[float, object]] = {}

    def init(self, state: State) -> None:
        self.state = state
        state.ensure()
        state.seed_rules("citizenops-app")
        self.orchestrator = state.get("orchestrator", config.ORCHESTRATOR)
        for p in state.promotions(500):
            self.promotions[p["id"]] = p
        threading.Thread(target=self._flusher, daemon=True).start()

    def save(self, p: dict, sync: bool = False) -> None:
        with self.lock:
            self.promotions[p["id"]] = p
            self._dirty.add(p["id"])
        if sync:
            self.flush()

    def flush(self) -> None:
        with self._flush_lock:
            with self.lock:
                ids, self._dirty = self._dirty, set()
                snaps = [json.loads(json.dumps(self.promotions[i], default=str)) for i in ids]
            for s in snaps:
                try:
                    self.state.save_promotion(s)
                except Exception as exc:  # noqa: BLE001
                    if "DELTA_CONCURRENT" not in str(exc):
                        traceback.print_exc()
                    with self.lock:
                        self._dirty.add(s["id"])

    def _flusher(self) -> None:
        while True:
            time.sleep(1.5)
            if self._dirty:
                self.flush()

    def get(self, pid: str) -> dict:
        return self.promotions[pid]

    def all(self) -> list[dict]:
        with self.lock:
            return sorted(self.promotions.values(), key=lambda p: p["created_at"], reverse=True)

    def cached(self, key: str, ttl: float, loader):
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
        value = loader()
        self._cache[key] = (time.time(), value)
        return value

    def forget(self, prefix: str) -> None:
        for k in [k for k in self._cache if k.startswith(prefix)]:
            self._cache.pop(k, None)


STORE = Store()

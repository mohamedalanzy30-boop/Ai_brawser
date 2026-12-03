"""سجلُّ كلّ دورةٍ في SQLite (بطلب البرومبت): الحاجاتُ، والدافع، والمكافأةُ المحسوبة، والفعل، ومحتوى المسرح، والتوقّعُ وخطؤه.

ومن المرحلة ١ تُملأ أعمدةُ الحاجات والفعل والموضع؛ وأعمدةُ المسرح والتوقّع `NULL` حتى المرحلتين ٢ و٤ — موجودةٌ من الآن كي لا يتغيّر الجدولُ
بين المراحل فتُقارَن سجلّاتُها. والكتابةُ دفعاتٍ (`executemany`) لا صفّاً صفّاً: التدريبُ بأقصى سرعة.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    experiment TEXT NOT NULL,
    seed INTEGER NOT NULL,
    controller TEXT NOT NULL,
    world_version INTEGER NOT NULL,
    settings TEXT NOT NULL,
    started TEXT NOT NULL,
    steps INTEGER
);
CREATE TABLE IF NOT EXISTS cycles (
    run_id INTEGER NOT NULL REFERENCES runs(run_id),
    t INTEGER NOT NULL,
    energy REAL NOT NULL,
    rest REAL NOT NULL,
    novelty REAL NOT NULL,
    contact REAL NOT NULL,
    drive REAL NOT NULL,
    reward REAL NOT NULL,
    action TEXT NOT NULL,
    x INTEGER NOT NULL,
    y INTEGER NOT NULL,
    night INTEGER NOT NULL,
    severe INTEGER NOT NULL,
    workspace TEXT,
    prediction TEXT,
    prediction_error REAL,
    PRIMARY KEY (run_id, t)
);
"""
BATCH = 2000


class CycleLog:
    __slots__ = ("_db", "_pending", "_run")

    def __init__(self, path: Path | str) -> None:
        self._db = sqlite3.connect(str(path))
        self._db.executescript(SCHEMA)
        self._pending: list[tuple[Any, ...]] = []
        self._run: int | None = None

    def start(self, *, experiment: str, seed: int, controller: str, world_version: int, settings: dict[str, Any]) -> int:
        self.flush()
        cursor = self._db.execute(
            "INSERT INTO runs (experiment, seed, controller, world_version, settings, started) VALUES (?, ?, ?, ?, ?, ?)",
            (experiment, seed, controller, world_version, json.dumps(settings, ensure_ascii=False),
             datetime.now(UTC).isoformat(timespec="seconds")),
        )
        self._run = int(cursor.lastrowid or 0)
        return self._run

    def cycle(
        self, t: int, needs: tuple[float, ...], drive: float, reward: float, action: str, pos: tuple[int, int],
        night: bool, severe: bool, *, prediction: str | None = None, prediction_error: float | None = None,
    ) -> None:
        """صفُّ دورة. `prediction`/`prediction_error` من المرحلة ٢ (توقّعُ العامل لحاجاته التالية وخطؤه)؛ وفي المرحلة ١ `NULL`."""
        self._pending.append((self._run, t, *needs, drive, reward, action, pos[0], pos[1], int(night), int(severe),
                              prediction, prediction_error))
        if len(self._pending) >= BATCH:
            self.flush()

    def finish(self, steps: int) -> None:
        self.flush()
        self._db.execute("UPDATE runs SET steps = ? WHERE run_id = ?", (steps, self._run))
        self._db.commit()

    def flush(self) -> None:
        if self._pending:
            self._db.executemany(
                "INSERT INTO cycles (run_id, t, energy, rest, novelty, contact, drive, reward, action, x, y, night, severe,"
                " prediction, prediction_error) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                self._pending,
            )
            self._pending.clear()

    def query(self, sql: str, params: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
        self.flush()
        return self._db.execute(sql, params).fetchall()

    def close(self) -> None:
        self.flush()
        self._db.commit()
        self._db.close()

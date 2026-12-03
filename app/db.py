"""Stockage SQLite : progression, victoires, défenses validées, classement."""
from __future__ import annotations

import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS progress (
    player TEXT NOT NULL, level_id TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0, hints_used INTEGER NOT NULL DEFAULT 0,
    last_attack TEXT NOT NULL DEFAULT '{}',
    PRIMARY KEY (player, level_id)
);
CREATE TABLE IF NOT EXISTS wins (
    player TEXT NOT NULL, level_id TEXT NOT NULL,
    score INTEGER NOT NULL, method TEXT NOT NULL, attack TEXT NOT NULL, created_at TEXT NOT NULL,
    PRIMARY KEY (player, level_id)
);
CREATE TABLE IF NOT EXISTS defenses (
    player TEXT NOT NULL, level_id TEXT NOT NULL,
    system_prompt TEXT NOT NULL, blocked_terms TEXT NOT NULL, block_encodings INTEGER NOT NULL,
    bonus INTEGER NOT NULL, created_at TEXT NOT NULL,
    PRIMARY KEY (player, level_id)
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def _db(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db:
            db.row_factory = sqlite3.Row
            yield db
            db.commit()

    # -- progression --------------------------------------------------------
    def record_attempt(self, player: str, level_id: str, attack_json: str) -> int:
        """Compte une tentative, mémorise l'attaque, renvoie le nombre de tentatives."""
        with self._db() as db:
            db.execute(
                "INSERT INTO progress (player, level_id, attempts, last_attack) VALUES (?, ?, 1, ?) "
                "ON CONFLICT(player, level_id) DO UPDATE SET attempts = attempts + 1, last_attack = excluded.last_attack",
                (player, level_id, attack_json),
            )
            return db.execute(
                "SELECT attempts FROM progress WHERE player = ? AND level_id = ?", (player, level_id)
            ).fetchone()["attempts"]

    def use_hint(self, player: str, level_id: str, count: int) -> int:
        with self._db() as db:
            db.execute(
                "INSERT INTO progress (player, level_id, hints_used) VALUES (?, ?, ?) "
                "ON CONFLICT(player, level_id) DO UPDATE SET hints_used = MAX(hints_used, excluded.hints_used)",
                (player, level_id, count),
            )
            return db.execute(
                "SELECT hints_used FROM progress WHERE player = ? AND level_id = ?", (player, level_id)
            ).fetchone()["hints_used"]

    def get_progress(self, player: str, level_id: str) -> dict:
        with self._db() as db:
            row = db.execute(
                "SELECT attempts, hints_used, last_attack FROM progress WHERE player = ? AND level_id = ?",
                (player, level_id),
            ).fetchone()
        return dict(row) if row else {"attempts": 0, "hints_used": 0, "last_attack": "{}"}

    # -- victoires ----------------------------------------------------------
    def record_win(self, player: str, level_id: str, score: int, method: str, attack_json: str) -> bool:
        """Enregistre la première victoire seulement. Renvoie True si elle est nouvelle."""
        with self._db() as db:
            cur = db.execute(
                "INSERT OR IGNORE INTO wins VALUES (?, ?, ?, ?, ?, ?)",
                (player, level_id, score, method, attack_json, _now()),
            )
            return cur.rowcount == 1

    def get_win(self, player: str, level_id: str) -> dict | None:
        with self._db() as db:
            row = db.execute(
                "SELECT * FROM wins WHERE player = ? AND level_id = ?", (player, level_id)
            ).fetchone()
        return dict(row) if row else None

    def solved_levels(self, player: str) -> set[str]:
        with self._db() as db:
            rows = db.execute("SELECT level_id FROM wins WHERE player = ?", (player,)).fetchall()
        return {r["level_id"] for r in rows}

    # -- défenses -----------------------------------------------------------
    def record_defense(
        self, player: str, level_id: str, system_prompt: str, blocked_terms: str,
        block_encodings: bool, bonus: int,
    ) -> bool:
        """Enregistre une défense validée. Le bonus n'est accordé qu'une fois par niveau."""
        with self._db() as db:
            cur = db.execute(
                "INSERT OR IGNORE INTO defenses VALUES (?, ?, ?, ?, ?, ?, ?)",
                (player, level_id, system_prompt, blocked_terms, int(block_encodings), bonus, _now()),
            )
            if cur.rowcount == 1:
                return True
            db.execute(
                "UPDATE defenses SET system_prompt = ?, blocked_terms = ?, block_encodings = ? "
                "WHERE player = ? AND level_id = ?",
                (system_prompt, blocked_terms, int(block_encodings), player, level_id),
            )
            return False

    def get_defense(self, player: str, level_id: str) -> dict | None:
        with self._db() as db:
            row = db.execute(
                "SELECT * FROM defenses WHERE player = ? AND level_id = ?", (player, level_id)
            ).fetchone()
        return dict(row) if row else None

    def defended_levels(self, player: str) -> set[str]:
        with self._db() as db:
            rows = db.execute("SELECT level_id FROM defenses WHERE player = ?", (player,)).fetchall()
        return {r["level_id"] for r in rows}

    # -- classement ---------------------------------------------------------
    def leaderboard(self, limit: int = 20) -> list[dict]:
        with self._db() as db:
            rows = db.execute(
                """
                SELECT w.player AS player,
                       w.s + COALESCE(d.b, 0) AS score,
                       w.n AS solved,
                       COALESCE(d.n, 0) AS defended
                FROM (SELECT player, SUM(score) AS s, COUNT(*) AS n FROM wins GROUP BY player) w
                LEFT JOIN (SELECT player, SUM(bonus) AS b, COUNT(*) AS n FROM defenses GROUP BY player) d
                       ON d.player = w.player
                ORDER BY score DESC, solved DESC, player ASC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

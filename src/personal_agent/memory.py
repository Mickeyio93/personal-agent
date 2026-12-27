"""Gedeeld geheugen voor alle coaches: profiel, doelen, metrics, notities en chatgeschiedenis.

Eén SQLite-bestand. Het bestand krijgt rechten 600 (alleen jij). Versleuteling at rest
komt in fase 1 van FileVault (macOS-schijfversleuteling); op de server in fase 4 van
een versleutelde schijf.
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS profile (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS goals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    area TEXT NOT NULL,
    title TEXT NOT NULL,
    target TEXT,
    deadline TEXT,
    status TEXT NOT NULL DEFAULT 'actief',
    progress TEXT,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day TEXT NOT NULL,
    name TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT,
    source TEXT NOT NULL DEFAULT 'handmatig',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS metrics_day ON metrics(day);
CREATE TABLE IF NOT EXISTS workouts (
    id TEXT PRIMARY KEY,
    day TEXT NOT NULL,
    name TEXT NOT NULL,
    duration_min REAL,
    distance REAL,
    distance_unit TEXT,
    energy_kcal REAL,
    avg_hr REAL,
    source TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS workouts_day ON workouts(day);
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    coach TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""

DEFAULT_GOALS_2027 = [
    ("sport", "Hele marathon lopen", "42,2 km uitlopen", "2027-12-31"),
    ("sport", "Solo Hyrox", "Solo Hyrox finishen", "2027-12-31"),
    ("business", "20% meer omzet eigen bedrijf", "+20% t.o.v. 2026", "2027-12-31"),
    ("financieel", "Beter sparen", "Spaardoel nog te bepalen", "2027-12-31"),
    ("financieel", "Aandelenportefeuille", "€50.000 portefeuillewaarde", "2027-12-31"),
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Memory:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
            new = not self.path.exists()
        else:
            new = False
        self.conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        if new:
            os.chmod(self.path, 0o600)

    # ---- profiel -------------------------------------------------------------
    def set_profile(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO profile(key, value, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            (key, value, _now()),
        )
        self.conn.commit()

    def get_profile(self) -> dict[str, str]:
        return {r["key"]: r["value"] for r in self.conn.execute("SELECT key, value FROM profile ORDER BY key")}

    # ---- doelen --------------------------------------------------------------
    def seed_goals(self) -> None:
        if self.conn.execute("SELECT COUNT(*) FROM goals").fetchone()[0]:
            return
        for area, title, target, deadline in DEFAULT_GOALS_2027:
            self.add_goal(area, title, target, deadline)

    def add_goal(self, area: str, title: str, target: str | None = None, deadline: str | None = None) -> int:
        cur = self.conn.execute(
            "INSERT INTO goals(area, title, target, deadline, updated_at) VALUES (?, ?, ?, ?, ?)",
            (area, title, target, deadline, _now()),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def update_goal(self, goal_id: int, **fields: Any) -> bool:
        allowed = {"title", "target", "deadline", "status", "progress", "area"}
        sets = {k: v for k, v in fields.items() if k in allowed and v is not None}
        if not sets:
            return False
        cols = ", ".join(f"{k} = ?" for k in sets)
        cur = self.conn.execute(
            f"UPDATE goals SET {cols}, updated_at = ? WHERE id = ?",
            (*sets.values(), _now(), goal_id),
        )
        self.conn.commit()
        return cur.rowcount > 0

    def list_goals(self, include_done: bool = False) -> list[dict[str, Any]]:
        q = "SELECT * FROM goals" + ("" if include_done else " WHERE status != 'afgerond'") + " ORDER BY area, id"
        return [dict(r) for r in self.conn.execute(q)]

    # ---- metrics -------------------------------------------------------------
    def log_metric(self, day: str, name: str, value: float, unit: str | None = None, source: str = "handmatig") -> None:
        self.conn.execute(
            "INSERT INTO metrics(day, name, value, unit, source, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (day, name, float(value), unit, source, _now()),
        )
        self.conn.commit()

    def set_daily_metric(self, day: str, name: str, value: float, unit: str | None, source: str) -> None:
        """Zet de dagwaarde van een metric uit een koppeling. Opnieuw versturen overschrijft (geen dubbelingen)."""
        self.conn.execute("DELETE FROM metrics WHERE day = ? AND name = ? AND source = ?", (day, name, source))
        self.conn.execute(
            "INSERT INTO metrics(day, name, value, unit, source, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (day, name, float(value), unit, source, _now()),
        )
        self.conn.commit()

    # ---- workouts ------------------------------------------------------------
    def upsert_workout(
        self,
        workout_id: str,
        day: str,
        name: str,
        duration_min: float | None,
        distance: float | None,
        distance_unit: str | None,
        energy_kcal: float | None,
        avg_hr: float | None,
        source: str,
    ) -> None:
        self.conn.execute(
            "INSERT INTO workouts(id, day, name, duration_min, distance, distance_unit, energy_kcal, avg_hr, source, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET day = excluded.day, name = excluded.name, "
            "duration_min = excluded.duration_min, distance = excluded.distance, distance_unit = excluded.distance_unit, "
            "energy_kcal = excluded.energy_kcal, avg_hr = excluded.avg_hr",
            (workout_id, day, name, duration_min, distance, distance_unit, energy_kcal, avg_hr, source, _now()),
        )
        self.conn.commit()

    def recent_workouts(self, days: int = 7, today: datetime | None = None) -> list[dict[str, Any]]:
        today = today or datetime.now(timezone.utc)
        since = (today - timedelta(days=days)).date().isoformat()
        rows = self.conn.execute("SELECT * FROM workouts WHERE day >= ? ORDER BY day, id", (since,))
        return [dict(r) for r in rows]

    def recent_metrics(self, days: int = 7, today: datetime | None = None) -> list[dict[str, Any]]:
        today = today or datetime.now(timezone.utc)
        since = (today - timedelta(days=days)).date().isoformat()
        rows = self.conn.execute(
            "SELECT day, name, value, unit, source FROM metrics WHERE day >= ? ORDER BY day, name", (since,)
        )
        return [dict(r) for r in rows]

    def daily_values(self, name: str, since: str) -> list[dict[str, Any]]:
        """Eén waarde per dag vanaf `since` (JJJJ-MM-DD). Koppelingsdata gaat voor handmatige invoer."""
        rows = self.conn.execute(
            "SELECT day, value, unit, source FROM metrics WHERE name = ? AND day >= ? ORDER BY day, id",
            (name, since),
        )
        per_day: dict[str, dict[str, Any]] = {}
        for r in rows:
            current = per_day.get(r["day"])
            if current is None or current["source"] == "handmatig" or r["source"] != "handmatig":
                per_day[r["day"]] = dict(r)
        return [{"day": d, "value": v["value"], "unit": v["unit"]} for d, v in sorted(per_day.items())]

    def workouts_since(self, since: str) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM workouts WHERE day >= ? ORDER BY day DESC, id", (since,))
        return [dict(r) for r in rows]

    # ---- notities per coach --------------------------------------------------
    def add_note(self, coach: str, text: str) -> None:
        self.conn.execute("INSERT INTO notes(coach, text, created_at) VALUES (?, ?, ?)", (coach, text, _now()))
        self.conn.commit()

    def recent_notes(self, limit: int = 30) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT coach, text, created_at FROM notes ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in reversed(rows)]

    # ---- chatgeschiedenis ----------------------------------------------------
    def add_message(self, chat_id: int, role: str, text: str) -> None:
        self.conn.execute(
            "INSERT INTO messages(chat_id, role, text, created_at) VALUES (?, ?, ?, ?)",
            (chat_id, role, text, _now()),
        )
        self.conn.commit()

    def history(self, chat_id: int, limit: int = 20) -> list[dict[str, str]]:
        rows = self.conn.execute(
            "SELECT role, text FROM messages WHERE chat_id = ? ORDER BY id DESC LIMIT ?", (chat_id, limit)
        ).fetchall()
        return [{"role": r["role"], "text": r["text"]} for r in reversed(rows)]

    def clear_history(self, chat_id: int) -> None:
        self.conn.execute("DELETE FROM messages WHERE chat_id = ?", (chat_id,))
        self.conn.commit()

    # ---- samenvatting voor de coaches ---------------------------------------
    def snapshot(self, days: int = 7) -> str:
        """Compacte tekst met alles wat een coach moet weten (dataminimalisatie: geen ruwe exports)."""
        lines: list[str] = []
        profile = self.get_profile()
        if profile:
            lines.append("## Profiel")
            lines += [f"- {k}: {v}" for k, v in profile.items()]
        goals = self.list_goals()
        if goals:
            lines.append("## Doelen")
            for g in goals:
                extra = f" | voortgang: {g['progress']}" if g["progress"] else ""
                lines.append(
                    f"- [{g['id']}] ({g['area']}) {g['title']} — doel: {g['target'] or '-'}, "
                    f"deadline: {g['deadline'] or '-'}, status: {g['status']}{extra}"
                )
        metrics = self.recent_metrics(days)
        if metrics:
            lines.append(f"## Metrics laatste {days} dagen")
            lines += [
                f"- {m['day']} {m['name']}: {m['value']:g}{(' ' + m['unit']) if m['unit'] else ''} ({m['source']})"
                for m in metrics
            ]
        workouts = self.recent_workouts(days)
        if workouts:
            lines.append(f"## Workouts laatste {days} dagen")
            for w in workouts:
                parts = [f"{w['duration_min']:.0f} min" if w["duration_min"] else None]
                if w["distance"]:
                    parts.append(f"{w['distance']:.2f} {w['distance_unit'] or ''}".strip())
                if w["energy_kcal"]:
                    parts.append(f"{w['energy_kcal']:.0f} kcal")
                if w["avg_hr"]:
                    parts.append(f"gem. hartslag {w['avg_hr']:.0f}")
                lines.append(f"- {w['day']} {w['name']}: " + ", ".join(p for p in parts if p) + f" ({w['source']})")
        notes = self.recent_notes()
        if notes:
            lines.append("## Recente notities van coaches")
            lines += [f"- {n['created_at'][:10]} [{n['coach']}] {n['text']}" for n in notes]
        return "\n".join(lines) if lines else "(Nog geen gegevens in het geheugen.)"

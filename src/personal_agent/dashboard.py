"""Web-dashboard: doelen, kerncijfers en trends uit het gedeelde geheugen.

Bereikbaar op http://<je-mac>:8787/ (thuis of via Tailscale), beveiligd met DASHBOARD_PASSWORD
via HTTP Basic-authenticatie. De pagina laadt geen externe scripts; alle grafieken zijn eigen SVG.
"""

from __future__ import annotations

import asyncio
import base64
import hmac
from datetime import date, datetime, timedelta
from importlib import resources
from statistics import mean
from typing import Any
from zoneinfo import ZoneInfo

from aiohttp import web

from .memory import Memory

RUN_WORDS = ("run", "hardlo", "loop")
TO_KM = {"km": 1.0, "mi": 1.609344, "m": 0.001}


FAILED_AUTH_DELAY = 1.0  # seconden wachten na een fout wachtwoord


def _avg(rows: list[dict[str, Any]]) -> float | None:
    values = [r["value"] for r in rows]
    return round(mean(values), 1) if values else None


def _sum(rows: list[dict[str, Any]]) -> float | None:
    return round(sum(r["value"] for r in rows), 1) if rows else None


def _is_run(workout: dict[str, Any]) -> bool:
    return any(w in workout["name"].lower() for w in RUN_WORDS)


def _km(workout: dict[str, Any]) -> float:
    factor = TO_KM.get((workout.get("distance_unit") or "km").lower())
    return (workout.get("distance") or 0) * factor if factor else 0.0


def _window(rows: list[dict[str, Any]], start: date, end: date) -> list[dict[str, Any]]:
    return [r for r in rows if start.isoformat() <= r["day"] <= end.isoformat()]


def dashboard_data(memory: Memory, today: date) -> dict[str, Any]:
    """Alle cijfers voor het dashboard. `today` is de lokale datum."""
    since_30 = (today - timedelta(days=29)).isoformat()
    week_start = today - timedelta(days=6)
    prev_start, prev_end = today - timedelta(days=13), today - timedelta(days=7)

    series = {
        name: memory.daily_values(name, (today - timedelta(days=89)).isoformat())
        for name in ["sleep_total", "resting_heart_rate", "heart_rate_variability",
                     "protein", "carbohydrates", "total_fat", "dietary_energy"]
    }

    # 12 weken hardloop-km, weken beginnend op maandag
    this_monday = today - timedelta(days=today.weekday())
    first_monday = this_monday - timedelta(weeks=11)
    workouts = memory.workouts_since(first_monday.isoformat())
    weekly = {(first_monday + timedelta(weeks=i)).isoformat(): 0.0 for i in range(12)}
    for w in workouts:
        if _is_run(w):
            d = date.fromisoformat(w["day"])
            monday = (d - timedelta(days=d.weekday())).isoformat()
            if monday in weekly:
                weekly[monday] += _km(w)

    def kpi(name: str, how=_avg) -> dict[str, Any]:
        rows = series[name]
        return {"cur": how(_window(rows, week_start, today)), "prev": how(_window(rows, prev_start, prev_end))}

    def workout_kpi(start: date, end: date) -> tuple[int, float]:
        ws = [w for w in workouts if start.isoformat() <= w["day"] <= end.isoformat()]
        return len(ws), round(sum(_km(w) for w in ws if _is_run(w)), 1)

    cur_n, cur_km = workout_kpi(week_start, today)
    prev_n, prev_km = workout_kpi(prev_start, prev_end)

    def last_30(name: str) -> list[dict[str, Any]]:
        return [{"day": r["day"], "value": r["value"]} for r in series[name] if r["day"] >= since_30]

    return {
        "today": today.isoformat(),
        "goals": [
            {k: g[k] for k in ("id", "area", "title", "target", "deadline", "status", "progress")}
            for g in memory.list_goals()
        ],
        "kpis": {
            "sleep": kpi("sleep_total"),
            "rhr": kpi("resting_heart_rate"),
            "hrv": kpi("heart_rate_variability"),
            "protein": kpi("protein"),
            "run_km": {"cur": cur_km, "prev": prev_km},
            "workouts": {"cur": cur_n, "prev": prev_n},
        },
        "series": {
            "sleep": last_30("sleep_total"),
            "rhr": last_30("resting_heart_rate"),
            "hrv": last_30("heart_rate_variability"),
            "protein": last_30("protein"),
            "carbohydrates": last_30("carbohydrates"),
            "total_fat": last_30("total_fat"),
        },
        "run_km_weekly": [{"week": k, "km": round(v, 1)} for k, v in weekly.items()],
        "workouts": [
            {
                "day": w["day"],
                "name": w["name"],
                "duration_min": w["duration_min"],
                "km": round(_km(w), 2) if w.get("distance") else None,
                "energy_kcal": w["energy_kcal"],
                "avg_hr": w["avg_hr"],
            }
            for w in workouts[:15]
        ],
    }


def _check_basic_auth(request: web.Request, password: str) -> bool:
    header = request.headers.get("Authorization", "")
    if not header.lower().startswith("basic "):
        return False
    try:
        decoded = base64.b64decode(header[6:]).decode()
    except (ValueError, UnicodeDecodeError):
        return False
    _, _, supplied = decoded.partition(":")
    return hmac.compare_digest(supplied.encode(), password.encode())


def add_dashboard_routes(app: web.Application, memory: Memory, password: str, timezone: str) -> None:
    if len(password) < 12:
        raise ValueError("DASHBOARD_PASSWORD moet minstens 12 tekens lang zijn.")
    tz = ZoneInfo(timezone)
    page = resources.files("personal_agent").joinpath("dashboard.html").read_text(encoding="utf-8")
    challenge = {"WWW-Authenticate": 'Basic realm="Persoonlijke agent", charset="UTF-8"'}
    security_headers = {
        "Cache-Control": "no-store",
        "X-Frame-Options": "DENY",
        "Content-Security-Policy": "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'",
    }

    def guard(handler):
        async def wrapped(request: web.Request) -> web.StreamResponse:
            if not _check_basic_auth(request, password):
                await asyncio.sleep(FAILED_AUTH_DELAY)  # remt wachtwoord raden af
                return web.Response(status=401, text="Wachtwoord nodig", headers=challenge)
            response = await handler(request)
            response.headers.update(security_headers)
            return response
        return wrapped

    async def index(request: web.Request) -> web.Response:
        return web.Response(text=page, content_type="text/html")

    async def api(request: web.Request) -> web.Response:
        return web.json_response(dashboard_data(memory, datetime.now(tz).date()))

    app.router.add_get("/", guard(index))
    app.router.add_get("/api/dashboard", guard(api))

"""Ontvangstpunt voor Health Auto Export (iPhone): Apple Watch- en MyFitnessPal-data via Apple Gezondheid.

De app stuurt JSON met een POST naar /health. We bewaren alleen een vaste lijst metrics als dagwaarden,
plus een samenvatting per workout. Routes (GPS) en alle andere gezondheidsdata worden genegeerd.
Formaat: https://help.healthyapps.dev/en/health-auto-export/export-format
"""

from __future__ import annotations

import asyncio
import hmac
import logging
from collections import defaultdict
from typing import Any

from aiohttp import web

from .memory import Memory

log = logging.getLogger(__name__)

SOURCE = "apple_health"
MAX_BODY_BYTES = 50 * 1024 * 1024

# Alleen deze metrics worden opgeslagen (dataminimalisatie). Waarde: hoe meerdere waarden per dag samengaan.
ALLOWED_METRICS: dict[str, str] = {
    # training en activiteit
    "step_count": "sum",
    "active_energy": "sum",
    "walking_running_distance": "sum",
    "vo2_max": "avg",
    # herstel
    "resting_heart_rate": "avg",
    "heart_rate_variability": "avg",
    # voeding (MyFitnessPal via Apple Gezondheid)
    "dietary_energy": "sum",
    "protein": "sum",
    "carbohydrates": "sum",
    "total_fat": "sum",
    # optioneel
    "weight_body_mass": "avg",
}

ASLEEP_STAGES = {"Asleep", "Core", "REM", "Deep"}
KJ_PER_KCAL = 4.184


class PayloadError(ValueError):
    pass


def _day(date_str: str) -> str:
    """'2024-02-06 14:30:00 -0800' -> '2024-02-06' (de lokale dag van je telefoon)."""
    if not isinstance(date_str, str) or len(date_str) < 10:
        raise PayloadError(f"Onbekende datum: {date_str!r}")
    return date_str[:10]


def _num(value: Any) -> float | None:
    if isinstance(value, dict):
        value = value.get("qty")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return None


def _sleep_days(entries: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    days: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for e in entries:
        if "totalSleep" in e or "asleep" in e:  # "Summarize Data" aan: één regel per nacht
            day = _day(e["date"])
            total = _num(e.get("totalSleep")) or _num(e.get("asleep"))
            for key, value in (("sleep_total", total), ("sleep_deep", _num(e.get("deep"))),
                               ("sleep_rem", _num(e.get("rem"))), ("sleep_awake", _num(e.get("awake")))):
                if value is not None:
                    days[day][key] = value
        elif e.get("value") in ASLEEP_STAGES:  # losse slaapfases: optellen per dag van het einde
            qty = _num(e.get("qty"))
            if qty is not None:
                days[_day(e.get("endDate") or e.get("end") or e["date"])]["sleep_total"] += qty
    return days


def ingest(memory: Memory, payload: dict[str, Any]) -> dict[str, int]:
    """Verwerkt een Health Auto Export-payload. Geeft aantallen terug (opgeslagen/overgeslagen)."""
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        raise PayloadError("Verwacht een object met 'data'.")

    stored = skipped = workouts = 0
    skipped_names: list[str] = []

    for metric in data.get("metrics") or []:
        name = metric.get("name")
        entries = metric.get("data") or []
        units = metric.get("units")
        if name == "sleep_analysis":
            for day, values in _sleep_days(entries).items():
                for key, value in values.items():
                    memory.set_daily_metric(day, key, round(value, 2), "uur", SOURCE)
                    stored += 1
            continue
        how = ALLOWED_METRICS.get(name)
        if how is None:
            skipped += 1
            skipped_names.append(str(name))
            continue
        per_day: dict[str, list[float]] = defaultdict(list)
        for e in entries:
            qty = _num(e.get("qty"))
            if qty is not None:
                per_day[_day(e["date"])].append(qty)
        for day, values in per_day.items():
            value = sum(values) if how == "sum" else sum(values) / len(values)
            memory.set_daily_metric(day, name, round(value, 2), units, SOURCE)
            stored += 1

    for w in data.get("workouts") or []:
        if not w.get("id") or not w.get("start"):
            continue
        energy = w.get("activeEnergyBurned") or {}
        kcal = _num(energy)
        if kcal is not None and str(energy.get("units", "")).lower() == "kj":
            kcal /= KJ_PER_KCAL
        avg_hr = _num(w.get("avgHeartRate")) or _num((w.get("heartRate") or {}).get("avg"))
        distance = w.get("distance") or {}
        duration = _num(w.get("duration"))
        memory.upsert_workout(
            workout_id=str(w["id"]),
            day=_day(w["start"]),
            name=str(w.get("name") or "Workout"),
            duration_min=round(duration / 60, 1) if duration is not None else None,
            distance=_num(distance),
            distance_unit=distance.get("units") if isinstance(distance, dict) else None,
            energy_kcal=round(kcal) if kcal is not None else None,
            avg_hr=avg_hr,
            source=SOURCE,
        )
        workouts += 1

    if skipped_names:
        log.info("Overgeslagen metrics (niet op de lijst): %s", ", ".join(sorted(skipped_names)))
    return {"metrics_stored": stored, "metrics_skipped": skipped, "workouts": workouts}


FAILED_AUTH_DELAY = 1.0  # seconden wachten na een foute sleutel


def _authorized(request: web.Request, secret: str) -> bool:
    supplied = request.headers.get("X-API-Key", "")
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        supplied = supplied or auth[7:]
    return bool(supplied) and hmac.compare_digest(supplied.encode(), secret.encode())


def add_health_routes(app: web.Application, memory: Memory, secret: str) -> None:
    if len(secret) < 24:
        raise ValueError("HEALTH_WEBHOOK_SECRET moet minstens 24 tekens lang zijn.")

    async def receive(request: web.Request) -> web.Response:
        if not _authorized(request, secret):
            log.warning("Health-verzoek zonder geldige sleutel geweigerd van %s", request.remote)
            await asyncio.sleep(FAILED_AUTH_DELAY)  # remt sleutel raden af
            return web.json_response({"error": "unauthorized"}, status=401)
        try:
            payload = await request.json()
            result = ingest(memory, payload)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:  # PayloadError is een ValueError
            log.warning("Ongeldige health-payload: %s", exc)
            return web.json_response({"error": "invalid payload"}, status=400)
        log.info("Apple Health-data ontvangen: %s", result)
        return web.json_response(result)

    app.router.add_post("/health", receive)


def new_web_app() -> web.Application:
    """Lege webapp met /ping; health en dashboard voegen hun eigen routes toe."""

    async def ping(request: web.Request) -> web.Response:
        return web.Response(text="ok")

    @web.middleware
    async def log_requests(request: web.Request, handler):
        """Elk verzoek (behalve dashboard-ophaalacties) in de log, zodat een verkeerde URL direct opvalt."""
        status = 500
        try:
            response = await handler(request)
            status = response.status
        except web.HTTPException as exc:
            status = exc.status
            raise
        finally:
            if request.method != "GET" or status >= 400:
                log.info("Webverzoek %s %s van %s -> %s", request.method, request.path, request.remote, status)
        return response

    app = web.Application(client_max_size=MAX_BODY_BYTES, middlewares=[log_requests])
    app.router.add_get("/ping", ping)
    return app


def build_health_app(memory: Memory, secret: str) -> web.Application:
    app = new_web_app()
    add_health_routes(app, memory, secret)
    return app


class WebServer:
    """Draait het ontvangstpunt en het dashboard naast de Telegram-bot, in dezelfde event loop."""

    def __init__(self, app: web.Application, host: str, port: int):
        self.app = app
        self.host, self.port = host, port
        self._runner: web.AppRunner | None = None

    async def start(self) -> None:
        self._runner = web.AppRunner(self.app, access_log=None)
        await self._runner.setup()
        await web.TCPSite(self._runner, self.host, self.port).start()
        log.info("Webserver (health/dashboard) luistert op %s:%s", self.host, self.port)

    async def stop(self) -> None:
        if self._runner:
            await self._runner.cleanup()

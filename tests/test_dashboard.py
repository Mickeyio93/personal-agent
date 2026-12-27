import base64
from datetime import date

import pytest
from aiohttp.test_utils import TestClient, TestServer

from personal_agent.dashboard import add_dashboard_routes, dashboard_data
from personal_agent.health import new_web_app
from personal_agent.memory import Memory

PASSWORD = "geheim-wachtwoord-123"
TODAY = date(2026, 12, 27)  # zondag


def seeded():
    m = Memory(":memory:")
    m.seed_goals()
    for day, sleep in [("2026-12-26", 7.0), ("2026-12-27", 8.0), ("2026-12-19", 6.0)]:
        m.set_daily_metric(day, "sleep_total", sleep, "uur", "apple_health")
    m.log_metric("2026-12-26", "sleep_total", 3.0)  # handmatig: koppeling gaat voor
    m.set_daily_metric("2026-12-26", "protein", 140, "g", "apple_health")
    m.upsert_workout("w1", "2026-12-26", "Outdoor Run", 50, 10.0, "km", 700, 150, "apple_health")
    m.upsert_workout("w2", "2026-12-22", "Outdoor Run", 30, 5.0, "mi", 400, 145, "apple_health")
    m.upsert_workout("w3", "2026-12-24", "Functional Strength Training", 45, None, None, 300, 120, "apple_health")
    m.upsert_workout("w4", "2026-12-16", "Hardlopen", 40, 8.0, "km", 500, 148, "apple_health")
    return m


def test_dashboard_numbers():
    d = dashboard_data(seeded(), TODAY)
    assert d["kpis"]["sleep"] == {"cur": 7.5, "prev": 6.0}
    assert d["kpis"]["workouts"]["cur"] == 3
    assert d["kpis"]["run_km"]["cur"] == pytest.approx(18.0, abs=0.1)  # 10 km + 5 mi
    assert d["kpis"]["run_km"]["prev"] == 8.0
    weeks = d["run_km_weekly"]
    assert len(weeks) == 12 and weeks[-1]["week"] == "2026-12-21"
    assert weeks[-1]["km"] == pytest.approx(18.0, abs=0.1)
    assert weeks[-2]["km"] == 8.0
    assert [p["value"] for p in d["series"]["sleep"]] == [6.0, 7.0, 8.0]
    assert len(d["goals"]) == 5
    assert d["workouts"][0]["name"] == "Outdoor Run" and d["workouts"][0]["km"] == 10.0


def test_dashboard_empty():
    d = dashboard_data(Memory(":memory:"), TODAY)
    assert d["kpis"]["sleep"] == {"cur": None, "prev": None}
    assert all(w["km"] == 0 for w in d["run_km_weekly"])


def auth(pw):
    return {"Authorization": "Basic " + base64.b64encode(f"mike:{pw}".encode()).decode()}


@pytest.fixture
async def client():
    app = new_web_app()
    add_dashboard_routes(app, seeded(), PASSWORD, "Europe/Amsterdam")
    async with TestClient(TestServer(app)) as c:
        yield c


async def test_requires_password(client):
    r = await client.get("/")
    assert r.status == 401 and "Basic" in r.headers["WWW-Authenticate"]
    r = await client.get("/api/dashboard", headers=auth("fout"))
    assert r.status == 401


async def test_serves_page_and_data(client):
    r = await client.get("/", headers=auth(PASSWORD))
    assert r.status == 200 and "<title>" in await r.text()
    assert r.headers["Cache-Control"] == "no-store"
    r = await client.get("/api/dashboard", headers=auth(PASSWORD))
    assert r.status == 200
    assert len((await r.json())["goals"]) == 5


def test_short_password_refused():
    with pytest.raises(ValueError):
        add_dashboard_routes(new_web_app(), Memory(":memory:"), "kort", "Europe/Amsterdam")

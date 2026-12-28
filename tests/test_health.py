import pytest
from aiohttp.test_utils import TestClient, TestServer

from personal_agent.health import build_health_app, ingest
from personal_agent.memory import Memory

SECRET = "s" * 32


def payload():
    return {
        "data": {
            "metrics": [
                {
                    "name": "step_count",
                    "units": "count",
                    "data": [
                        {"date": "2026-12-26 08:00:00 +0100", "qty": 4000, "source": "Watch"},
                        {"date": "2026-12-26 18:00:00 +0100", "qty": 6000, "source": "Watch"},
                    ],
                },
                {
                    "name": "resting_heart_rate",
                    "units": "count/min",
                    "data": [{"date": "2026-12-26 00:00:00 +0100", "qty": 52, "source": "Watch"}],
                },
                {
                    "name": "protein",
                    "units": "g",
                    "data": [{"date": "2026-12-26 00:00:00 +0100", "qty": 142.5, "source": "MyFitnessPal"}],
                },
                {
                    "name": "sleep_analysis",
                    "units": "hr",
                    "data": [
                        {"date": "2026-12-26 00:00:00 +0100", "totalSleep": 7.4, "asleep": 0, "core": 4,
                         "deep": 1.2, "rem": 1.6, "awake": 0.3, "source": "Watch"}
                    ],
                },
                {  # niet op de lijst: wordt overgeslagen
                    "name": "blood_glucose",
                    "units": "mg/dL",
                    "data": [{"date": "2026-12-26 00:00:00 +0100", "qty": 90, "source": "x"}],
                },
            ],
            "workouts": [
                {
                    "id": "abc-1",
                    "name": "Outdoor Run",
                    "start": "2026-12-26 07:00:00 +0100",
                    "end": "2026-12-26 07:50:00 +0100",
                    "duration": 3000,
                    "distance": {"qty": 10.2, "units": "km"},
                    "activeEnergyBurned": {"qty": 2928.8, "units": "kJ"},
                    "avgHeartRate": {"qty": 151, "units": "count/min"},
                    "route": [{"latitude": 52.0, "longitude": 4.0}],
                }
            ],
        }
    }


def metrics_by_name(m):
    return {r["name"]: r for r in m.recent_metrics(days=10_000)}


def test_ingest_stores_allowed_metrics_and_workout():
    m = Memory(":memory:")
    result = ingest(m, payload())
    assert result == {"metrics_stored": 7, "metrics_skipped": 1, "workouts": 1}
    rows = metrics_by_name(m)
    assert rows["step_count"]["value"] == 10000  # opgeteld per dag
    assert rows["resting_heart_rate"]["value"] == 52
    assert rows["protein"]["value"] == 142.5
    assert rows["sleep_total"]["value"] == 7.4
    assert "blood_glucose" not in rows
    w = m.recent_workouts(days=10_000)[0]
    assert (w["day"], w["duration_min"], w["distance"], w["energy_kcal"]) == ("2026-12-26", 50.0, 10.2, 700)
    assert "route" not in w and "latitude" not in str(w)


def test_ingest_is_idempotent():
    m = Memory(":memory:")
    ingest(m, payload())
    ingest(m, payload())
    assert len(m.recent_metrics(days=10_000)) == 7
    assert len(m.recent_workouts(days=10_000)) == 1


def test_unsummarized_sleep_is_summed():
    m = Memory(":memory:")
    ingest(m, {"data": {"metrics": [{"name": "sleep_analysis", "units": "hr", "data": [
        {"date": "x", "startDate": "2026-12-25 23:00:00 +0100", "endDate": "2026-12-26 03:00:00 +0100", "qty": 4, "value": "Core"},
        {"date": "x", "startDate": "2026-12-26 03:00:00 +0100", "endDate": "2026-12-26 03:30:00 +0100", "qty": 0.5, "value": "Awake"},
        {"date": "x", "startDate": "2026-12-26 03:30:00 +0100", "endDate": "2026-12-26 06:30:00 +0100", "qty": 3, "value": "REM"},
    ]}]}})
    assert metrics_by_name(m)["sleep_total"]["value"] == 7


@pytest.fixture
async def client():
    m = Memory(":memory:")
    async with TestClient(TestServer(build_health_app(m, SECRET))) as c:
        c.memory = m
        yield c


async def test_endpoint_requires_secret(client):
    r = await client.post("/health", json=payload())
    assert r.status == 401
    r = await client.post("/health", json=payload(), headers={"X-API-Key": "fout"})
    assert r.status == 401
    assert client.memory.recent_metrics(days=10_000) == []


async def test_endpoint_accepts_valid_payload(client):
    r = await client.post("/health", json=payload(), headers={"Authorization": f"Bearer {SECRET}"})
    assert r.status == 200
    assert (await r.json())["workouts"] == 1
    r = await client.post("/health", json=payload(), headers={"X-API-Key": SECRET})
    assert r.status == 200


async def test_endpoint_rejects_garbage(client):
    r = await client.post("/health", data="geen json", headers={"X-API-Key": SECRET})
    assert r.status == 400
    r = await client.post("/health", json=[1, 2], headers={"X-API-Key": SECRET})
    assert r.status == 400


async def test_ping(client):
    r = await client.get("/ping")
    assert await r.text() == "ok"


def test_short_secret_refused():
    with pytest.raises(ValueError):
        build_health_app(Memory(":memory:"), "kort")


async def test_wrong_path_is_logged(client, caplog):
    import logging
    with caplog.at_level(logging.INFO, logger="personal_agent.health"):
        r = await client.post("/verkeerd", json={})
    assert r.status == 404
    assert "POST /verkeerd" in caplog.text and "404" in caplog.text

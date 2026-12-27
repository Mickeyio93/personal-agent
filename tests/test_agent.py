from types import SimpleNamespace

import pytest

from personal_agent.agent import TOOLS, Agent
from personal_agent.memory import Memory
from personal_agent.review import weekly_review


def text(t):
    return SimpleNamespace(type="text", text=t)


def tool_use(id_, name, input_):
    return SimpleNamespace(type="tool_use", id=id_, name=name, input=input_)


class FakeMessages:
    """Speelt vooraf ingestelde antwoorden af en onthoudt de requests."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        item = self.script.pop(0)
        return item(kwargs) if callable(item) else item


def fake_client(script):
    messages = FakeMessages(script)
    return SimpleNamespace(beta=SimpleNamespace(messages=messages)), messages


def resp(stop_reason, *content):
    return SimpleNamespace(stop_reason=stop_reason, content=list(content))


@pytest.fixture
def memory():
    m = Memory(":memory:")
    m.seed_goals()
    return m


async def test_plain_answer(memory):
    client, msgs = fake_client([resp("end_turn", text("Hoi Mike!"))])
    agent = Agent(memory, client=client)
    assert await agent.run("hoi") == "Hoi Mike!"
    call = msgs.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["fallbacks"] == "default"
    assert "Hele marathon lopen" in call["system"]  # gedeeld geheugen zit in de context


async def test_consult_coach_and_save(memory):
    client, msgs = fake_client(
        [
            resp(
                "tool_use",
                tool_use("t1", "consult_coach", {"coach": "trainer", "question": "Schema voor deze week?"}),
                tool_use("t2", "log_metric", {"day": "2026-12-20", "name": "hardlopen_km", "value": 12, "unit": "km"}),
            ),
            resp("end_turn", text("Trainer-advies van de coach")),  # antwoord van de coach zelf
            resp("end_turn", text("Hier is je schema.")),
        ]
    )
    agent = Agent(memory, client=client)
    answer = await agent.run("Ik liep vandaag 12 km, wat nu?")
    assert answer == "Hier is je schema."
    # coach kreeg zijn eigen rol
    assert "personal trainer" in msgs.calls[1]["system"]
    # resultaten van beide tools in één user-bericht
    results = msgs.calls[2]["messages"][-1]["content"]
    assert [r["tool_use_id"] for r in results] == ["t1", "t2"]
    assert results[0]["content"] == "Trainer-advies van de coach"
    assert memory.recent_metrics(days=10_000)[0]["value"] == 12


async def test_tool_error_is_reported(memory):
    client, msgs = fake_client(
        [
            resp("tool_use", tool_use("t1", "log_metric", {"day": "gisteren", "name": "x", "value": 1, "unit": None})),
            resp("end_turn", text("Welke datum bedoel je?")),
        ]
    )
    agent = Agent(memory, client=client)
    assert await agent.run("log iets") == "Welke datum bedoel je?"
    result = msgs.calls[1]["messages"][-1]["content"][0]
    assert result["is_error"] is True


async def test_refusal(memory):
    client, _ = fake_client([resp("refusal")])
    assert "niet" in await Agent(memory, client=client).run("?")


async def test_weekly_review_consults_all_coaches(memory):
    script = [resp("end_turn", text(f"bijdrage {i}")) for i in range(5)] + [resp("end_turn", text("Weekreview"))]
    client, msgs = fake_client(script)
    assert await weekly_review(Agent(memory, client=client)) == "Weekreview"
    assert len(msgs.calls) == 6


def test_tool_schemas_are_strict():
    for t in TOOLS:
        schema = t["input_schema"]
        assert t["strict"] is True
        assert schema["additionalProperties"] is False
        assert set(schema["required"]) == set(schema["properties"])

"""De orchestrator: ontvangt elk bericht, raadpleegt de juiste coaches en schrijft in het gedeelde geheugen.

Gebouwd op de Claude Messages API met tool use. De agent-loop en alle data draaien op jouw eigen
machine; naar Claude gaat alleen de context van het gesprek.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import anthropic

from .coaches import COACHES, SHARED_RULES
from .memory import Memory

log = logging.getLogger(__name__)

FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_TOOL_ROUNDS = 8

ORCHESTRATOR_PROMPT = f"""\
Je bent de persoonlijke hoofdagent van Mike. Je bent zijn eerste aanspreekpunt in Telegram en je
stuurt een team van coaches aan: {", ".join(f"{c.key} ({c.name})" for c in COACHES.values())}.

{SHARED_RULES}
Werkwijze:
- Raadpleeg met consult_coach de coach(es) die bij de vraag passen. Gaat een vraag over meerdere
  gebieden (bijvoorbeeld een zware trainingsweek en een drukke klantweek), raadpleeg dan meerdere
  coaches en voeg hun advies samen tot één evenwichtig antwoord.
- Een simpele vraag of een kort praatje beantwoord je zelf, zonder coach.
- Vertelt Mike iets dat later nog belangrijk is (een feit over hemzelf, een voorkeur, een besluit,
  een blessure, een cijfer), sla het dan op met update_profile, save_note, log_metric of de
  doel-tools. Bevestig kort wat je hebt opgeslagen.
- Antwoord als één persoon; noem een coach alleen als dat helpt ("je trainer adviseert...").
"""


def _tool(name: str, description: str, properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        },
    }


COACH_KEYS = list(COACHES)
NULLABLE_STR = {"type": ["string", "null"]}

TOOLS = [
    _tool(
        "consult_coach",
        "Vraag één coach om advies. De coach ziet het gedeelde geheugen en jouw vraag, niet de hele chat: "
        "geef dus de relevante context mee in de vraag.",
        {
            "coach": {"type": "string", "enum": COACH_KEYS},
            "question": {"type": "string", "description": "De vraag met relevante context."},
        },
    ),
    _tool(
        "save_note",
        "Sla een korte notitie op in het gedeelde geheugen, gelabeld met de coach die erbij hoort.",
        {"coach": {"type": "string", "enum": COACH_KEYS + ["algemeen"]}, "text": {"type": "string"}},
    ),
    _tool(
        "update_profile",
        "Sla een blijvend feit over Mike op of werk het bij (bijv. 'rusthartslag', 'blessures', 'werkdagen').",
        {"key": {"type": "string"}, "value": {"type": "string"}},
    ),
    _tool(
        "log_metric",
        "Leg een meetwaarde vast die Mike noemt (bijv. gelopen km, gewicht, uren aan eigen bedrijf, spaarsaldo).",
        {
            "day": {"type": "string", "description": "Datum als JJJJ-MM-DD."},
            "name": {"type": "string"},
            "value": {"type": "number"},
            "unit": NULLABLE_STR,
        },
    ),
    _tool(
        "add_goal",
        "Voeg een nieuw doel toe.",
        {
            "area": {"type": "string", "description": "sport, voeding, mentaal, business of financieel"},
            "title": {"type": "string"},
            "target": NULLABLE_STR,
            "deadline": {"type": ["string", "null"], "description": "JJJJ-MM-DD"},
        },
    ),
    _tool(
        "update_goal",
        "Werk een bestaand doel bij (id staat in het geheugen). Laat velden die niet veranderen op null.",
        {
            "goal_id": {"type": "integer"},
            "title": NULLABLE_STR,
            "target": NULLABLE_STR,
            "deadline": NULLABLE_STR,
            "status": {"type": ["string", "null"], "description": "actief, gepauzeerd of afgerond"},
            "progress": NULLABLE_STR,
        },
    ),
]


def _text_of(response: Any) -> str:
    return "\n".join(b.text for b in response.content if getattr(b, "type", None) == "text").strip()


class Agent:
    def __init__(
        self,
        memory: Memory,
        client: anthropic.AsyncAnthropic | None = None,
        model: str = "claude-opus-5-5",
        effort: str = "medium",
        timezone: str = "Europe/Amsterdam",
    ):
        self.memory = memory
        self.client = client or anthropic.AsyncAnthropic()
        self.model = model
        self.effort = effort
        self.tz = ZoneInfo(timezone)

    # ---- Claude-aanroep ------------------------------------------------------
    async def _create(self, *, system: str, messages: list[dict[str, Any]], tools: list | None = None) -> Any:
        kwargs: dict[str, Any] = dict(
            model=self.model,
            max_tokens=16000,
            system=system,
            messages=messages,
            output_config={"effort": self.effort},
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )
        if tools:
            kwargs["tools"] = tools
        return await self.client.beta.messages.create(**kwargs)

    def _context(self) -> str:
        now = datetime.now(self.tz)
        return f"Vandaag is het {now:%A %d %B %Y, %H:%M} ({self.tz.key}).\n\n# Gedeeld geheugen\n{self.memory.snapshot()}"

    # ---- coaches ------------------------------------------------------------
    async def consult(self, coach_key: str, question: str) -> str:
        coach = COACHES[coach_key]
        response = await self._create(
            system=f"{coach.system_prompt()}\n\n{self._context()}",
            messages=[{"role": "user", "content": question}],
        )
        if response.stop_reason == "refusal":
            return f"De {coach.name} kan hier geen antwoord op geven."
        return _text_of(response) or "(geen antwoord)"

    # ---- tools uitvoeren ----------------------------------------------------
    async def _run_tool(self, name: str, args: dict[str, Any]) -> str:
        m = self.memory
        if name == "consult_coach":
            return await self.consult(args["coach"], args["question"])
        if name == "save_note":
            m.add_note(args["coach"], args["text"])
            return "Notitie opgeslagen."
        if name == "update_profile":
            m.set_profile(args["key"], args["value"])
            return f"Profiel bijgewerkt: {args['key']}."
        if name == "log_metric":
            datetime.strptime(args["day"], "%Y-%m-%d")  # valideert de datum
            m.log_metric(args["day"], args["name"], args["value"], args.get("unit"))
            return "Meetwaarde opgeslagen."
        if name == "add_goal":
            goal_id = m.add_goal(args["area"], args["title"], args.get("target"), args.get("deadline"))
            return f"Doel toegevoegd met id {goal_id}."
        if name == "update_goal":
            fields = {k: v for k, v in args.items() if k != "goal_id"}
            ok = m.update_goal(int(args["goal_id"]), **fields)
            return "Doel bijgewerkt." if ok else "Geen doel gevonden of niets te wijzigen."
        raise ValueError(f"Onbekende tool: {name}")

    # ---- hoofdingang --------------------------------------------------------
    async def run(self, user_text: str, history: list[dict[str, str]] | None = None) -> str:
        messages: list[dict[str, Any]] = [
            {"role": h["role"], "content": h["text"]} for h in (history or [])
        ]
        messages.append({"role": "user", "content": user_text})
        system = f"{ORCHESTRATOR_PROMPT}\n\n{self._context()}"

        for _ in range(MAX_TOOL_ROUNDS):
            response = await self._create(system=system, messages=messages, tools=TOOLS)

            if response.stop_reason == "refusal":
                return "Daar kan ik je helaas niet mee helpen."
            if response.stop_reason == "pause_turn":
                messages.append({"role": "assistant", "content": response.content})
                continue
            tool_uses = [b for b in response.content if b.type == "tool_use"]
            if response.stop_reason != "tool_use" or not tool_uses:
                return _text_of(response) or "(geen antwoord)"

            messages.append({"role": "assistant", "content": response.content})
            results = []
            for block in tool_uses:
                try:
                    args = block.input if isinstance(block.input, dict) else json.loads(block.input)
                    content, is_error = await self._run_tool(block.name, args), False
                except Exception as exc:  # fout teruggeven aan Claude in plaats van crashen
                    log.warning("Tool %s faalde: %s", block.name, exc)
                    content, is_error = f"Fout: {exc}", True
                results.append(
                    {"type": "tool_result", "tool_use_id": block.id, "content": content, "is_error": is_error}
                )
            messages.append({"role": "user", "content": results})

        return "Dit werd te ingewikkeld in één keer. Kun je je vraag iets specifieker maken?"

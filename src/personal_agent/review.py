"""Wekelijkse review: elke coach kijkt naar de afgelopen week, de orchestrator maakt er één bericht van."""

from __future__ import annotations

import asyncio

from .agent import Agent
from .coaches import COACHES

COACH_QUESTION = (
    "Maak je deel van Mike's weekreview. Kijk naar de afgelopen 7 dagen in het geheugen. "
    "Geef in maximaal 4 korte regels: wat ging goed, wat valt op (cijfers als die er zijn), "
    "en één concrete actie voor komende week. Ontbreken gegevens, zeg dat in één regel."
)

SUMMARY_PROMPT = """\
Hieronder staan de bijdragen van de coaches voor Mike's weekreview. Maak er één Telegram-bericht van,
maximaal één scherm lang, met deze kopjes in deze volgorde:
Training, Voeding, Herstel en mentaal, Business, Doelen 2027, Focus komende week.
Onder 'Focus komende week' precies drie concrete acties die samen in balans zijn.
Gebruik gewone tekst zonder markdown: kopjes als losse regel, opsommingen met een streepje, geen tabellen.

{parts}
"""


async def weekly_review(agent: Agent) -> str:
    keys = list(COACHES)
    answers = await asyncio.gather(*(agent.consult(k, COACH_QUESTION) for k in keys))
    parts = "\n\n".join(f"### {COACHES[k].name}\n{a}" for k, a in zip(keys, answers))
    return await agent.run(SUMMARY_PROMPT.format(parts=parts))

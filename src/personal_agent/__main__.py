"""Start de agent: `python -m personal_agent` of `personal-agent`."""

from __future__ import annotations

import logging
import sys

from .agent import Agent
from .bot import build_application
from .config import ConfigError, load_config
from .memory import Memory


def main() -> None:
    logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)  # voorkomt dat het bot-token in logs komt
    try:
        config = load_config()
    except ConfigError as exc:
        sys.exit(f"Configuratiefout: {exc}")

    memory = Memory(config.db_path)
    memory.seed_goals()
    agent = Agent(memory, model=config.model, effort=config.effort, timezone=config.timezone)
    app = build_application(config, memory, agent)
    logging.info("Agent gestart. Weekreview: dag %s om %02d:%02d.", config.review_weekday, config.review_hour, config.review_minute)
    app.run_polling()


if __name__ == "__main__":
    main()

"""Configuratie uit omgevingsvariabelen (lokaal via een .env-bestand buiten git)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


class ConfigError(RuntimeError):
    pass


@dataclass(frozen=True)
class Config:
    telegram_token: str
    allowed_user_ids: frozenset[int]
    db_path: Path
    model: str
    effort: str
    timezone: str
    review_weekday: int  # 0 = maandag ... 6 = zondag
    review_hour: int
    review_minute: int
    health_secret: str | None = None  # leeg = ontvangstpunt uit
    health_host: str = "0.0.0.0"
    health_port: int = 8787
    dashboard_password: str | None = None  # leeg = dashboard uit


def load_config(env_file: str | None = None) -> Config:
    load_dotenv(env_file)

    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise ConfigError("TELEGRAM_BOT_TOKEN ontbreekt (zie .env.example).")

    raw_ids = os.environ.get("TELEGRAM_ALLOWED_USER_IDS", "").strip()
    try:
        ids = frozenset(int(x) for x in raw_ids.split(",") if x.strip())
    except ValueError as exc:
        raise ConfigError("TELEGRAM_ALLOWED_USER_IDS moet een kommalijst van getallen zijn.") from exc
    if not ids:
        raise ConfigError(
            "TELEGRAM_ALLOWED_USER_IDS ontbreekt. Start de bot, stuur /id en vul je ID in."
        )

    review_time = os.environ.get("REVIEW_TIME", "19:00")
    try:
        hour, minute = (int(p) for p in review_time.split(":"))
    except ValueError as exc:
        raise ConfigError("REVIEW_TIME moet de vorm HH:MM hebben.") from exc

    health_secret = os.environ.get("HEALTH_WEBHOOK_SECRET", "").strip() or None
    if health_secret and len(health_secret) < 24:
        raise ConfigError("HEALTH_WEBHOOK_SECRET moet minstens 24 tekens lang zijn (zie README).")

    dashboard_password = os.environ.get("DASHBOARD_PASSWORD", "").strip() or None
    if dashboard_password and len(dashboard_password) < 12:
        raise ConfigError("DASHBOARD_PASSWORD moet minstens 12 tekens lang zijn.")

    return Config(
        telegram_token=token,
        allowed_user_ids=ids,
        db_path=Path(os.environ.get("DB_PATH", "data/agent.db")),
        model=os.environ.get("CLAUDE_MODEL", "claude-opus-5-5"),
        effort=os.environ.get("CLAUDE_EFFORT", "medium"),
        timezone=os.environ.get("TIMEZONE", "Europe/Amsterdam"),
        review_weekday=int(os.environ.get("REVIEW_WEEKDAY", "6")),
        review_hour=hour,
        review_minute=minute,
        health_secret=health_secret,
        health_host=os.environ.get("HEALTH_HOST", "0.0.0.0"),
        # Railway en vergelijkbare hosts geven de poort door via PORT.
        health_port=int(os.environ.get("HEALTH_PORT") or os.environ.get("PORT") or "8787"),
        dashboard_password=dashboard_password,
    )

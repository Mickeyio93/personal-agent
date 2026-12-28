import pytest

from personal_agent import dashboard, health


@pytest.fixture(autouse=True)
def no_auth_delay(monkeypatch):
    """Geen wachttijd na een foute sleutel of wachtwoord in tests."""
    monkeypatch.setattr(health, "FAILED_AUTH_DELAY", 0)
    monkeypatch.setattr(dashboard, "FAILED_AUTH_DELAY", 0)

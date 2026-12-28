import pytest

from personal_agent.agent import Agent
from personal_agent.bot import build_application
from personal_agent.config import ConfigError, load_config
from personal_agent.memory import Memory


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # geen echte .env oppikken
    for k in ["TELEGRAM_BOT_TOKEN", "TELEGRAM_ALLOWED_USER_IDS", "REVIEW_TIME", "REVIEW_WEEKDAY"]:
        monkeypatch.delenv(k, raising=False)
    return monkeypatch


def test_allowlist_required(env):
    env.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    with pytest.raises(ConfigError):
        load_config()


def test_config_defaults(env):
    env.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    env.setenv("TELEGRAM_ALLOWED_USER_IDS", "42")
    c = load_config()
    assert c.allowed_user_ids == {42}
    assert (c.review_weekday, c.review_hour, c.review_minute) == (6, 19, 0)
    assert c.model == "claude-opus-5-5"


def test_weekly_job_on_sunday(env):
    env.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    env.setenv("TELEGRAM_ALLOWED_USER_IDS", "42")
    c = load_config()
    m = Memory(":memory:")
    app = build_application(c, m, Agent(m, client=object()))
    jobs = app.job_queue.get_jobs_by_name("weekreview")
    assert len(jobs) == 1
    assert str(jobs[0].job.trigger) == "cron[day_of_week='sun', hour='19', minute='0', second='0']"


def test_port_from_host_when_health_port_missing(monkeypatch):
    from personal_agent.config import load_config

    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "x")
    monkeypatch.setenv("TELEGRAM_ALLOWED_USER_IDS", "1")
    monkeypatch.delenv("HEALTH_PORT", raising=False)
    monkeypatch.setenv("PORT", "4321")
    assert load_config(env_file="/nonexistent").health_port == 4321
    monkeypatch.setenv("HEALTH_PORT", "8787")
    assert load_config(env_file="/nonexistent").health_port == 8787

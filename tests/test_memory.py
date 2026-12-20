import os
import stat

from personal_agent.memory import Memory


def test_goals_seeded_once():
    m = Memory(":memory:")
    m.seed_goals()
    m.seed_goals()
    titles = [g["title"] for g in m.list_goals()]
    assert len(titles) == 5
    assert "Solo Hyrox" in titles


def test_update_goal_and_snapshot():
    m = Memory(":memory:")
    gid = m.add_goal("sport", "Marathon", "sub 4:00", "2027-10-01")
    assert m.update_goal(gid, progress="30 km per week", status=None)
    m.set_profile("werkdagen", "ma-do")
    m.add_note("trainer", "Lichte knieklacht")
    snap = m.snapshot()
    assert "30 km per week" in snap and "ma-do" in snap and "knieklacht" in snap


def test_history_order_and_clear():
    m = Memory(":memory:")
    m.add_message(1, "user", "a")
    m.add_message(1, "assistant", "b")
    m.add_message(2, "user", "andere chat")
    assert m.history(1) == [{"role": "user", "text": "a"}, {"role": "assistant", "text": "b"}]
    m.clear_history(1)
    assert m.history(1) == []
    assert len(m.history(2)) == 1


def test_db_file_is_private(tmp_path):
    path = tmp_path / "data" / "agent.db"
    Memory(path)
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600

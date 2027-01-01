"""A post-goal label must never include the last useful decision."""

from devtools import audit_mission_lessons as audit


class FakeWorld:
    def reset(self, seed):
        self.progress = 0

    def state(self):
        return {"flags_reached": self.progress}

    def step(self, action):
        self.progress += 1
        return None, 0, self.progress == 5, {}


class FakeTeacher:
    def reset(self, kind):
        assert kind == "travel"

    def act(self, frame, world):
        return audit.ACTIONS.index("stay")


def test_last_useful_action_and_early_termination():
    counts = audit.count_episode(FakeWorld(), FakeTeacher(), "travel", 1)
    assert counts == {"total": 5, "after_goal": 2, "stay_before": 3, "stay_after": 2}


def test_only_initial_lessons(monkeypatch):
    visits = []

    def spy(world, teacher, kind, seed):
        visits.append((kind, seed))
        return {"total": 1}

    monkeypatch.setattr(audit, "count_episode", spy)
    assert audit.audit() == {k: {"total": 60} for k in audit.KINDS}
    assert visits == [(audit.KINDS[i % 3], 100 + i) for i in range(180)]

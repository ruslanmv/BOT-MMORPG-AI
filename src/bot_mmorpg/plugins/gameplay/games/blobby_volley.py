"""Private Blobby Volley 2 practice match. Only a local opponent is allowed."""

from __future__ import annotations

import base64
import io
import threading
import time

from ..adapter import ActionSpec, AdapterError, GameAdapter, Observation

HZ = 75
MAX_STEPS = HZ * 180


def _runtime(challenge, attack):
    """Keep the app's network and native session bound to the same challenge."""
    if challenge is None:  # Older callers selected v2 with attack=True.
        challenge = "blobby_volley_v2" if attack else "blobby_volley"
    elif attack:
        raise ValueError("Conflicting volleyball challenges")
    if challenge == "blobby_volley_v3":
        from .. import volley_return, volley_third

        return volley_return, volley_third
    if challenge == "blobby_volley_v2":
        from .. import volley_attack, volley_second

        return volley_attack, volley_second
    if challenge == "blobby_volley":
        from .. import volley_driver

        return volley_driver, volley_driver
    raise ValueError("Unknown volleyball challenge")


def make_policy(student, *, attack=False, challenge=None):
    network, driver = _runtime(challenge, attack)
    if network is driver:
        network.ready()
    else:
        from .. import volley_render

        driver.checked_engine()
        volley_render.ready()
    model = network.load_model(student)

    def policy(obs):
        move, jump = network.predict(model, obs.info)
        return dict(play=True, move=move, jump=jump)

    return policy


class VolleyAdapter(GameAdapter):
    game_id = "blobby_volley"

    def __init__(self, *, attack=False, challenge=None):
        super().__init__()
        _, self.driver = _runtime(challenge, attack)
        self.session = self.state = None
        self.cancelled = threading.Event()

    def request_cancel(self):
        self.cancelled.set()

    def reset(self, seed, challenge):
        self.stop()
        if self.cancelled.is_set():
            raise AdapterError("Cancelled")
        try:
            self.session = self.driver.Session(seed, cancel=self.cancelled.is_set)
        except RuntimeError as exc:
            raise AdapterError(str(exc)) from exc
        self.state = dict(self.session.state)
        self.started = time.monotonic() - self.state["tick"] / HZ
        return self.observe()

    def observe(self):
        return Observation(self.state["tick"], time.monotonic(), info=self.state)

    def allowed_actions(self):
        return [
            ActionSpec("play", boolean=True),
            ActionSpec("move"),
            ActionSpec("jump", boolean=True),
        ]

    def step(self, action):
        # Waiting for the ball is a real action. Releasing controls is not.
        session = self.session
        if session is None or not action.get("play") or self.state["done"]:
            return
        try:
            state = session.step(int(action["move"]), int(action["jump"]))
        except RuntimeError as exc:
            raise AdapterError(str(exc)) from exc
        self.state = dict(state)
        # Match the game's clock, including inference and engine time in each tick.
        delay = self.started + state["tick"] / HZ - time.monotonic()
        if delay > 0:
            self.cancelled.wait(min(delay, 1 / HZ))

    def stop(self):
        session, self.session = self.session, None
        if session is not None:
            session.close()

    def live(self):
        # Render only the most recent snapshot when the app asks for a frame.
        state = self.state
        return _display(state) if state else {}

    def status(self):
        state = self.state
        if not state or not state["done"]:
            return {"done": False}
        success = state["won"] and not state["timeout"]
        label = "Time limit" if state["timeout"] else "AI won" if success else "AI lost"
        view = _display(state)
        return dict(
            done=True,
            success=success,
            timeout=state["timeout"],
            outcome=f"{label} {state['score']}–{state['rival']} vs {state['opponent']}",
            **view,
        )


def _display(state):
    from .. import volley_driver

    frame = io.BytesIO()
    # The game runs at 75 Hz. Send a compact frame to the app only on request.
    volley_driver.render(state).save(frame, "JPEG", quality=87)
    ai = f"AI ({state['side']})"
    opponent = state["opponent"]
    score, rival = state["score"], state["rival"]
    label = (
        f"{ai} {score}–{rival} {opponent}"
        if state["side"] == "left"
        else f"{opponent} {rival}–{score} {ai}"
    )
    return dict(
        image="data:image/jpeg;base64,"
        + base64.b64encode(frame.getvalue()).decode("ascii"),
        tick=state["tick"],
        seconds=round(state["tick"] / HZ, 2),
        score=state["score"],
        rival=state["rival"],
        side=state["side"],
        opponent=state["opponent"],
        progress_label=label,
    )

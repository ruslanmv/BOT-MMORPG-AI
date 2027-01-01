"""Private, in-process Play API check. No app installation or desktop control.

Run with BOTMMO_DEV=1 python -m devtools.trigger_rally.app_check after restoring
the original Warm Up build and evidence. Only the undisturbed practice drive
is available here. The app policy exists only inside this check.
"""

import json
import math
import os
from pathlib import Path
import secrets
import select
import subprocess
import tempfile
import time

from bot_mmorpg.plugins.gameplay.adapter import (
    ActionSpec,
    AdapterError,
    GameAdapter,
    Observation,
)
from bot_mmorpg.plugins.gameplay.play import PlayManager, PlayPolicy

from . import student, teacher
from .fetch import ROOT, digest, require_dev, target
from .smoke import RADIUS

POLICY = "trigger-rally-warmup-research"
REPORT = "82e30d759b225c2277fb52934c7546b78e3020ebe40a4251c1537d723f5b6db8"
ACTIONS = ("turn", "gas", "brake")


def _verified_model():
    require_dev()
    work = student.WORK
    if work.resolve() != work or (work / "report.json").is_symlink():
        raise ValueError("Unsafe research directory")
    raw = (work / "report.json").read_bytes()
    if digest(raw) != REPORT or not json.loads(raw)["passed"]:
        raise ValueError("Restore the passing Warm Up development report")
    # The pinned report authenticates the freeze, including the native executable.
    # trace verifies the full chain through student.verify, without driving.
    student.trace(work)
    return student.runtime.load_model(work / "model.json")


def _read(stream):
    """One bounded PSim reply, including the initial observation."""
    deadline = time.monotonic() + 2.0
    line = b""
    while not line.endswith(b"\n"):
        delay = deadline - time.monotonic()
        if delay <= 0 or not select.select([stream], [], [], delay)[0]:
            raise AdapterError("PSim did not respond")
        part = os.read(stream.fileno(), 512)
        if not part or len(line) + len(part) > 512:
            raise AdapterError("Invalid PSim response")
        line += part
    state = tuple(map(float, line.split()))
    if len(state) != 10 or not all(map(math.isfinite, state)):
        raise AdapterError("Invalid PSim state")
    return state


class WarmUp(GameAdapter):
    """A fixed headless research simulation. No arbitrary path or stage input."""

    game_id = "research_sim"

    def __init__(self):
        super().__init__()
        self.process = None
        self.frame = self.index = self.offroad = 0
        self.checkpoints = []
        self.pending = False
        self.reset_car = False
        self.closed = False

    def reset(self, seed, challenge):
        if seed != 0 or challenge != "play" or self.process is not None or self.closed:
            raise AdapterError("Only one undisturbed Warm Up practice drive")
        self.route, self.goals = student.road()
        self.model = _verified_model()
        self.process = subprocess.Popen(
            [str(target("drive"))],
            cwd=ROOT,
            env={"LC_ALL": "C"},
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            bufsize=0,
        )
        self.state = _read(self.process.stdout)
        return self.observe()

    def allowed_actions(self):
        return [ActionSpec("turn"), ActionSpec("gas", 0, 1), ActionSpec("brake", 0, 1)]

    def observe(self):
        self.index, features = teacher.features(self.route, self.index, self.state)
        return Observation(self.frame, time.monotonic(), info={"features": features})

    def decide(self, obs):
        output = student.runtime.predict(self.model, obs.info["features"])
        self.pending = True
        return dict(zip(ACTIONS, output))

    def step(self, action):
        # The control loop sends neutral on exit. Closing the isolated simulation
        # releases all controls without adding another 100 ms to the driving time.
        if not self.pending or self.closed:
            if action != self.neutral_action():
                raise AdapterError("No outstanding decision")
            self.stop()
            return
        self.pending = False
        command = " ".join(str(action[k]) for k in ACTIONS)
        self.process.stdin.write((command + "\n").encode())
        self.state = _read(self.process.stdout)
        self.frame += 1
        self.offroad += int(not self.state[8])
        self.reset_car = bool(self.state[9])
        if (
            not self.reset_car
            and math.dist(self.state[:2], self.goals[len(self.checkpoints)]) < RADIUS
        ):
            self.checkpoints.append(self.frame / teacher.HZ)

    def status(self):
        done = (
            self.reset_car or len(self.checkpoints) == 4 or self.frame >= teacher.LIMIT
        )
        run = dict(
            steps=self.frame,
            times=list(self.checkpoints),
            seconds=self.frame / teacher.HZ,
            reset=self.reset_car,
            offroad_s=self.offroad / teacher.HZ,
            adjusted_s=round(
                (self.frame + self.offroad * teacher.PENALTY) / teacher.HZ, 2
            ),
        )
        return dict(
            **run, done=done, success=student.qualified(run), closed=self.closed
        )

    def live(self):
        return {"steps": self.frame}

    def stop(self):
        if self.closed or (self.process is not None and self.process.stdout.closed):
            return
        proc = self.process
        if proc is None:
            self.closed = True
            return
        try:
            proc.stdin.close()
            try:
                code = proc.wait(timeout=0.5)
            except subprocess.TimeoutExpired as exc:
                proc.kill()
                proc.wait()
                raise AdapterError("PSim did not exit on release") from exc
            if code:
                raise AdapterError(f"PSim exited with code {code}")
            self.closed = True
        finally:
            proc.stdout.close()


def _exercise(directory, cancel):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from bot_mmorpg.plugins.gameplay.api import make_play_router

    adapter = WarmUp()
    manager = PlayManager(directory)
    manager.register(
        PlayPolicy(
            policy_id=POLICY,
            game_id=adapter.game_id,
            title="Trigger Rally · Warm Up research",
            source="hybrid",
            evidence="docs/trigger-rally-student.md",
            adapter_factory=lambda: adapter,
            policy_factory=lambda ad: ad.decide,
            max_steps=teacher.LIMIT,
        )
    )
    token = secrets.token_urlsafe(24)
    headers = {"x-auth-token": token}
    app = FastAPI()
    app.include_router(
        make_play_router(expected_token=token, manager=manager), prefix="/premium"
    )
    url = "/premium/play/"
    body = {"policy_id": POLICY, "seed": 0}
    try:
        with TestClient(app) as client:
            if (
                client.post(url + "start", json=body).status_code != 401
                or client.post(url + "stop").status_code != 401
            ):
                raise RuntimeError("Unauthenticated control accepted")
            if (
                client.post(
                    url + "start", json=dict(body, online=True), headers=headers
                ).status_code
                != 409
            ):
                raise RuntimeError("Online control accepted")
            client.post(url + "start", json=body, headers=headers).raise_for_status()
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                response = client.get(url + "status", headers=headers)
                response.raise_for_status()
                result = response.json()
                if result["state"] not in ("starting", "running"):
                    break
                if cancel and result.get("live", {}).get("steps", 0) > 0:
                    response = client.post(url + "stop", headers=headers)
                    response.raise_for_status()
                    result = response.json()
                    break
                time.sleep(0.005)
            else:
                raise TimeoutError("Warm Up did not finish")
            game = result.get("game", {})
            if (
                not game.get("closed")
                or not game.get("steps")
                or result.get("reason") != ("cancelled" if cancel else "done")
                or result.get("state") != ("stopped" if cancel else "finished")
                or (game["done"] if cancel else not game["success"])
            ):
                raise RuntimeError(f"Play check failed: {result}")
            return result
    finally:
        manager.stop()


def verify_play():
    """Run an undisturbed practice drive, then stop a second one mid-drive."""
    _verified_model()
    with tempfile.TemporaryDirectory(dir=student.WORK) as tmp:
        demo = _exercise(Path(tmp) / "demo", False)
        stop = _exercise(Path(tmp) / "cancel", True)
    return dict(
        verdict="PASS",
        policy_id=POLICY,
        scope="Private Warm Up backend check",
        demo=demo["game"],
        stop=stop["state"],
        cancelled_after_steps=stop["game"]["steps"],
        unauthenticated=401,
        online=409,
    )


if __name__ == "__main__":
    print(json.dumps(verify_play(), indent=2))

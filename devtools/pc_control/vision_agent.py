"""A vision model drives a game window through OllaBridge: screenshot -> model picks one action -> do it -> repeat.

The same loop the PC worker ran by hand (Claude with computer use), for ANY multimodal model behind OllaBridge
(Cloud or Local): it gets a screenshot of the game window's own pixels and a goal (a recipe from recipes.json or your
own text) and answers with ONE JSON action; the action goes through control.py, so every guard applies (listed games
only, input only where bots are allowed and only with BOTMMO_PC_CONTROL=1, never-list, audit log).

    .venv python devtools/pc_control/vision_agent.py --exe dota2.exe --recipe dota2_local_bot_lobby \
        --model <a vision model from ollabridge_models> [--route cloud|local] [--max-steps 12] [--dry-run]

--dry-run asks the model and prints its actions without clicking (use it first with a new model or recipe).
Needs the project's .venv (OllaBridge client + Pillow). Credentials: BOTMMO_OLLABRIDGE_CLOUD_KEY or the paired device.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "devtools" / "claude_connector"))
import control  # noqa: E402

SYSTEM = """You operate ONE game window on a Windows PC by looking at screenshots. Each turn you get the goal, the
actions so far and a new screenshot (width W x height H pixels, origin top-left of the game's drawing area).
Answer with exactly ONE JSON object and nothing else:
  {"action": "click", "x": <int>, "y": <int>, "button": "left|right|middle", "why": "<what you click and why>"}
  {"action": "key", "key": "enter|escape|tab|space|up|down|left|right|shift|ctrl|f1-f12|<a-z0-9>", "why": "..."}
  {"action": "hold", "keys": "w+shift", "seconds": <0.1-10>, "why": "<e.g. walk forward towards the gate>"}
  {"action": "look", "dx": <int>, "dy": <int>, "why": "<turn the camera; + = right/down, about 10 counts per degree>"}
  {"action": "scroll", "notches": <int>, "why": "..."}
  {"action": "wait", "seconds": <1-30>, "why": "..."}
  {"action": "done", "why": "<what on screen shows the goal is reached>"}
  {"action": "stop", "why": "<why you cannot continue safely>"}
Only click what the goal needs. Never open matchmaking, ranked play, a store or purchases, account or privacy
settings, or anything that sends messages to other players. If unsure, answer "stop"."""


def load_recipe(name: str) -> dict:
    recipes = json.loads((HERE / "recipes.json").read_text(encoding="utf-8"))
    if name not in recipes:
        raise SystemExit(
            f"unknown recipe {name!r}; known: {', '.join(k for k in recipes if not k.startswith('_'))}"
        )
    return recipes[name]


def jpeg_data_uri(png_path: str, quality: int = 70) -> tuple:
    from PIL import Image

    img = Image.open(png_path).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality)
    return (
        "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode(),
        img.size,
        len(buf.getvalue()),
    )


def ask(client, goal: str, history: list, shot: dict) -> dict:
    from bot_mmorpg.plugins.ai_training.gateway import extract_json

    uri, (w, h), _ = jpeg_data_uri(shot["png"])
    text = (f"Goal:\n{goal}\n\nActions so far ({len(history)}):\n"
            + ("\n".join(json.dumps(x) for x in history[-8:]) or "(none)")
            + f"\n\nScreenshot: W={w}, H={h}. Your ONE JSON action:")  # fmt: skip
    messages = [
        {"role": "system", "content": SYSTEM},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": text},
                {"type": "image_url", "image_url": {"url": uri}},
            ],
        },
    ]
    reply = client.chat(messages, max_tokens=200)
    act = extract_json(reply) or {
        "action": "stop",
        "why": f"no JSON in the reply: {reply[:120]!r}",
    }
    act["_served_model"] = client.last_served_model
    return act


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--exe", required=True)
    ap.add_argument("--recipe", default=None, help="a goal from recipes.json")
    ap.add_argument("--goal", default=None, help="or your own goal text")
    ap.add_argument("--model", required=True)
    ap.add_argument("--route", choices=("cloud", "local"), default="cloud")
    ap.add_argument("--max-steps", type=int, default=12)
    ap.add_argument("--width", type=int, default=1024)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument(
        "--log", default=str(REPO / ".dev-data" / "pc_control" / "vision_runs.jsonl")
    )
    a = ap.parse_args(argv)
    goal = a.goal or (load_recipe(a.recipe)["goal"] if a.recipe else None)
    if not goal:
        raise SystemExit("give --recipe or --goal")
    if not a.dry_run:
        control.check(a.exe, "input")  # fail early, before spending model requests
    from probes import _gateway_client

    client, _ = _gateway_client(a.route, a.model, max_requests=a.max_steps + 2)
    client.list_models()
    history, outcome = [], "max_steps"
    for step in range(a.max_steps):
        shot = control.screenshot(a.exe, None, a.width)
        act = ask(client, goal, history, shot)
        entry = {
            "step": step,
            **{k: v for k, v in act.items() if not k.startswith("_")},
        }
        print(json.dumps(entry), flush=True)
        if act.get("action") in ("done", "stop"):
            outcome = act["action"]
            history.append(entry)
            break
        if act.get("action") == "wait":
            time.sleep(max(1, min(int(act.get("seconds", 3)), 30)))
        elif not a.dry_run:
            try:
                why = str(act.get("why", ""))
                if act.get("action") == "click":
                    control.click(a.exe, float(act["x"]), float(act["y"]), a.width, why=why,
                                  button=str(act.get("button", "left")))  # fmt: skip
                elif act.get("action") == "hold":
                    control.hold(
                        a.exe,
                        str(act.get("keys", "")),
                        float(act.get("seconds", 1)),
                        why=why,
                    )
                elif act.get("action") == "look":
                    control.mouse(
                        a.exe, int(act.get("dx", 0)), int(act.get("dy", 0)), why=why
                    )
                elif act.get("action") == "scroll":
                    control.scroll(a.exe, int(act.get("notches", 0)), why=why)
                elif act.get("action") == "key":
                    control.key(
                        a.exe, str(act.get("key", "")), why=str(act.get("why", ""))
                    )
                else:
                    entry["error"] = "unknown action"
            except (control.ControlError, KeyError, ValueError) as e:
                entry["error"] = str(e)
                print(json.dumps({"step": step, "error": str(e)}), flush=True)
            time.sleep(1.5)
        history.append(entry)
    run = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "exe": a.exe, "recipe": a.recipe, "model": a.model,
           "served_model": client.last_served_model, "route": a.route, "dry_run": a.dry_run, "outcome": outcome,
           "steps": history, "requests_used": client.requests_used}  # fmt: skip
    Path(a.log).parent.mkdir(parents=True, exist_ok=True)
    with open(a.log, "a", encoding="utf-8") as f:
        f.write(json.dumps(run) + "\n")
    print(
        json.dumps(
            {
                "outcome": outcome,
                "steps": len(history),
                "requests_used": client.requests_used,
            }
        )
    )
    return 0 if outcome == "done" else 1


if __name__ == "__main__":
    sys.exit(main())

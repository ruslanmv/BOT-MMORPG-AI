"""Watch a game through the capture card and write down its missions (docs/ps5-mission-partner.md, steps 1 and 2).

    python devtools/windows_pc/mission_watch.py check                                # is the picture good?
    python devtools/windows_pc/mission_watch.py shot                                 # one screenshot (PNG)
    python devtools/windows_pc/mission_watch.py read --model <vision model in Ollama> --minutes 10

Watches only: a capture card cannot press PS5 buttons and nothing here tries to. Pictures stay on this PC, in
.dev-data/mission_watch (kept so the reading can be checked by a person); only a local model is used. Commercial games:
pictures, videos and models are never published.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
OUT = ROOT / ".dev-data" / "mission_watch"

from bot_mmorpg.plugins.mission.live import changed, shrink  # noqa: E402


def watch(source, read, folder: Path, seconds: float, every: float, clock=time.monotonic, sleep=time.sleep) -> dict:  # fmt: skip
    """Read a picture every ``every`` seconds if it changed; one line per reading in ``readings.jsonl``."""
    from PIL import Image

    from bot_mmorpg.plugins.mission.reader import MissionLog

    folder.mkdir(parents=True, exist_ok=True)
    log, last, n, bad, spent, start = MissionLog(), None, 0, 0, [], clock()
    next_at = start
    with open(folder / "readings.jsonl", "a", encoding="utf-8") as f:
        while (now := clock()) - start < seconds:
            frame = source.read()  # always, so the card never hands out an old picture
            if frame is None or now < next_at:
                sleep(0.01)
                continue
            next_at = now + every
            image = shrink(getattr(frame, "image", frame))
            if not changed(last, image):
                continue
            last = image
            t = clock()
            r = read(image)
            spent.append(clock() - t)
            n, bad = n + 1, bad + (r is None)
            Image.fromarray(image).save(folder / f"{n:04d}.jpg", quality=90)
            news = log.add(r)
            f.write(json.dumps({"n": n, "t": round(now - start, 1), "reading": r and r.to_dict(), "news": news}) + "\n")  # fmt: skip
            f.flush()
            for line in news:
                print(line, flush=True)
    return {"pictures": n, "not_readable": bad, "seconds_per_picture": round(float(np.median(spent)), 2) if spent else None,
            "goals": [*log.done, *([log.objective] if log.objective else [])], "folder": str(folder)}  # fmt: skip


def main(argv=None) -> int:
    from bot_mmorpg.plugins.ai_training.gateway import (
        LOCAL_DEFAULT_BASE,
        GatewayConfig,
        OllaBridgeClient,
    )
    from bot_mmorpg.plugins.mission.reader import reader
    from bot_mmorpg.plugins.platform_bridge.capture_devices import find_card, screenshot
    from bot_mmorpg.plugins.platform_bridge.frame_source import (
        UVCCaptureSource,
        check_source,
    )

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("check", "shot", "read"))
    ap.add_argument(
        "--device",
        type=int,
        default=None,
        help="default: the capture card, found by name",
    )
    ap.add_argument("--model", default="")
    ap.add_argument("--base-url", default=LOCAL_DEFAULT_BASE)
    ap.add_argument("--minutes", type=float, default=10)
    ap.add_argument("--every", type=float, default=2.0)
    a = ap.parse_args(argv)
    if a.device is None:
        try:
            card = find_card()
        except ValueError as e:
            raise SystemExit(str(e)) from None
        print(f"card: {card['name']} (number {card['index']})", file=sys.stderr)
        a.device = card["index"]
    if a.what == "shot":
        out = screenshot(a.device, OUT / "screenshots")
        out.pop("picture")
        print(json.dumps(out))
        return 0
    source = UVCCaptureSource(a.device, owner="mission-watch")
    if a.what == "check":
        print(json.dumps(check_source(source, 60).to_dict(), default=str))
        return 0
    client = OllaBridgeClient(
        GatewayConfig("local", a.base_url, a.model, max_requests=500, max_image_bytes=6_000_000, timeout_s=120)
    )  # fmt: skip
    with source:
        out = watch(source, reader(client), OUT / time.strftime("%Y%m%d-%H%M%S"), a.minutes * 60, a.every)  # fmt: skip
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

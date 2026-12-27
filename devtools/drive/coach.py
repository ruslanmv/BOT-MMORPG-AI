"""Coach mode: the driving network watches the console through the capture card and shows what it would do. The player drives.

    python devtools/drive/coach.py [--model .dev-data/console_lessons/models/first-look/driver.pt] [--minutes 30] [--name "Elgato HD60 X"]

A small window stays on top: LEFT / RIGHT / STRAIGHT and BRAKE, with how sure it is. It presses nothing and keeps no pictures.
With --log, one line a second goes to a file, to compare later with what the player did. Closing the window ends it."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import drive_net as dn  # noqa: E402

CW, CH = 640, 360  # what is read from the card; shrunk to the network's size here


def advice(steer: float, gas: float, brake: float, sure_at: float = 0.25) -> tuple:
    """(word, how sure from 0 to 1) for a steering value from -1 to 1 and gas and brake chances."""
    if brake > 0.5 and brake > gas:
        return "BRAKE", round(brake, 2)
    if abs(steer) < sure_at:
        return "STRAIGHT", round(1 - abs(steer) / sure_at, 2)
    return ("RIGHT" if steer > 0 else "LEFT"), round(min(1.0, abs(steer)), 2)


class Eyes:
    """The card's picture at 10 a second, shrunk; the newest six are kept (now and half a second ago)."""

    def __init__(self, name: str):
        cmd = ["ffmpeg", "-v", "error", "-f", "dshow", "-rtbufsize", "256M", "-i", f"video={name}", "-an",
               "-vf", f"select='not(mod(n,6))',scale={dn.W}:{dn.H}:flags=area", "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]  # fmt: skip
        self.p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)  # fmt: skip
        self.pics, self.alive = deque(maxlen=dn.AGO + 1), True
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        size = dn.W * dn.H * 3
        while len(raw := self.p.stdout.read(size)) == size:
            self.pics.append(np.frombuffer(raw, np.uint8).reshape(dn.H, dn.W, 3))
        self.alive = False

    def two(self):
        return np.stack(list(self.pics)) if len(self.pics) == dn.AGO + 1 else None

    def close(self):
        self.p.kill()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "--model",
        default=str(
            HERE.parents[1] / ".dev-data/console_lessons/models/first-look/driver.pt"
        ),
    )
    ap.add_argument("--name", default="Elgato HD60 X")
    ap.add_argument("--minutes", type=float, default=30)
    ap.add_argument("--log")
    a = ap.parse_args()
    import tkinter as tk

    import torch

    net = dn.network()
    net.load_state_dict(torch.load(a.model, map_location="cpu", weights_only=True))
    device = "cuda" if torch.cuda.is_available() else "cpu"
    net.to(device).eval()
    eyes, steers, end = Eyes(a.name), deque(maxlen=3), time.monotonic() + a.minutes * 60
    log = open(a.log, "a", encoding="utf-8") if a.log else None
    last_log = 0.0

    root = tk.Tk()
    root.title("AI coach")
    root.attributes("-topmost", True)
    root.geometry("360x170+40+40")
    root.configure(bg="black")
    word = tk.Label(
        root, text="waiting", font=("Segoe UI", 40, "bold"), fg="white", bg="black"
    )
    word.pack(expand=True)
    small = tk.Label(
        root,
        text="the AI watches; you drive",
        font=("Segoe UI", 11),
        fg="gray",
        bg="black",
    )
    small.pack()
    colours = {
        "LEFT": "#4fc3f7",
        "RIGHT": "#ffb74d",
        "STRAIGHT": "#81c784",
        "BRAKE": "#e57373",
    }

    def tick():
        nonlocal last_log
        if not eyes.alive or time.monotonic() > end:
            root.destroy()
            return
        pics = eyes.two()
        if pics is not None:
            with torch.no_grad():
                out = net(dn.batch(pics, np.array([dn.AGO]), device))[0]
            steers.append(float(torch.tanh(out[0])))
            gas, brake = (float(v) for v in torch.sigmoid(out[1:]))
            w, sure = advice(float(np.mean(steers)), gas, brake)
            word.config(text=w, fg=colours[w])
            small.config(text=f"sure {sure:.0%}   gas {gas:.0%}   brake {brake:.0%}")
            if log and time.monotonic() - last_log >= 1:
                last_log = time.monotonic()
                log.write(json.dumps({"t": round(time.time(), 2), "advice": w, "steer": round(float(np.mean(steers)), 3), "gas": round(gas, 2), "brake": round(brake, 2)}) + "\n")  # fmt: skip
        root.after(100, tick)

    root.after(100, tick)
    try:
        root.mainloop()
    finally:
        eyes.close()
        if log:
            log.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

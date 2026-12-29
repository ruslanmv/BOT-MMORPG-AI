"""Choose the capture card (Elgato, AVerMedia, ...) once, in Settings.

Lists the PC's video devices by name without opening them (opening could take
a card from another app), ranks capture cards first, stores the player's
choice in the data folder, and tests a device for a couple of seconds through
the same ``UVCCaptureSource`` AutoTeach uses (which takes the shared
capture-card lock, so GamePilot and this app never hold the card at once).

Names come from DirectShow via ``pygrabber`` on Windows; elsewhere devices are
listed by number. Device ranking matches GamePilot's ``capture_card_rank``.
HDMI capture gives video and audio only: nothing here reads controller input.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

# Named console-capture cards rank above generic HDMI grabbers; OBS Virtual
# Camera and webcams rank last. Same lists as GamePilot.
_CARD_STRONG = (
    "elgato",
    "game capture",
    "hd60",
    "4k60",
    "4k x",
    "4k s",
    "cam link",
    "avermedia",
    "live gamer",
    "razer ripsaw",
    "magewell",
)
_CARD_WEAK = ("capture", "hdmi", "usb3", "usb 3", "usb video", "uvc")


def capture_card_rank(name: str) -> int:
    """2 for a named capture card, 1 for a generic HDMI grabber, 0 otherwise."""
    low = (name or "").lower()
    if "obs" in low or "virtual" in low:
        return 0
    if any(k in low for k in _CARD_STRONG):
        return 2
    if any(k in low for k in _CARD_WEAK):
        return 1
    return 0


def device_names() -> List[str]:
    """Names in DirectShow order (the numbers OpenCV uses); empty when Windows can't tell them."""
    if sys.platform != "win32":
        return []
    try:
        import comtypes

        comtypes.CoInitialize()  # each worker thread needs its own; the app lists devices in one
        from pygrabber.dshow_graph import FilterGraph

        return list(FilterGraph().get_input_devices())
    except Exception:  # noqa: BLE001 -- fall back to numbered devices
        return []


def find_card(sel: Optional[Dict[str, Any]] = None, names: Optional[Callable[[], List[str]]] = None) -> Dict[str, Any]:  # fmt: skip
    """The chosen card, found again BY NAME: numbers move when a webcam is plugged in or out.

    Without a saved choice: the best capture card. Never a webcam: that is refused."""
    sel = sel or {}
    index, name = sel.get("device_index"), str(sel.get("name") or "")
    found = list((names or device_names)())
    if not found:  # no names here: only a saved number can be trusted
        if isinstance(index, int):
            return {"index": index, "name": name or f"Video device {index}"}
        raise ValueError("No capture card found by name. Choose it in Settings → Capture card.")  # fmt: skip
    if name and not name.startswith("Video device "):
        same = [i for i, n in enumerate(found) if n == name]
        if not same:
            raise ValueError(f"{name} is not plugged in. Check its USB cable, then press ↻ Refresh in Settings → Capture card.")  # fmt: skip
        return {"index": index if index in same else same[0], "name": name}
    if isinstance(index, int) and index < len(found):
        return {"index": index, "name": found[index]}
    best = max(range(len(found)), key=lambda i: capture_card_rank(found[i]))
    if capture_card_rank(found[best]) == 0:
        raise ValueError("No capture card found. Plug its USB cable into this PC.")
    return {"index": best, "name": found[best]}


def picture_url(image: Any, width: int = 640) -> str:
    """A small JPEG as a data: URL, for the preview in the app. Nothing is written to disk."""
    import base64
    import io

    from PIL import Image

    im = Image.fromarray(image)
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def screenshot(device_index: int, folder: Path, source_factory=None) -> Dict[str, Any]:
    """One full-size picture from the card, saved as PNG on this PC. The first frames of a card are often black."""
    from PIL import Image

    from .frame_source import CaptureError, UVCCaptureSource

    make = source_factory or (lambda i: UVCCaptureSource(i, owner="screenshot"))
    last = None
    with make(device_index) as src:
        for f in src.frames(30):
            last = f.image
            if src.health.report.frames >= 10 and float(last[::16, ::16].mean()) >= 3:
                break
    if last is None:
        raise CaptureError("the card sent no picture")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"card-{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 1000:03d}.png"  # fmt: skip
    Image.fromarray(last).save(path)
    black = float(last[::16, ::16].mean()) < 3
    return {"file": str(path), "width": int(last.shape[1]), "height": int(last.shape[0]), "black": black,
            "tips": [TIPS["black"]] if black else [], "picture": picture_url(last)}  # fmt: skip


def list_video_devices(
    names: Optional[Callable[[], List[str]]] = None,
) -> List[Dict[str, Any]]:
    """Video devices with DirectShow indices kept, best capture card first."""
    found = list((names or device_names)())
    if found:
        devices = [
            {
                "index": i,
                "name": n,
                "rank": capture_card_rank(n),
                "likely_capture_card": capture_card_rank(n) > 0,
                "obs_virtual_camera": "obs" in n.lower(),
            }
            for i, n in enumerate(found)
        ]
        devices.sort(key=lambda d: -d["rank"])
        return devices
    return [
        {
            "index": i,
            "name": f"Video device {i}",
            "rank": 0,
            "likely_capture_card": False,
            "obs_virtual_camera": False,
        }
        for i in range(4)
    ]


def _file(data_root: Path) -> Path:
    return Path(data_root) / "premium" / "capture.json"


def load_selection(data_root: Path) -> Dict[str, Any]:
    try:
        data = json.loads(_file(data_root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"kind": "screen"}
    if not isinstance(data, dict) or data.get("kind") not in ("screen", "uvc"):
        return {"kind": "screen"}
    if data["kind"] == "uvc" and not (
        isinstance(data.get("device_index"), int) and data["device_index"] >= 0
    ):
        return {"kind": "screen"}
    return data


def save_selection(
    data_root: Path, kind: str, device_index: Optional[int] = None, name: str = ""
) -> Dict[str, Any]:
    if kind not in ("screen", "uvc"):
        raise ValueError("kind must be 'screen' or 'uvc'")
    record: Dict[str, Any] = {"kind": kind}
    if kind == "uvc":
        if not isinstance(device_index, int) or device_index < 0 or device_index > 64:
            raise ValueError("device_index must be a small non-negative integer")
        record.update(device_index=device_index, name=str(name)[:120])
    record["saved_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    path = _file(data_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record), encoding="utf-8")
    os.replace(str(tmp), str(path))
    return record


TIPS = {
    "black": "Black picture: is the console on and in the card's HDMI IN? If yes, it is probably HDCP. "
    'The steps are below, under "Black picture?".',
    "busy": "The card is in use by another app (GamePilot, Elgato 4K Capture Utility or OBS). Close it and test again.",
    "open": "The card could not be opened: check the USB cable (a USB 3 port) and that no other app holds it.",
    "low_fps": "Low frame rate: use a USB 3 port (blue or marked SS) for the card.",
}


def test_device(
    device_index: int, frames: int = 45, source_factory=None
) -> Dict[str, Any]:
    """Open the device briefly, read frames, report, release."""
    from .frame_source import CaptureError, DeviceBusyError, UVCCaptureSource

    make = source_factory or (lambda i: UVCCaptureSource(i, owner="settings test"))
    src = make(device_index)
    out: Dict[str, Any] = {"device_index": device_index, "ok": False, "tips": []}
    t0 = time.monotonic()
    try:
        with src:
            last = None
            for f in src.frames(frames):
                last = f
            seconds = max(1e-3, time.monotonic() - t0)
            rep = src.health.report
            out.update(rep.to_dict())
            if last is not None:
                h, w = last.image.shape[:2]
                out.update(width=int(w), height=int(h), picture=picture_url(last.image))
            out["fps"] = round(rep.frames / seconds, 1)
    except DeviceBusyError as e:
        out.update(error=str(e))
        out["tips"].append(TIPS["busy"])
        return out
    except (CaptureError, OSError, ImportError) as e:
        out.update(error=str(e))
        out["tips"].append(TIPS["open"])
        return out
    if out.get("black"):
        out["tips"].append(TIPS["black"])
    if out.get("frames") and out["fps"] < 15:
        out["tips"].append(TIPS["low_fps"])
    out["ok"] = bool(out.get("healthy")) and not out["tips"]
    return out

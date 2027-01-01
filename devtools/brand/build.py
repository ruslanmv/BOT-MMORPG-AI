"""Rebuild the packaged Logo A assets from the approved, unmodified PNG.

From the repo root, run python devtools/brand/build.py with ImageMagick 7,
Open Sans (regular, bold and extra bold), Chromium and Playwright installed.
No network, font downloads or external images are used.
"""

import base64
import shutil
import struct
import subprocess
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
BRAND = ROOT / "assets/images/brand"
WEB = ROOT / "docs/images/brand"
ICONS = ROOT / "src-tauri/icons"
SOURCE = BRAND / "logo-a.png"


def square(size):
    return subprocess.check_output(
        [
            "magick",
            str(SOURCE),
            "-background",
            "none",
            "-gravity",
            "center",
            "-extent",
            "1312x1312",
            "-filter",
            "Lanczos",
            "-resize",
            f"{size}x{size}",
            "-strip",
            "PNG32:-",
        ]
    )


def icons():
    # Keep one square transparent source for the three bundle formats.
    png = {n: square(n) for n in (16, 24, 32, 48, 64, 128, 256, 512, 1024)}
    for size in (32, 128):
        (ICONS / f"{size}x{size}.png").write_bytes(png[size])
    # The same robot as real shapes, for the app windows: sharp at every size.
    for folder in ("tauri-ui/images", "launcher/web/images"):
        shutil.copyfile(BRAND / "logo-a.svg", ROOT / folder / "logo-a.svg")
    for path in (WEB / "logo-a.png", ROOT / "tauri-ui/images/logo-a.png"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(png[128])

    # The Windows directory can contain the exact same PNGs at every size.
    sizes = [n for n in png if n <= 256]
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = len(header) + 16 * len(sizes)
    for n in sizes:
        header += struct.pack(
            "<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(png[n]), offset
        )
        offset += len(png[n])
    (ICONS / "icon.ico").write_bytes(header + b"".join(png[n] for n in sizes))

    apple = {
        b"ic11": 32,
        b"ic12": 64,
        b"ic07": 128,
        b"ic08": 256,
        b"ic09": 512,
        b"ic10": 1024,
    }
    parts = b"".join(
        tag + struct.pack(">I", 8 + len(png[n])) + png[n] for tag, n in apple.items()
    )
    (ICONS / "icon.icns").write_bytes(
        b"icns" + struct.pack(">I", 8 + len(parts)) + parts
    )


def cards():
    image = base64.b64encode(SOURCE.read_bytes()).decode()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        try:
            for path, width, height, scale in (
                (BRAND / "banner.png", 1280, 400, 2),
                (WEB / "share.jpg", 1200, 630, 1),
            ):
                p = browser.new_page(
                    viewport=dict(width=width, height=height),
                    device_scale_factor=scale,
                    offline=True,
                )
                p.set_content(f"""
                    <!doctype html><meta charset="utf-8">
                    <style>
                    body {{ margin:0; height:100vh; display:flex; align-items:center;
                      background:radial-gradient(circle at 17% 48%, #0c303e, #0b1321 23%, #090c15 60%);
                      color:#f7faff; font-family:"Open Sans",sans-serif; white-space:nowrap }}
                    img {{ width:23vw; margin:0 4vw 0 5vw }}
                    h1 {{ font-size:6.8vw; font-weight:800; letter-spacing:-.19vw; margin:0 0 .45vw }}
                    span, h2 {{ color:#2de4ee }}
                    h2 {{ margin:0 0 1.1vw; font-size:3.3vw; letter-spacing:-.08vw }}
                    p {{ margin:0; color:#ffda50; font-size:2.5vw; font-weight:700 }}
                    </style>
                    <img alt="" src="data:image/png;base64,{image}">
                    <section><h1>BOT-MMORPG-<span>AI</span></h1>
                    <h2>Make your own gaming AI</h2><p>Teach it. Train it. Watch it play.</p></section>
                """)
                if not p.evaluate(
                    "document.querySelector('section').getBoundingClientRect().right <= innerWidth * .975"
                ):
                    raise ValueError(
                        "Check that Open Sans is installed before rendering"
                    )
                p.screenshot(path=str(path), **({"quality": 95} if scale == 1 else {}))
                p.close()
        finally:
            browser.close()


if __name__ == "__main__":
    icons()
    cards()

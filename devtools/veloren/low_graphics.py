"""Make Veloren fast enough to play from the picture without a graphics card (dev only).

Changes only the graphics part of the settings file the game wrote itself (start the game once first, then close it):
  python devtools/veloren/low_graphics.py $VELOREN_USERDATA/voxygen/settings.ron
Measured 2026-12-25 on 4 CPU cores, 1280 x 720, WGPU_BACKEND=gl: 15 new pictures a second (full quality: about 1).
"""

import re
import sys
from pathlib import Path

LOW = {
    "terrain_view_distance": "5", "entity_view_distance": "40", "lod_distance": "0", "sprite_render_distance": "30",
    "figure_lod_render_distance": "60", "lod_detail": "80", "aa": "r#None", "cloud": "Flat", "reflection": "Low",
    "fluid": "Low", "lighting": "Lambertian", "particles_enabled": "false", "rain_enabled": "false",
}  # fmt: skip


def low(text: str) -> str:
    for k, v in LOW.items():
        text = re.sub(rf"(\b{k}: )[^,\n]+,", rf"\g<1>{v},", text, count=1)
    text = re.sub(r"shadow: Map\(\(.*?\)\)", "shadow: r#None", text, flags=re.S)
    text = re.sub(r"bloom: On\(\(.*?\)\)", "bloom: Off", text, flags=re.S)
    text = re.sub(r"(upscale_mode: \(\s*factor: )[\d.]+", r"\g<1>0.5", text)
    return text.replace("present_mode: Fifo", "present_mode: Immediate")


if __name__ == "__main__":
    p = Path(sys.argv[1])
    p.write_text(low(p.read_text()))

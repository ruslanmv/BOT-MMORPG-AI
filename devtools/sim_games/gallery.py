"""Make docs/images/models-gallery: each published model on real fresh test frames (dev only).

Downloads the exact published models from Hugging Face (hash-checked) and shows what
they answer on recordings they never trained on, right or wrong.

    .venv/bin/python devtools/sim_games/gallery.py
"""

import sys
import random
from pathlib import Path

sys.path.insert(0, "devtools/sim_games")
sys.path.insert(0, "src")
import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont
import train_from_sim as tfs
from bot_mmorpg.plugins.ai_training import export as ex

GAMES = [  # sim, fresh test run, title, published repo
    ("carracing", "cr-test", "CarRacing — road ahead", "autoteach-carracing-road"),
    (
        "crafter",
        "fac-crafter-crafter-optimize-1212123504-test",
        "Crafter — what am I facing?",
        "autoteach-crafter-facing",
    ),
    (
        "vizdoom",
        "fac-vizdoom-vizdoom-opt-1-test",
        "ViZDoom — where is the monster?",
        "autoteach-vizdoom-monster",
    ),
    (
        "nethack",
        "fac-nethack-nethack-make-1-test",
        "NetHack — what is next to me?",
        "autoteach-nethack-neighbours",
    ),
    (
        "miniworld",
        "fac-miniworld-miniworld-make-1-test",
        "Miniworld — where is the box?",
        "autoteach-miniworld-box",
    ),
    (
        "kaz",
        "fac-kaz-kaz-make-1-test",
        "Knights Archers Zombies — danger?",
        "autoteach-kaz-danger",
    ),
    (
        "lunar",
        "fac-lunar-lunar-make-1-test",
        "LunarLander — where is the pad?",
        "autoteach-lunar-pad",
    ),
    ("highway", "hw-verify", "highway-env — which lane?", "autoteach-highway-lanes"),
    ("metadrive", "md-verify", "MetaDrive — car close?", "autoteach-metadrive-traffic"),
    ("flare", "flare-verify", "Flare — which screen?", "autoteach-flare-screens"),
]
try:
    F = ImageFont.truetype("DejaVuSans-Bold.ttf", 15)
    FT = ImageFont.truetype("DejaVuSans-Bold.ttf", 20)
except OSError:
    F = FT = ImageFont.load_default()
out = Path("docs/images/models-gallery")
tiles = []
for sim, run, title, repo in GAMES:
    from huggingface_hub import hf_hub_download

    d = Path(".dev-data/sims/hf-downloads") / repo
    for f in ("model.pth", "student_manifest.json"):
        hf_hub_download(f"ruslanmv/{repo}", f, local_dir=d)
    model, man = ex.load_bundle(d)  # the exact published model, hash-checked
    classes = man["label_schema"]["classes"]
    h, w = man["preprocessing"]["input_shape"][:2]
    _, rows = tfs.load_rows(sim, [Path(".dev-data/sims/runs") / run], balanced=False)
    rnd = random.Random(7)
    picks = []
    per = max(1, 4 // len(classes))  # two-answer models show two examples of each
    for c in classes:
        cand = [r for r in rows if r["label"] == c]
        cand = cand[len(cand) // 4 :] or cand
        picks += rnd.sample(cand, min(per, len(cand)))
    picks = picks[:4]
    x = np.stack(
        [
            np.asarray(Image.open(r["path"]).convert("RGB").resize((w, h)), np.uint8)
            for r in picks
        ]
    )
    with torch.no_grad():
        p = torch.softmax(
            model(torch.from_numpy(x).permute(0, 3, 1, 2).float().div(255)), 1
        ).numpy()
    TW, TH = 320, 200
    sheet = Image.new("RGB", (TW * 4, TH + 70), (14, 18, 30))
    d = ImageDraw.Draw(sheet)
    d.text((10, 8), f"{title}   (ruslanmv/{repo})", fill=(230, 235, 245), font=FT)
    for i, r in enumerate(picks):
        im = Image.open(r["path"]).convert("RGB")
        sc = min(
            (TW - 8) / im.width, TH / im.height
        )  # fill the tile; pixel art stays sharp
        im = im.resize(
            (int(im.width * sc), int(im.height * sc)),
            Image.NEAREST if sc > 1.5 else Image.LANCZOS,
        )
        sheet.paste(im, (i * TW + (TW - im.width) // 2, 40 + (TH - im.height) // 2))
        k = int(p[i].argmax())
        ok = classes[k] == r["label"]
        d.text(
            (i * TW + 8, TH + 46),
            f"AI: {classes[k]} {int(p[i][k] * 100)}%  {'✓' if ok else '✗ ' + r['label']}",
            fill=(110, 231, 160) if ok else (255, 120, 120),
            font=F,
        )
    sheet.save(out / f"{repo}.jpg", quality=85)
    tiles.append(sheet)
    print(repo, "ok", len(picks))
W = max(t.width for t in tiles)
grid = Image.new("RGB", (W, sum(t.height for t in tiles)), (14, 18, 30))
y = 0
for t in tiles:
    grid.paste(t, (0, y))
    y += t.height
grid.save(out / "all-models.jpg", quality=80)
print("all", grid.size)

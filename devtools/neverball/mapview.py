"""Draw the player's map of a level from above, with the way the ball rolled: python mapview.py MAP PATH OUT.png (MAPOUT=…, PATHOUT=1 2>PATH)"""

import sys

from PIL import Image, ImageDraw

rows = [x.split() for x in open(sys.argv[1])]
ox, oz, cell = next(
    (float(r[1]), float(r[2]), float(r[3])) for r in rows if r[0] == "o"
)
W = max(int(r[1]) for r in rows if r[0] in "fw") + 1
H = max(int(r[2]) for r in rows if r[0] in "fw") + 1
k = max(1, min(900 // W, 900 // H))
im = Image.new("RGB", (W * k, H * k), (20, 20, 30))
d = ImageDraw.Draw(im)
top = max([float(r[4]) for r in rows if r[0] == "f" and float(r[4]) < 1e8] or [1])
for r in sorted((r for r in rows if r[0] in "fw"), key=lambda r: float(r[3])):
    x, z, v = int(r[1]) * k, int(r[2]) * k, float(r[4])
    c = (
        (90, 40, 40)
        if r[0] == "w"
        else (90, 90, 90)
        if v > 1e8
        else (int(40 + 200 * v / top), 200 - int(120 * v / top), 120)
    )
    d.rectangle([x, z, x + k - 1, z + k - 1], fill=c)


def at(x, z):
    return ((float(x) - ox) / cell * k, (float(z) - oz) / cell * k)


pts = [at(*x.split()[1:3]) for x in open(sys.argv[2]) if x.startswith("p ")]
if len(pts) > 1:
    d.line(pts, fill=(255, 255, 255), width=1)
    d.ellipse(
        [pts[-1][0] - 4, pts[-1][1] - 4, pts[-1][0] + 4, pts[-1][1] + 4],
        fill=(255, 255, 0),
    )
for r in rows:
    if r[0] == "g":
        x, z = at(r[1], r[2])
        d.ellipse([x - 6, z - 6, x + 6, z + 6], outline=(0, 0, 255), width=3)
im.save(sys.argv[3])

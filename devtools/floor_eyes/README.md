# Floor eyes: see the ground, paths and rocks (owner's idea, 2026-12-29)

"The AI is not watching the floor and find paths like Google Earth." The owner's own first version is `versions/0.01/0-Way-Identification.ipynb` (2022):
the path found with fixed colour limits, one set for day and one for night.

Two ways to see the ground, both tested offline on recorded runs (private, never in git):
- **From above:** the small map draws a path, water and, as thin dark lines, the edges of rocks and cliffs. Until now only path and water were read.
- **From behind her:** colour the floor in the game picture. The small map of the same moment teaches it, nobody labels anything.

## Rule, written before any number was seen (2026-12-29)
Recorded runs with pictures twice a second and "got stuck within 2.5 s". In order of time: the first half to choose with, the second half used once.
Only moments when she walks (a key is held, the walking screen is there). Runs are never split.
1. **Lines on the map** help when, on the second half, they tell "stuck soon" with AUC 0.70 or more and the lower end of the 95 % range (runs drawn again) is above 0.60.
2. **They go into the explorer (off by default)** when besides at least 40 % of the stuck moments are found with at most 15 % false alarms, limit chosen on the first half.
3. **Floor in the picture:** path pixels on the second half, against the small map, AUC at least 0.05 above the best fixed colour rule.
Not passed is written down as not passed.

## First half, 2026-12-29: the lines of the map do not steer
- Straight from the map picture: AUC 0.54. Her blue arrow hides the 9 pixels around her and she walks about 1.3 pixels a second, so the rock was always hidden.
- From a picture taken earlier, further away: 0.63 (0.56 to 0.71). But **behind** her the lines score the same (0.65): they say "a rocky area", not "the rock is there".
- One map pixel is several steps. Boulders, houses and trees are not on this map. **Stopped here, not passed; the second half was not used for this.**

## Floor in the picture: her feet are the teacher (written before training)
A small ready-made picture network (MobileNetV3-small, ImageNet, already used by us) gives numbers for 56 x 32 places of the picture. A small head learns from
places near her feet only, and is then used on the whole picture:
- **path / no path:** the ground beside her feet, while the small map (a picture where her arrow is elsewhere) shows a road under her / no road within 3 pixels;
- **free / closed:** the places just above her head's way ahead, while she walked on well / got stuck within 2.5 s, camera within 30 degrees of her way.
Trained on the first half of the runs, the last fifth of it to choose. Second half once:
- rule 3 above for the path (AUC beside her feet, at least 0.05 above the best fixed colour rule chosen on the first half);
- **free / closed is worth connecting** when the AUC for "stuck soon" is at least 0.80 with a lower end above 0.70, and at least 60 % found at 15 % false alarms.

**Before the test:** on the choosing runs path 0.777 (fixed colour 0.537), closed 0.958. Too good to believe: often she already stands at the wall. So the first moment of each
time she gets stuck is counted alone too, and that number decides about connecting it (same limits: 0.80, and 60 % found at 15 % false alarms).

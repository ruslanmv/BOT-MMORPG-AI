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

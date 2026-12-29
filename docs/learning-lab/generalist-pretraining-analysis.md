# Analysis: a generalist "walking + camera" model pre-trained on public gameplay data (2026-12-29)

Idea (owner, via another assistant): keep AutoTeach as it is; add a second path that first learns general movement and camera control
from large public datasets, then adapts to one game with little data. First test: BASALT Minecraft, evaluated on Luanti.

## The datasets (checked on the web, 2026-12-29)
| Dataset | Size | Actions | Licence (as stated by the authors) | Notes |
|---|---|---|---|---|
| MineRL BASALT demonstrations (BEDD) | 26 M image-action pairs, 14,000 videos | all keys + mouse (pitch, yaw) | "All data is under the MIT license" (BEDD paper); code MIT | hosted as JSONL + MP4 on an OpenAI server; evaluation set on Zenodo 10.5281/zenodo.8021960 |
| OpenAI VPT contractor data | part of the above family | keys + mouse | repository MIT; the licence of the recordings themselves was NOT confirmed | check before use |
| Open P2P (Player2 / Elefant AI) | 8,300 h, ~600 M image-action pairs, 40+ games, 20 FPS | keys + mouse, some text | "released under open licenses" (authors); HF `elefantai/p2p-full-data`, page not opened | game pictures still belong to the game makers |

## Fit with what we measured
- Our own student 1 (walking from the picture) only beat "never turning" after the timing fix (0.169 vs 0.174): copying our
  teacher is hard because the teacher decides from its MAP. Human players in BASALT/P2P decide from the PICTURE, which is exactly what a
  picture-only student can learn. This is the strongest argument for the idea.
- Transfer already showed up once: the Luanti wall eyes reached AUC 0.902 on Genshin with no Genshin data.
- Risk: Minecraft's look (blocks) is far from Genshin's; it is close to Luanti. So the first test belongs on Luanti, as proposed.

## Proposed experiment (small, falsifiable)
1. Download a BASALT subset (about 5 GB: a few hundred videos of FindCave / MakeWaterfall walking; JSONL actions).
2. Convert to our walking-lesson format (picture now + 0.5 s before, 160x90; labels: forward, jump, camera yaw), the same network as
   devtools/veloren/picture_lesson.py so speed stays as today.
3. Train two walkers with the same budget: A from scratch on our small Luanti lesson data; B pre-trained on BASALT, then the same Luanti
   data. (Optionally C: BASALT only.)
4. Evaluate on NEW Luanti worlds that neither saw (BOT session's Luanti runner): distance without getting stuck, recoveries, falls,
   camera smoothness. Paired seeds, rule fixed before the test (compare_runs.py).
5. Pass if B beats A with the same or less Luanti data. Then a P2P subset (Minecraft + GTA) and an adaptation step for Genshin.

## Who does what (owner's division of 2026-12-29)
PC: download, conversion, GPU training, offline numbers. BOT session: Luanti worlds and the live comparison (the PC plays no other games).

## Needs the owner's yes
- Downloading the BASALT subset (about 5 GB) from OpenAI's server onto the PC (E: has ~13 GB free, H: or F: when plugged in).
- Use is research and personal: the recordings' pictures belong to Minecraft's makers; no model trained on them is published without
  checking the licences again.

## First result (2026-12-29, basalt_walk.py, GPU)
55 FindCave recordings (2.05 GB, H: only had room for that), 37,677 pictures at 10 a second, 8 epochs, the 160x90 Veloren walking network.
Players hold W 86 % of the time. On the unseen recordings: turn error 0.158 against 0.128 for never turning = NOT better; direction of big
turns right 0.558 (chance 0.5).

Reading: copying a human's camera turn from two small pictures half a second apart is too hard for this small network with this little
data; humans also look around a lot without walking that way. Before the Luanti comparison is worth running, one of these should change:
more data (F: needed), larger pictures, a longer history, or a target the picture can tell better (keep walking vs stuck, the way the
player actually goes over the next seconds instead of the camera). The proven route is OpenAI's own VPT foundation model (trained on
70,000 hours): use it as the starting network instead of our tiny one. Nothing is sent to the Luanti test yet.

## VPT foundation model, no training of ours (2026-12-29, vpt_check.py)
OpenAI's foundation-model-1x (71 M parameters, 284 MB; code MIT from minerllabs/basalt-benchmark; its extra packages kept apart from
the app in H:/botmmo/basalt/pydeps, MineRL replaced by a one-line stand-in). The same 11 unseen FindCave recordings, 9,042 ticks, fed
frame by frame at 20 a second with its memory:
- presses forward like the player on 92.7 % of the ticks (players hold W about 86 % of the time, so "always forward" would get ~86 %);
- on 3,000 ticks where the player clearly turns the camera, VPT turns the same way 63.2 % (our small network 55.8 % on half-second
  turns; chance 50 %). Not the identical measure, but the same recordings.

Reading: the big pre-trained model has learned something general that our small network could not learn from 2 GB. Next experiment:
VPT as a FROZEN picture backbone with a small head on our own tasks (Genshin stuck_2s with the area split; Luanti walking with the BOT
session), against the same head on a backbone without pre-training.

## VPT as frozen eyes for Genshin walls (2026-12-29, vpt_eyes.py)
Same data and rule as run 2 of the wall eyes: 9,549 pictures, test areas 18/42/46 (1,826 pictures, 91 stuck), calibration areas at 6 %.
VPT's picture part (ImpalaCNN, 1,024-number description, frozen, no memory) + the same small head:
| Backbone | found | false alarms | AUC |
|---|---|---|---|
| VPT with OpenAI's training (Minecraft only) | 0.780 | 0.108 | 0.931 |
| The same network, random weights | 0.593 | 0.093 | 0.853 |
| Today's deployed Genshin eyes (run 2, for scale) | 0.934 | 0.085 | 0.968 |
Reading: OpenAI's Minecraft training transfers to Genshin pictures: +0.078 AUC and +19 points of found over the same network without
it, with no Genshin picture in VPT's training. It does not beat the eyes trained on Genshin itself. One split, 91 test positives.
Next useful step: fine-tune the VPT backbone a little (lower layers frozen) on the training areas, with the same 6 % rule.

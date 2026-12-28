# One dataset per skill, one small model per skill (design, 2026-12-28)

**Status: the store is built and tried (end of this page); the rest is a proposal.** Asked for by the owner: use recordings well, train
each new skill on its own, then plug it into the main AI. The data may live in a private Hugging Face dataset or on a big drive.

## The idea
```
 one recording ──► cut once per skill ──►  dataset "wall-ahead"  ──► small model ──► its own test ──► plugged in
 (video + log,                             dataset "enemy"       ──► small model ──► its own test ──► plugged in
  stays on the PC)                         dataset "edge", ...   ──► small model ──► its own test ──► switched off (failed)
```
A new skill never retrains the others. A skill that fails its test is simply left out. The same recording can feed many skills.

## 1. The store: same folders everywhere
A dataset is a folder. The folder is the same on Hugging Face and on a drive, so either can replace the other.
```
<store>/<game>/<skill>/
  dataset.json              what it is: question, labels, picture size, who made the labels, rights ("private" or "free game")
  v3/manifest.json          every shard with its sha256 and counts, the split, the source recordings (names only)
  v3/train/000.tar          pictures and answers in pairs: 0001.jpg + 0001.json (WebDataset format)
  v3/test/000.tar
```
- **A version is never changed.** New pictures make v4. A model says exactly which version it learned from.
- **Two places behind one small interface** (`list`, `get`, `put`): `folder` (a USB drive, SSD or hard disk) and `hf` (a private
  dataset). Training always reads from a local copy, checked by sha256, so it also works without internet.
- **Tar files, not loose pictures.** Hugging Face advises fewer than 100,000 files in a dataset; one tar of about 1 GB is one file.
- **No extra cost:** the owner's PRO plan includes 1 TB of private room for the whole account (269 GB used on 2026-12-28); above it
  Hugging Face charges. A free account has 100 GB. `put` adds up everything private first and refuses above 700 GB (free: 80 GB).
  Videos never go up: only the small cut pictures.

| | Drive | Private Hugging Face |
|---|---|---|
| Best for | videos, everything big | small pictures, sharing with the cloud session |
| Room | as big as the drive | 1 TB with PRO, 100 GB free |
| If it breaks | gone, unless copied | safe |

Suggestion: the drive is the main place, Hugging Face the second copy for those skills whose pictures may leave the PC.

## 2. The split comes first and never moves
Pictures from one walk look alike. So whole recordings, and where possible whole areas, go to train or to test, by the hash of the
name (as `outdoor_obstacles/genshin_train.py plan` does). A recording in the test part of one skill stays in the test part of
**every** skill, so a joint test later is still honest. A new version may add to the test part and never takes from it.

## 3. The model: small eyes, one fast decision
```
 picture ─► enemy eyes ─┐
         ─► wall eyes  ─┤►  what she knows now  ─►  decision (survive > fight/flee > explore) ─► keys
         ─► edge eyes  ─┘   (one shared list)
```
- Each skill is a plug: `skill.json` (input size, output names, how sure it must be, dataset version, test result, milliseconds) and
  its weights. The app loads the plugs that passed. This is how the enemy, wall and chest eyes already work; only the file is new.
- **Limit: 50 ms for all eyes together** on the player's PC. Slow ones look less often.
- **Later, only if they get too slow:** one shared trunk with a small head per skill. The trunk is frozen, so a new head cannot
  damage an old one. A shared trunk has to beat the separate models in the same tests before it replaces them.

## 4. A new game
A new game is a new folder with the same skills. It starts from the weights of the most similar game and needs fewer pictures of its
own. That has to be measured per skill: with and without the head start, on the same test part.

## 5. Two tests before a skill is used
1. **Alone:** on its own test part, once, with a rule written before.
2. **Plugged in:** the whole AI with and without it, in the same practice worlds. A good eye can still make the player worse.

## What stays private
- The default for a commercial game is the drive on the owner's PC. Its pictures go to a private dataset only after the owner has
  said yes for that game. They are never public, and models of those games are never published.
- Before any upload: the player's number at the bottom, chat and names are blacked out, and a sample is looked at by a person.
- The app itself uploads nothing by itself. For players this is a setting that starts switched off.

## In which order
| Step | What | Done when |
|---|---|---|
| 1 | The folder store, `dataset.json`, split and version check | "wall ahead" from the PC's recordings is stored on the USB drive and trains from there |
| 2 | `skill.json` for the eyes that exist | the explorer loads them from there and its runs are the same as before |
| 3 | The private Hugging Face store, with a free game first (Luanti) | the same training gives the same result from both places |
| 4 | The next skills: enemy, edge, chest | each has its two test results |
| 5 | The place to choose in the app's settings, next to "Recordings" | tested by a person without help |

## Tried on 2026-12-28
Steps 1 and 3 work: `devtools/feature_data/store.py` (tests: `tests/test_feature_store.py`). 232 training pictures of three free Luanti
worlds went to the private dataset `ruslanmv/bot-mmorpg-ai-skills` and back: every file the same, a stranger gets "401", and the
trainer reads the downloaded copy. Far too few pictures for a useful model; that was not the question. The owner allowed the small
Genshin training pictures there too (same day): private places painted black first, never videos, never public.

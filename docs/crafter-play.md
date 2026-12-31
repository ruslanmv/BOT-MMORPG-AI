# Crafter · make the first pickaxe

[Download the public player](https://huggingface.co/ruslanmv/autoteach-crafter-play/resolve/c63a9e7ebab0e8a89f3f41e943451ab9fdf0da36/player.zip?download=true)
or open the [model card and both tutorials](https://huggingface.co/ruslanmv/autoteach-crafter-play).
See the [playable model factory](playable-model-factory.md) for standalone
verification and the separate action imitation experiment.

## Rule written before training, 31 December 2026

A separate **hybrid** player for the local Crafter 1.8.3 environment. The existing
facing classifier stays unchanged. Learn a small tile classifier from rendered
64 × 64 RGB observations. A fixed planner uses its predictions, action history
and the wood count to find trees, collect wood, place a table and craft. Only
the training labeler can use the world map. Only the evaluator sees achievements.
The game runs locally with the default map, view, time of day, enemies and damage.
There are no keyboard events or network services.

- Train on seeds 12501–12532. Tune on those worlds only. Validate on 13501–13520.
- Final worlds 14501–14540 are reserved. Each run starts in a new environment on its
  first reset. All three controllers get the same 40 seeds and up to 300 actions.
- A success means Crafter awards `make_wood_pickaxe` before death within that limit.
  Count deaths and timeouts as failures. Report the number of successes, deaths,
  median steps on successes and mean steps with failures charged the full 300.
- Compare with uniform random actions and a blind gatherer. The gatherer alternates
  movement and interaction, keeps its direction with probability 0.7, and uses the
  same wood-count rules to place the table and craft. Seed its random stream per world.
- **Pass** requires at least 32 successes out of 40 and at least four more than the
  stronger baseline. Validation requires 16 out of 20 and a margin of two.
- Freeze the controller, evaluator and weights by SHA-256 before the one final run.
  No tuning, exclusions or retries on final worlds. After infrastructure failure,
  retain every completed result and resume only missing trials with the same hashes.
  Any playback or evidence capture uses a separate demonstration seed (15501).

A pass certifies this one recipe. It does not certify general survival, approve
an upload, or count as a new release. Models, logs and video stay outside Git.

## Freeze before the final test

Training used 57,078 labeled tiles from 32 training worlds. Validation passed.
- hybrid reached 19/20.
- blind reached 11/20.
- random reached 0/20.

Frozen SHA-256 values and dependency versions are in [freeze.json](../devtools/crafter/freeze.json).

- weights `10a8a2b34b7fc31d33c45287df28081e3c601fb431d57f287599119a3bc101f8`
- controller `ab378d144eb2aa980711132af7c979c5b914785cbad95b31cd3295cf9af4db4a`
- trainer `df936ce6a0525478be472c0f513d9b6849aa3749e16cc325ba0526a3fe53d0ab`
- evaluator `aae4e9387cbc7b79c109e0462b1a5db775e4945b42b625b1ff015254638d660b`

## Result on the 40 reserved worlds

**PASS.** The player made its first wooden pickaxe in 40 worlds, 18 more than
the stronger baseline. All 120 trials counted. [Frozen scores](crafter-results/summary.json)
include the exact seeds and hashes. The median includes successful trials only.
Each failure costs 300 actions in the mean.

| Controller | Successes | Deaths | Timeouts | Median actions | Mean with failures |
|---|---:|---:|---:|---:|---:|
| Hybrid | 40 | 0 | 0 | 16 | 25.575 |
| Blind gatherer | 22 | 18 | 0 | 114 | 190.3 |
| Random actions | 0 | 39 | 1 | — | 300 |

Two successes took 174 and 168 actions. On validation, one hybrid player died
in world 13519. Zero deaths in the final sample gives no guarantee of safety.
Each trial ended as soon as the recipe succeeded.

The model learns three classes (open, blocked and tree) from the colour and
brightness of each visible 7 × 7 pixel tile. It fits 63 coefficients by
class-balanced ridge regression. Breadth-first search finds a path through
visible open tiles. Rules handle collecting wood, placing the table and
crafting. The inventory input is the wood count. The comparison measures this
combination of perception and planning, without isolating their individual effects.

## Reproduce the setup and review the evidence

Use an isolated Python 3.12 environment. The game and its dependencies are installed
separately. From the repository root on Linux, use the following commands for a
fresh training and validation experiment only.

```bash
BOTMMO_DEV=1 python3.12 devtools/play/install_game.py install crafter --with-player
source .dev-data/games/crafter/venv/bin/activate
export PYTHONPATH=src
python -m devtools.crafter.train --out .dev-data/new-study/model
python -m devtools.crafter.evaluate validation --root .dev-data/new-study
```

The one final run is complete. Do not run these final seeds again. Reviewers
can rebuild the ZIP contents from the archived model, validation and final
directories without running new trials. The bundle command checks the freeze,
logs and both verdicts. Use an empty output path. The private demo requires
FFmpeg, uses demonstration seed 15501 and slows each observation to two seconds.

```bash
python -m devtools.crafter.bundle --root .dev-data/crafter --out .dev-data/Crafter-player
python -m devtools.crafter.demo --model .dev-data/crafter/model --out .dev-data/crafter-demo
```

The ZIP includes instructions for Windows and Linux, the runtime, a plain JSON
model in the store's `model.pth` slot and the trial records. The simulator is
installed by the user. Keep publication decisions separate through the
[video release review](video-release-filter.md).

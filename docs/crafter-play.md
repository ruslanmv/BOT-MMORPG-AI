# Crafter · make the first pickaxe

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

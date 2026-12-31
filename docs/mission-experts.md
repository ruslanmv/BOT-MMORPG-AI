# Should we share one model across missions?

Start with [the preregistered rules](mission-experts-task.md).
This is a private research benchmark, separate from the Play catalog.

## What changes in the factory

The current player already sees a 3×3 grid and knows which mission was
requested. The new player shares the image encoder, projection and temporal
memory. A small action layer for each mission chooses between the same nine
commands. The mission selects the layer. The gate has no weights of its own.

| Stage | What to keep | What to verify |
|---|---|---|
| Teacher | One reliable behavior per objective | Check all objectives before recording. Never expose the referee's state at inference. |
| Lessons | One pool of observations with mission, action and episode identity | Label the picture before the action. Keep other missions unlabeled. A takeover updates both visual history and the cooldowns of the executed move. |
| Training | Equal numbers of clips from each mission in a joint update | Compare the heads against a matched single layer. Save independent controls too. |
| Play | One mission choice, one neural suggestion, the existing rules last | Recheck completion in the game and repeat with random suggestions. Tally help, retries, falls and budget breaches. |
| Release | A data-only neural student and a tested app adapter | Verify a clean download and Play without the teacher. Check distribution rights and review footage before publishing. Count the game once. |

A shared training pipeline is useful across games. Whether **weights** transfer
is a separate experimental question. An action head for a different game also
needs its own observation and control contract. Crafter and MiniGrid can keep
their small neural players until a matched trial shows that a larger model helps.

## Why this order

The [Luanti comparison](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/e3e5471d719f0d9959397b562d43a82b97000305/docs/experts-design.md)
found that jointly taught wall and edge detectors kept nearly all of their
ranking accuracy at 48% of the two-network inference time. Adding an edge
detector after freezing wall-only features lost 0.032 AUC. Water lost only
0.005 on a broader base. That makes joint learning a strong starting point,
with a new check for each added skill. It gives no guarantee for action
selection, or for a different renderer.

Keep the following decisions independent.

1. **Specialization.** Test the action layer change first. The original v2
   backbone has already seen all three objectives. Its convolutions stay fixed
   in this test, so it cannot tell us whether end-to-end retraining helps.
   The per-task models also start with those same shared visual features.
2. **Longer memory.** Keep the causal TCN for this test. Count failures that
   follow a hidden pickup, a turn, a blocked route or a monster wind-up before
   proposing a larger memory. Checking one picture versus fifteen here does
   not answer how often a racing player should act.
3. **Map.** For navigation, store observations, recent attempts, timestamps and
   confidence. An unsuccessful step may mean a moving enemy or an uncertain
   position. Decay the evidence and require repeated failures before closing
   a route. Compare map on/off on new layouts while keeping the learned player
   and action frequency fixed. The map can be wrong even when its stored
   history is exact.
4. **Gate.** Use the stated mission when it is available. If activities can
   overlap, log disagreements and measure how often switching is needed.
   Consider a learned router only after collecting labeled transitions.
   Keep the final limits outside the neural network.
5. **Evidence.** Report all seeds and pair wins and losses by world.
   A fast three-output read is useful for simultaneous detectors. A player
   choosing one mission normally needs only one read, so measure that too.

## Reproduction for authorized research

Use a CPU PyTorch environment with torchvision and NumPy. From the repository
root, make the source package available with `PYTHONPATH=src`. Restore the two
reference checkpoints listed in the protocol from the private model archive.
Copy each `models/<first 16 hash digits>/model.pt` to an external working
directory as `<first 16 hash digits>.pt`. The loader checks the entire hash.
Use the archive revision recorded with the results. Only use the following
commands for a newly authorized comparison with unused IDs. Leave consumed
IDs and all reserved finals alone.

```bash
python -m devtools.mission_experts "$RUN"
python -m devtools.mission_experts_check freeze "$RUN"
# Commit the source and freeze file before the one-time check.
python -m devtools.mission_experts_check check "$RUN"
```

The check refuses to overwrite an existing result directory. Exit 1 with a
complete summary records a missed gate. A missing summary indicates an
incomplete comparison. Never erase a partial attempt to improve the score.
For routine verification use these tests instead.

```bash
python -m pytest -q tests/test_mission_experts*.py tests/test_mission_batch.py \
    tests/test_mission_alignment.py tests/test_mission_manager.py tests/test_mission_pixels.py
```

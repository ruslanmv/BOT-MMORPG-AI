# A neural player learns from a script

## Plan before training

Goal for these two private candidates: the script supplies demonstrations and
a comparison score. A separately loaded neural network must choose every
action in play. No scripted fallback, route files, replay, reward, seed or
teacher action enters inference. No shipped scripts or executable downloads.
Keep the previous players and every old holdout untouched.

Use a separate CPU MLP per game. Apply a shared hidden layer of 32 tanh units
to each candidate's features and learn a scalar score. Train from a fixed
initialization (seed 73) with Adam on cross-entropy over candidate controls.
Use only demonstrations for training. Check agreement on the training data
and run the saved model on development worlds. The network must be able to
select all actions and fit at least 95% of the recorded choices. Record any
development changes before freezing. Use only free, local simulations.

* Crafter 1.8.3 uses the verified pre-action wood recordings from 12501–12524
  and terrain coefficients from the original player. The network sees
  features from the current RGB view, inventory and visit history.
  Worlds 12525–12532 diagnose imitation only. Development 16501–16504.
  On **19501–19520** compare the reloaded student, the original teacher,
  blind gathering with recipe and random on copies of the same initial world.
  A win means a wooden pickaxe while alive within 300 actions. Keep the
  previous student practice bar of at least 16/20, within two wins of the
  teacher or better and at least two above the stronger simple baseline.
* MiniGrid 2.3.1 DoorKey uses full symbolic maps and distances. Collect the
  scripted moves in 8×8 rooms 301–340. Development 341–350. Evaluate separately
  in **8×8 rooms 701–740** and **16×16 rooms 801–840**. All three players
  (student, script, random) use the same seeds and five available actions.
  Reach the goal within 100 actions. Each size must pass 32/40 or more
  and beat random by at least eight wins. No retraining on larger rooms.

Commit the exact source and weight hashes before the single fresh evaluation.
Preserve all failures, charge timeouts and deaths the full budget and report
wins and mean charged steps. Keep demonstrations (19581 and 881) separate.
These checks qualify a private preview only. Neither passing nor matching the
teacher authorizes replacing a public player. Keep weights and trial logs on
private Hugging Face storage, never in the code repository.

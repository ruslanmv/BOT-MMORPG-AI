# MiniGrid DoorKey

- **Short:** A model trained in 8×8 rooms solved 40/40 new small rooms and 40/40 larger ones with a full map.
- **Who:** chatgpt
- **Game:** MiniGrid
- **Question:** Does the same action learner work with a different encoder and controls?
- **Result:** helped
- **Evidence:** practice
- **Numbers:** 709 decisions over 40 training worlds. Script tied on both sizes. Random solved zero.
- **Rule first:** yes
- **Proof:** docs/minigrid-ranker-task.md and devtools/minigrid/pilot.py
- **Learned:** Shared training code works with a new symbolic view. No vision weights transferred.
- **Next:** Test the limited view with memory and new rooms.

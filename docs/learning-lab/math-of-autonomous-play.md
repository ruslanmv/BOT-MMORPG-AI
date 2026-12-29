# The mathematics of autonomous play: is it solvable, and what structure makes it so (2026-12-29)

The owner's question: before improving algorithms, write down the problem mathematically, decide whether "an AI that plays games by
itself" is solvable, and design the structure that exploits the game's determinism while coping with partial observability.

## 1. The general problem: a POMDP
A game, seen through the screen, is a partially observable Markov decision process
  M = (S, A, O, T, Z, R, gamma)
- S: the true game state (world, character, enemies, timers), never seen directly;
- A: key and mouse actions; O: screen pictures;
- T(s' | s, a): how the game moves on; Z(o | s): what the screen shows of a state; R: what we want (new ground, items, no deaths).
The agent only has the history h_t = (o_0, a_0, ..., o_t). An optimal policy acts on the belief b_t(s) = P(s | h_t), updated by
  b_{t+1}(s') ∝ Z(o_{t+1} | s') · Σ_s T(s' | s, a_t) b_t(s).

**Solvability in general: no.** Finite-horizon POMDP planning is PSPACE-complete (Papadimitriou & Tsitsiklis 1987); the infinite-horizon
question is undecidable (Madani, Hanks & Condon 1999). Determinism does not save the general case: deterministic POMDPs are still
hard to plan in. So "play any game optimally" is not a solvable goal. But that is not our goal.

## 2. Our goal is narrower, and that changes the answer
We want bounded tasks: walk to a place, explore new ground, stay alive, fight weak enemies, open chests. For these the state factors:
  s = (p, m, h, e)   p: pose (place on the map + camera angle)   m: the static world (walls, cliffs, water, roads)
                     h: own status (health, stamina)            e: dynamic things (enemies, items, chests)
and the game gives us three strong regularities:

**(D) Determinism of the static world.** m does not change. Walking is (almost) deterministic: p' = f(p, a) when the way is open, p' = p
when blocked. So every failed attempt is *exact* information: blocked(p, a) = true, forever (until the area is left).
**(L) Localisation from the HUD.** The small map gives p up to a small error (our minimap matching), so the pose part of the belief is
nearly a point: b(p) ≈ δ(p − p̂).
**(F) Locality.** What decides the next seconds is local: the terrain in front (m near p), the nearest enemies (e near p), h.

With (D)+(L) the hard POMDP collapses into an **online mapping and planning problem** on a graph that becomes known by walking:
- the unknown part of the belief is only the map m, stored as a graph G_t of places and edges (open / blocked / unknown);
- an edge is resolved by one try (D), so the map belief is updated without noise by contact, and with noise by the eyes;
- exploring an unknown graph whose edges are revealed on contact is solvable: depth-first exploration visits every reachable place
  with at most 2|E| moves (classic online graph exploration, e.g. Deng & Papadimitriou 1990; Kalyanasundaram & Pruhs on competitive
  exploration), i.e. a constant factor of the best possible, without any learning.
**So the narrowed goal is solvable**, with guarantees for the exploration part, as long as (D), (L), (F) hold well enough.

## 3. Where partial observability still bites, and how to compensate
| What is hidden | Compensation (structure) | Our component |
|---|---|---|
| Which way ahead is walkable before touching it | a traversability model P(open | picture, direction) — a learned prior over edges, corrected by contact | wall eyes (way eyes), VPT backbone |
| Cliffs (falling is not a cheap try) | a safety constraint: P(fall | o, a) ≤ δ before committing (constrained MDP); unknown means not walked | edge eyes (not passed yet) |
| Enemies out of view | a second observation channel: the red marks give the bearing of enemies that noticed her | mobs.py, levels.py |
| Where she is after a teleport or a lost minimap | relocalise before acting; actions are blocked while b(p) is wide | the explorer's "place sure" checks |
| Long-range layout | the big map as a coarse prior on G (roads, water) | bigmap.py / map_goal |
| What the camera does not show | sensing actions: turning the camera is an action that buys information (active perception) | forward-facing camera |

## 4. The structure, as one algorithm
  1. Localise: p̂_t from the minimap (L); if uncertain, only sensing actions.
  2. Update the map G_t: walked edges open; failed tries blocked (D), never retried from the same place and direction;
     eyes give priors for unknown edges.
  3. Choose a goal: frontier with the best expected value per second
        V(goal) = E[new ground] · P(reach) − cost(time, risk),  P(reach) from the edge priors along the path.
  4. Plan on G_t with A* / Dijkstra (deterministic edges: exact shortest paths on the known part).
  5. Execute with a local controller (learned: imitation / the student), checking the safety constraint every step.
  6. On failure: mark the edge blocked, keep the detour direction, re-plan (2-4). Repeating a failed (place, direction) is a bug by (D).
  7. Options (skills) for local tasks: fight one weak enemy, open a chest, pick up items, heal — each with its own stop rule.

## 5. What this predicts about our results so far
- The 188 "the way off a rock led into the next" incidents violate step 6: under (D) they should be ~0 once a failed (place,
  direction) is remembered. A cheap fix with a guarantee, worth more than any new network.
- Student 1 failed to copy turns because the teacher's turns come from G_t and the goal (steps 3-4), which the picture does not
  contain. By the structure above, the student should learn step 5 only (local control toward a given goal direction), not the planner.
- The wall eyes are the right object (P(open | picture, direction)); their job is a prior for step 2, not a steering rule on their own.
- VPT's gain on Genshin (AUC 0.853 → 0.931) is a better prior for unknown edges: transfer helps exactly the part that is hidden.

## 6. Measurable consequences (to test the theory)
| Quantity | Prediction under the structure |
|---|---|
| repeated failures at the same (place, direction) | 0 (determinism) |
| coverage per minute | within a constant factor of the best path once G_t is used |
| deaths per hour | ≤ the safety bound δ chosen for falls and fights |
| moves per new place | bounded (≤ 2 per edge for depth-first exploration) |
| localisation error | small and bounded; large errors only after teleports, followed by relocalisation |

## 7. Verdict
- General autonomous game playing (any game, optimal): not solvable (PSPACE / undecidable).
- Our goal (open-world walking, exploring, surviving, simple tasks in games with a static world and a minimap): practically solvable,
  because determinism turns tries into exact map knowledge and the minimap removes most of the pose uncertainty. What remains is a
  learned prior for unseen terrain (the eyes) and safety constraints for irreversible actions (cliffs, strong enemies).
- Games without a minimap or with a changing world need more: visual odometry / SLAM instead of (L), and a dynamic map instead of (D).

## 8. First test of "physics needs less data" (2026-12-29, physics_eyes.py)
Same Genshin dataset and rule (teleported runs out; train / calibration 6 % / test areas): 9,492 pictures, test 1,815 (86 soon).
The same small CNN learns either yes/no (stuck within 2.5 s) or the time to contact in seconds; trained on 10 / 25 / 50 / 100 % of
the 23 training runs (whole runs). One seed, one draw of runs.
| Training share | yes/no: found / false / AUC | time to contact: found / false / AUC |
|---|---|---|
| 10 % (573 pictures) | 0.570 / 0.050 / 0.893 | 0.709 / 0.099 / 0.844 |
| 25 % (1,757) | 0.372 / 0.065 / 0.724 | 0.326 / 0.073 / 0.737 |
| 50 % (3,280) | 0.442 / 0.046 / 0.794 | 0.488 / 0.038 / 0.846 |
| 100 % (6,501) | 0.570 / 0.043 / 0.935 | 0.570 / 0.061 / 0.899 |
Looming without learning (optical-flow growth in the middle of the picture): found 0.070, false 0.077, AUC 0.415 (worse than chance).

Reading (honest):
- No clear winner: time to contact is better at 50 %, worse at 10 % and 100 %; the curve is not even monotonic (10 % > 25 %), so the
  draw of runs matters more than the target. Several seeds and run draws are needed before any claim.
- Why the physical TARGET did not help: it is computed from the same incidents as yes/no, and the input is still raw pixels, so the
  model's degrees of freedom are the same. The real reduction comes from a physical INPUT/intermediate (distances, depth, the ground
  plane), which these recordings do not give us.
- Looming failed because the flow on a game screen is dominated by the camera turning and the character in the middle, not by the
  wall coming closer. Fix to try: subtract the camera's own rotation (its angle is in the notes) and mask the character before
  measuring growth.
- The idea stands, the test did not confirm it. Next: 3 seeds x 3 run draws, and ego-motion-compensated looming.

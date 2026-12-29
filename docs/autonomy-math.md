# Can an AI play any game by itself? The mathematics, and what it changes in our programs

Owner's question (2026-12-29): is our goal solvable, and how do we make autonomous gaming *practically* solvable by using the fact that games are
deterministic, while making up for what the player cannot see?

**Short answer**

| Goal | Verdict |
|---|---|
| Play **every** game perfectly, also a new one | **Not solvable** (section 2) |
| Win **one given** game | A best way to play always exists; finding the perfect one can take far too long |
| Play a **family** of games well enough, with checkpoints, memory, practice and retries | **Practically solvable** when the conditions of section 6 hold. They can be measured |

So the right goal is the third one. The rest of this page says why, what we measured, and what to change.

## 1. The model

A game is a machine with a hidden state. Time steps `t = 0, 1, 2, ...`

$$s_{t+1} = f(s_t, a_t), \qquad o_t = g(s_t), \qquad J = \sum_t r(s_t, a_t)$$

`s` is everything in the computer's memory (positions, health, **and the state of the game's dice**), `a` is what we press, `o` is the picture we see,
`J` is what we want (goals, items, quests). `f` has no chance in it: a computer's dice are a formula too. What looks like luck is only
*hidden information*. This is a **deterministic POMDP** (partially observable decision problem).

Two warnings. In an online game other people and the network are inputs we neither know nor control: `s' = f(s, a, w)` with unknown `w`. And we may
not read the memory of a commercial game, so there `s` stays hidden. Saving and restoring `s` is for free, open games in our lab.

What the player really needs is its **belief** `b_t`: the set of all states that fit everything it has seen and done so far.

## 2. What is not solvable (so we don't chase it)

**A lock without hints.** A door opens after one secret sequence of `n` keys out of `A` possible keys, and nothing changes until it opens. Any program,
also a perfect one, needs about `A^n / 2` tries on average: with 10 keys and `n = 12` that is 500 billion. No intelligence helps, because there
is nothing to learn from. *So "any game" is impossible; "any game that gives feedback on the way" is not.* Games made for people do give feedback.

**Known results** (what a solver must be able to do in the worst case):

| Question | Difficulty | Source |
|---|---|---|
| Is there a winning plan, everything visible, state list given? | easy (NL-complete) | Bonet 2009 |
| ... hidden information, with chance | EXPTIME-complete | Bonet 2009 |
| ... hidden information, **deterministic** | PSPACE-complete | Bonet 2009, Littman 1996 |
| ... hidden information, **deterministic, plan of reasonable length** | **NP-complete** | Bonet 2009, Littman 1996 |
| ... hidden information, chance, endless game | undecidable | Madani, Hanks, Condon 1999 |

Determinism and *short plans* are exactly what moves the problem down this table. NP-complete is still hard in the worst case, but it is the class where a
found solution is quick to check: play it back.

## 3. What determinism gives us

**Theorem 1 (doubt never grows).** In a deterministic game, `|b_{t+1}| <= |b_t|`.
*Proof.* Every state in `b_t` has exactly one next state, so there are at most as many next states. The new picture can only remove some. ∎
With chance, one state can become many, and doubt grows. The number of different beliefs is finite: at most `(1+|S|)^{|b_0|}` (Vessaire et al. 2023,
improving Littman 1996).
*Consequence:* a player that remembers never has to become more confused. If ours does, that is a bug in its memory, not in the world.

**Theorem 2 (one look is enough).** To learn `f` for one state and one action, one try is enough; no averaging. All of `f` takes `|S||A|` tries
instead of that number times about `1/error²` for a game of chance. *Consequence:* a wall that stopped us once stops us always. Write it down at once.

**Theorem 3 (come back, then explore).** Finding a goal at depth `n` by random keys takes about `A^n` tries. If we can come back to the best places found so
far (restore, replay, or walk there) and explore only `k` steps from each of `C` places, it takes about `C · k · A^k`: linear in the number of
places, instead of exponential in the depth. This is Go-Explore (Ecoffet et al., Nature 2021).

**Theorem 4 (planning never makes a player worse).** Let `π` be any player and `V_π(s)` its result from `s`. Try every option once, then let `π` play on,
and take the best: `π'(s) = argmax_a [ r(s,a) + V_π(f(s,a)) ]`. Then `V_{π'}(s) >= V_π(s)` everywhere.
*Proof.* `V_π(s) = r(s,π(s)) + V_π(f(s,π(s))) <= r(s,π'(s)) + V_π(f(s,π'(s)))`. Use the same inequality again for the last term, step after step. ∎
(Bertsekas, "rollout".) Without chance, one trial per option gives the exact value. If trials stop early and their end is judged with an error of at most
`η`, one decision can lose at most `2η`. *This is the way past the teacher: copying alone can't do it.*

## 4. What hidden information costs, and how memory pays it back

**Theorem 5 (memory instead of X-ray eyes).** Let `z_t` be what the player keeps in its memory. If `z` predicts the reward up to `ε` and its own next value up to
`δ`, then the best player that uses only `z` loses at most

$$\frac{2\,(\varepsilon + \gamma\,L\,\delta)}{1-\gamma}$$

against the best player with full history (`γ` = how much the future counts, `L` = how sharply the value changes). (Subramanian, Sinha, Seraj, Mahajan, 2020.)
*Consequence:* we don't have to rebuild the whole world. We need a memory that predicts what matters. And we can **measure** `ε` and `δ` on recordings,
before any live run.

Our own results say the same:

| Same player | without memory | with memory |
|---|---|---|
| Mission world, farming (60 new missions) | 0 % (one picture) | **63 %** (last 15 pictures) |
| Luanti, ten new mazes | 5 of 10 (no map) | **10 of 10** (map in its head) |
| Open-country walker, 3 rounds of extra lessons | 0 of 10, 1 of 30, 0 of 30 | not tried yet |

A single picture can't tell a monster that comes from one that leaves: two states, one picture. No bigger network can repair that.

**Copying a teacher.** With an error rate `ε` per decision, a copied player makes up to about `ε T²` mistakes in `T` decisions, because one mistake brings it to
places where it never learned. If the teacher also labels the *student's* places (DAgger), it is about `ε T`, if a student that good exists
(Ross, Gordon, Bagnell 2011). At 10 decisions a second, five minutes are `T = 3000`: `T²` is hopeless. So: DAgger, and short stretches.

## 5. Long games: checkpoints and retries

Cut a mission into `m` stretches between checkpoints. In one try, a stretch works with probability `p`, ends the mission (death) with probability `d`, and
otherwise can be tried again. With up to `n` tries, `q = 1 - p - d`:

$$P(\text{mission}) = \left( p\,\frac{1-q^{\,n}}{1-q} \right)^{m} \;\longrightarrow\; \left(\frac{p}{p+d}\right)^{m}$$

| 10 stretches, each works 50 % of the time | Mission works |
|---|---|
| one try each | 0.1 % |
| 5 tries, failure is harmless | 73 % |
| 8 tries, failure is harmless | 96 % |
| any number of tries, 5 % of tries end in death | at most 39 % |
| any number of tries, 1 % of tries end in death | at most 82 % |

*This is the most useful line of this page for the Genshin explorer:* a mediocre walker with checkpoints, a check "did it work?" and few deaths beats a much
better walker without them. Halving the deaths helps a long mission more than making each try a little better.

## 6. When is a game practically solvable? Six numbers to measure

| | Condition | How we measure it |
|---|---|---|
| 1 | **Feedback:** there is a sign of progress at least every few seconds | list of signals: map cells, health, score |
| 2 | **Memory is enough:** `ε`, `δ` small | predict the next event from memory on recordings |
| 3 | **Eyes are good enough** | give the player the true answer instead of its eyes; the gain is the price of bad eyes |
| 4 | **Short stretches:** `p` per try well above 0 | many tries from the same place |
| 5 | **Few deaths:** `d` much smaller than `p` | count |
| 6 | **Practice is cheap or safe** | copies of the world per hour; else use a stand-in game |

**Where does a player lose? (do this before training anything).** Swap one part for a perfect one and play again:

`gap = (true eyes - our eyes) + (perfect memory - our memory) + (best planner - our planner)`

Mission world: the teacher sees the truth and reaches 100 %, our best picture player 53 %. The world is solvable; all 47 points are eyes, memory and copying, not
the plan. That tells us where to work.

**What a test proves.** `k` wins of `N` new games give a true win rate of at least (95 % sure): 20 of 20: 86 %; 10 of 10: 74 %; 12 of 20: 39 %; 5 of 10: 22 %.
For "at least 95 % sure to win 95 %" we need 59 wins in a row. "Solved" should always come with such a number.

## 7. Measured in football (2026-12-29)

**The game is exactly deterministic.** From a saved state, the same keys gave the same goal at the same step in 65 of 65 cases, 0 m drift.

**A small mistake grows.** Six seconds before a goal our player ran half a second the wrong way. Then the ball was off by (median / worst tenth): after 1 s 0.4 / 5 m,
3 s 3.7 / 17 m, 5 s 6.2 / 34 m. So a plan made from an inexact picture of the world is good for about 1 to 2 seconds, then we must look again.

**Looking again helped less than expected:** a goal still came in 31 of 65 cases when the player looked and decided again, 27 of 65 when the recorded keys were
replayed blindly (only looking scored in 7, only replay in 3: not a clear difference). We had expected a clear win. In many cases the ball was already in flight or the wrong
steps changed nothing.

**Planning makes the same player far stronger** (medium level, the same 8 practice matches for each, rule written before):

| Player | Won - drawn - lost | Goals | Goal difference per match against row 1 |
|---|---|---|---|
| our hand-written player v6 | 6 - 2 - 0 | 18 : 3 | |
| **v6 + planner, does not know future luck** | **8 - 0 - 0** | **70 : 0** | **+6.9** (better in 8 of 8, p = 0.004) |
| v6 + planner that knows the dice (upper bound, not a player) | 8 - 0 - 0 | 117 : 0 | +12.8 |

The planner is small: every 1.5 s it saves the game, tries five versions of v6 (more daring, more careful, shoots earlier, ...) for 1.5 s, lets plain v6 play on up to
6 s ahead, twice with new dice, and keeps the best. It changed v6's plan about 64 times in a match of 200 decisions. This is Theorem 4 at work.

**What it does not say.** The planner has a perfect copy of the game, *including the other team's brain*. A real opponent or a commercial game gives no such copy. It needs
about 14 minutes of one processor core for a 5 minute match. So it is not a player for the app: it is a **teacher**. A network that learns from it, and then plays from what it sees, is the
next step, and only that network's own test counts. Eight matches, one level; hard is not tried.

## 8. Physics as built-in structure: learn only what is left (owner's idea, 2026-12-29)

If a law is built in, the network only has to learn the rest. We tested it where it is quick to test: **where is the football in one second?**
Known: places and speeds of the ball and all players. Exam: four matches never trained on. Mean error in metres, five random draws:

| Training examples | learns everything | everything + mirrored | **law + learned rest** | law + rest + mirrored | law alone |
|---|---|---|---|---|---|
| 50 | 9.2 | 8.2 | **4.1** | 4.1 | 3.8 |
| 200 | 7.6 | 7.1 | **3.9** | 3.7 | 3.9 |
| 500 | 6.6 | 5.9 | **3.9** | 3.7 | 4.3 |
| 1,000 | 5.8 | 5.3 | **3.8** | 3.8 | 4.3 |
| 3,000 | 4.8 | 4.2 | **3.7** | 3.7 | 5.1 |

(Guessing that the ball stays where it is: 6.9 m. The law: the speed goes on, slowed by one measured friction number.)

- **Yes, built-in physics saves a lot of data here.** With 3,000 examples the network that learns everything is still worse than law + rest with 50.
- **Mirroring is worth about twice the data** (500 mirrored: 5.9 m; 1,000 plain: 5.8 m). On top of the law it adds little.
- **The learned rest is small:** 3.7 m against 3.8 m for a clean law alone. What remains is what players decide (kicks, tackles). No law of physics knows that.
- **A law is only as good as its constant.** The law alone gets *worse* with more examples. Reason, found afterwards: in one single example of 4,352 the game had
  just moved the ball, which looks like 551 m/s, and that spoiled the friction number (0.39 instead of 0.69). Without it: 3.8 m. The learned rest had repaired the
  wrong constant by itself. So: measure constants robustly, throw out impossible values, and always keep a small learned rest.

**What does not follow from this**
- Here the quantities were *given*. From pictures they must be read first, and that is the harder half. "10 numbers instead of 86,000" makes the
  decision small, not the eyes.
- Game physics is not real physics: climbing, gliding and fall damage have their own rules. Constants are measured per game. "Always right" is true only
  inside the limits where they were measured.
- Mirroring is right for the world, not for everything: words, and a hero who strikes from the right, do not mirror.

**For walls** the same question ("open or closed?" against "how many metres?") is being tested by the BOT session with a rule written first:
`devtools/outdoor_obstacles/physics_eyes.py`. At one walking speed, time to contact = metres / speed, the same information. It is not repeated here.

## 9. What to change in our programs

The structure that uses all of this:

```text
picture -> eyes -> MEMORY (map + what happened + what is still possible)
                     |
                     v
        PLANNER: pick the next checkpoint, try options ahead, never repeat a known mistake
                     |
                     v
        SKILL (small fast network): reach it, look again every 0.1 s
                     |
                     v
        CHECK: did it work?  yes -> next checkpoint   no -> write it down, go back, other way
after the run: PRACTICE in the lab: restore -> search better moves -> the network copies the search (DAgger) -> repeat
```

| # | Change | Because of | Where we stand |
|---|---|---|---|
| 1 | Before new training: the swap test of section 6 (true eyes, perfect memory) | section 6 | done only in single games |
| 2 | Every player gets memory; one-picture players only for games without hidden information | Theorem 5 | map in the maze and explorer; not in all picture players |
| 3 | Failed places are written down after **one** failure and avoided | Theorem 2 | partly |
| 4 | Missions as checkpoints with "did it work?" and retries; report `p` and `d` per stretch | section 5 | Mission Manager has tries and checks; `p` and `d` are not reported |
| 5 | Teacher = our player **plus search** where a game can be saved and restored; the network then copies the search | Theorem 4 | search beats the player 70:0 against 18:3 goals in football (section 7); the network that copies it is the next step |
| 6 | "Come back, then explore" archive for exploring | Theorem 3 | map exists; no archive of best places |
| 7 | Known laws first (speed, falling, stamina), a small network for the rest; robust constants; mirrored examples | section 8 | walking speed and marker geometry are built in; eyes are learned |
| 8 | Where no saving is allowed (commercial games): practise in a stand-in world, live only with memory, checkpoints and a stop | sections 1, 5 | that is how the Genshin work runs |

## 10. Honest limits

- The theorems are standard results or short proofs; the numbers are from our own tests with few games.
- Theorem 4 needs the exact simulator. With a learned model its error grows quickly (section 7), so plan only a short way ahead.
- Theorem 1 speaks about a perfect memory. Real pictures are blurry, so real memories do lose track.
- Nothing here says that a given network will learn a given game. That stays a question for a test on new games.

## Sources

- C. Papadimitriou, J. Tsitsiklis, *The complexity of Markov decision processes*, 1987.
- M. Littman, *Algorithms for sequential decision making*, thesis, 1996 (as cited by Bonet and Vessaire et al.).
- O. Madani, S. Hanks, A. Condon, *On the undecidability of probabilistic planning ...*, 1999.
- B. Bonet, [*Deterministic POMDPs revisited*](https://arxiv.org/abs/1205.2659), UAI 2009.
- C. Vessaire et al., [*Complexity bounds for deterministic partially observed Markov decision processes*](https://arxiv.org/abs/2301.08567).
- J. Subramanian, A. Sinha, R. Seraj, A. Mahajan, [*Approximate information state ...*](https://arxiv.org/abs/2010.08843), 2020.
- S. Ross, G. Gordon, D. Bagnell, [*A reduction of imitation learning ...* (DAgger)](https://arxiv.org/abs/1011.0686), 2011.
- A. Ecoffet et al., [*First return, then explore*](https://arxiv.org/abs/2004.12919), Nature 2021.
- D. Bertsekas, [*Rollout algorithms for discrete optimization: a survey*](https://www.mit.edu/~dimitrib/Rollouts_Survey.pdf).
- Our results: `docs/ai-mission-manager.md`, `docs/explore-engine.md`, `docs/lessons-learned.md`, `docs/autonomy-math-results/`.

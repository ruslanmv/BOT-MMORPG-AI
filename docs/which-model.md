# 🎯 Which AI for which game?

A quick guide. Find your kind of game, then follow that row.

![How AutoTeach works](images/diagram-autoteach.svg)

## 1. AIs you can download right now

Open **ModelHub → Download models**. Press **Download**, then **Try it** on your own screenshot.

### ✅ Recommended

| Game (free) | What the AI can tell | Score on games it never saw |
|---|---|---|
| 🏎️ [SuperTuxKart](https://supertuxkart.net/) | Is a kart close in front of you? | 72% on 6 new tracks (guessing: 53%) |
| ✈️ [FlightGear](https://www.flightgear.org/) | Is the plane tipping left, right, or flying level? | 92% at new airports (guessing: 42%) |

### 🧪 Test worlds (press **🧪 Test worlds** to see them)

Simple games we use to test the app. They work well, but they look old.

| Game | What the AI can tell | New-game score |
|---|---|---|
| 🚗 MetaDrive | Car close ahead? | 93% |
| 🗡️ Flare | Which screen: map, bag, menu… | 100% |
| ⛏️ Crafter | What is in front of me? | 99.7% |
| 👾 ViZDoom | Where is the monster? | 97% |
| 🛣️ CarRacing | Road turns left / right / goes straight | 97% |
| 🧙 NetHack | What is next to the hero? | 97% |
| 🏹 Knights Archers Zombies | Danger or safe? | 99% |
| 🚀 LunarLander | Where is the landing pad? | 99.9% |
| 📦 Miniworld | Where is the red box? | 99.9% |
| 🛻 highway-env | Which lane am I in? | 100% |
| 🐧 SuperTux | Which world: ice, forest or night? | 130/130 ice & forest; night weak (12/101) |
| 🚂 OpenTTD | Which climate: temperate, arctic, tropic, toyland? | 68% on new maps |
| ⛏️ Luanti | What am I looking at: sky, water, tree…? | 53% in new worlds (sky, water best) |
| 🚀 Endless Sky | Which screen: landed, flying, map, info? | 96% in new star systems |

The scores were all measured on recordings with a new seed, never on the pictures the AI learned from.

## 2. Teaching an AI for *your* game: pick the closest recipe

Every AI here was trained from zero on its own game, so you can't reuse one AI for another game. What you *can* reuse is the **recipe**: what to teach, how many pictures, and how long to train.

| Your game is like… | Closest recipe | Teach it to tell | Good idea | Hard (we tried) |
|---|---|---|---|---|
| 🏎️ Racing (karts, cars) | SuperTuxKart, MetaDrive | car close ahead / clear | Cars look the same on every track, so it works on new tracks | "which way does the road turn" on new tracks: 37% |
| ✈️ Flying (planes, drones) | FlightGear | tipping left / level / tipping right | The horizon tells it all | — |
| 🗡️ RPG / MMORPG | Flare, NetHack | which screen (map, bag, fight), what's next to me | Menus look the same everywhere | Tiny details on a busy screen |
| ⛏️ Open world, blocks | Crafter, Luanti (coming) | what am I looking at: tree, water, stone… | Big, clear shapes | — |
| 👾 Shooter | ViZDoom | enemy left / center / right / none | Enemies stand out | Smoke and fire look like enemies, so check the labels |
| 🚀 Arcade, top-down | LunarLander, highway-env, KAZ | where is the target, which lane, danger? | Fixed camera | — |

**Simple rules that worked for us:**

- ✅ **Teach things that look the same everywhere** (karts, sky, menus). They carry over to new levels.
- ❌ **Avoid things that depend on one map's shape.** The AI memorises the map instead of learning.
- 📸 **About 3,000 pictures to learn from, plus 1,000 new ones to test.** Take the test pictures on a different level or seed.
- ⚖️ **Every answer needs enough pictures.** If "tree" has only 20 pictures, the AI will miss trees.
- 🧪 **Only trust the score on new pictures.** The app's gate checks this for you.

## 3. Which AI brain and how long?

| Choice | When to use it |
|---|---|
| **MobileNet V3** (default) | Almost always. It's small and fast on a normal PC. Every AI above uses it. |
| **EfficientNet (simple)** | When MobileNet stops getting better and you have lots of pictures and time. |
| **Quick** (≤15 min) | A first try, to check your labels make sense. |
| **Balanced** (≤30 min) | The normal choice. |
| **Advanced** (≤60 min) | When Balanced is close but not good enough. |

## 4. Big commercial games (GTA, Genshin Impact…)

You can train your own AI for them on your own PC with the same steps. **These AIs are never shared online.** The
app only presses buttons in your game when you start ▶ Play yourself, on your own PC, at your own risk: some games ban
accounts that use programs. One file says what the AI may do with each game: `game_profiles/permissions.json`.

## 5. 🎯 Missions (new, in our test world)

Give the AI a mission and let it try: **gather 8 herbs**, **beat 10 monsters**, or **walk to 3 flags**. It has a limited
number of tries and steps, remembers how far it got, gets unstuck by itself, and checks its loot. See
[ai-mission-manager.md](ai-mission-manager.md) for the scores.

---

<details>
<summary>For developers: how we make and improve these AIs</summary>

The Claude Code connector has a model factory (`devtools/sim_games/factory.py`):

- `factory_advise`: what to improve next, ranked. Games with no AI first, then AIs that are weak on new recordings (it names the weak answers).
- `factory_start` with `make`, `optimize` or `measure`, then `factory_job` for the result.
- `factory_scores`: each game's history of scores on new recordings.

Where this is going: [autoteach-evolution.md](autoteach-evolution.md). Planned: AutoTeach Smart Base, optional general models per type of game (racing, flying, RPG, open world, shooter, universal) that a new game can start from instead of zero. See [genre-base-models.md](genre-base-models.md).

An AI is published only if it passes the gate **and** a fresh recording with a new seed. See [model-store.md](model-store.md) and [claude-session-handoff.md](claude-session-handoff.md).

</details>

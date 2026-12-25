# Open-world RPG blueprint: practice games for the skills we still miss

Owner, 2026-12-26: find free games like the big open-world RPGs that run in the Claude sandbox (Linux, 4 CPU cores, no
graphics card), build the missing technology there, and use it as the blueprint for players' own games.

**Status: a plan from research.** Only what is marked "measured" has been run by us.

## Choice

**1. Luanti practice world (sandbox, start here). 2. Veloren (the owner's PC, the real proof). 3. Flare (sandbox, quest memory).**

No free game found has everything (third-person view, big world, gliding, climbing, elements, quests) and also runs
well without a graphics card. Luanti is a game *platform*, so we can add the missing parts ourselves.

| Game | Like an open-world RPG because | In the sandbox | Licence | Verdict |
|---|---|---|---|---|
| **Luanti 5.12 or newer** | big world, fights, gathering; third-person camera, map and quest markers are in its modding interface; gliding, monsters and quests are add-ons | **Measured** (5.6.1, first person): 60 pictures/s at 640 x 360, real keys and mouse, exact free labels; wood player 18/20 | engine LGPL-2.1, art CC-BY-SA | **First choice** |
| **Veloren** | third person, glider, climbing, stamina, real quests, towns, bosses: the closest real game | It draws, but its real speed there is not known yet: the 0.4 pictures/s noted earlier was our old recorder, not the game. Being measured. Its headless client works | GPL-3.0 | **The real proof**, for now on the PC's graphics card |
| **Flare** | talk, accept a quest, go, fight, return | **Measured**: runs; our quest student scored 0/10 because it has no memory | GPL-3.0, art CC-BY-SA | **Memory test** |
| Craftium | Luanti as a ready research environment (Gymnasium) | Not tried | check each file | Useful if we need many fast copies; our own kit uses the real keys |
| Godot game templates (Cat's souls-like template) | third-person fights with lock-on and dodge | Not tried; drawing speed without a graphics card unknown | Unlicense; check each asset | Second choice, for fights |
| GDQuest third-person demo | third-person movement | Not tried | code MIT, **art non-commercial** | Code only |
| Ryzom Core | a real open-source MMORPG with its own server | Not tried; big C++ build | AGPL-3.0, art separate | Later: a lot of work first |
| OpenMW, Daggerfall Unity | big RPGs with many quests | Not tried; first person | engines free, **the original games' data is not open** | Not for published models |
| Lugaru | third-person fights | Not tried; no change since 2020 | GPL-2.0 | Too old and too small |

## The practice world: `rpg_world` (Luanti)

Own world mod plus these add-ons (licences read on ContentDB, 2026-12-26; pin versions, check again before publishing):

| Skill | Built with |
|---|---|
| Third-person view | `set_camera({mode = "third"})`, needs Luanti 5.12 or newer (the sandbox has 5.6.1: install a newer one) |
| Quest marker with distance | `waypoint` / `image_waypoint` on the screen |
| Round map in a corner | `minimap` on the screen |
| Monsters with health bars | `mobs` (MIT), `mobs_monster` (MIT, CC-BY-3.0), `visual_harm_1ndicators` (GPL-3.0+, CC0) |
| People to talk to | `mobs_npc` (MIT, CC-BY-4.0) plus our own dialogue window |
| Quests | our own small mod, or `quests` (MIT, CC-BY-3.0) |
| Gliding | `hangglider` (GPL-3.0, CC-BY-SA-4.0) |
| Climbing and stamina | `handholds_redo` (LGPL-3.0, CC-BY-SA-4.0), `stamina` (LGPL-2.1, CC-BY-3.0), or our own |
| Landscape | `ethereal` (MIT, CC-BY-SA-3.0), already used by us |

It must have its **own** look, names, characters and screen layout. Never copy those of a commercial game.
The AI sees **only the picture**. The mod gives labels while recording, and scores the test. The AI never reads it.

## Milestones (each needs its own task page with worlds and rule before any training)

| | Mission | What it proves | Proposed pass, 20 new worlds, run once |
|---|---|---|---|
| **M0** | Newer Luanti in third person, marker, map, real keys | it runs at 15 or more pictures/s in the sandbox | no AI, a measurement |
| | ✅ done 2026-12-25 with Luanti 5.6.1 (no newer one needed): 19 to 43 pictures/s, [open-world-m1-task.md](open-world-m1-task.md) | | |
| **M1** | Walk to a marker 60 to 150 m away | seeing the marker, camera, getting around hills and water | at least 15 arrive, and 6 more than "turn to the marker and run" |
| **M2** | Gather 5 plants and beat one small group on a route | target choice, fighting, going on afterwards | at least 14 routes, and 6 more than a fixed rule without eyes |
| **M3** | Same place, different goal: talk, fetch, return | **memory** | at least 14, and 6 more than **the same network without memory** |
| **M4** | A whole quest: accept, travel, fight, return, reward | end to end | at least 12 of 20, and 6 more than the best simple player |
| **M5** | M1 and M3 again in Veloren, from the picture | it works in a real game we did not build | set on its task page |

M3's comparison matters most: only it shows that the memory does the work.

## The technology to build once and reuse

1. **Eyes:** the 32 x 18 squares network of `first-person-ai-kit.md`, with new kinds: marker, map arrow, enemy, person,
   plant, water, wall, health bar.
2. **Memory:** a small recurrent layer over the last seconds, plus a **quest step** read from the screen (quest text
   changed, reward shown). Not given by the mod.
3. **Hands:** the app's 97 keys and mouse, already the format of players' own recordings.
4. **Learning from mistakes:** the teacher shows the right key in places where the student went wrong. This helped
   SuperTuxKart and Veloren. Copying good runs alone failed in Flare.
5. **One recording format:** the same as "I'm the teacher" in the app, so the same trainer works on a player's own game.

**What moves to another game:** the network design, the memory, the recording format, the trainer and the test method.
**What does not:** the trained weights will probably need new recordings, because every game looks different. There
the game gives no free labels and no teacher either; the player's own recordings must replace both.

## How others did it

[Lumine](https://arxiv.org/abs/2511.08892) (2025) finished hours of story missions in a commercial open-world RPG from
the picture alone, with keyboard and mouse. It is a large vision-language model that looks 5 times a second and stops to
reason only when needed. So the goal is possible, but its model is far bigger than ours. The lesson we can use:
**fast small hands, slow thinking only when needed**; the slow part can go through OllaBridge.

## Who does what

- **Sandbox session:** M0 to M4, starting with M0 and M1.
- **PC worker:** M5 (Veloren window player), and training that needs the graphics card, within the PC's gentle limits.
- Games whose rules forbid bots are never played by our sessions. Players' own recordings of them can be trained on and
  tested offline (`docs/publishing-guardrails.md`).

Sources: [Luanti modding interface](https://github.com/luanti-org/luanti/blob/master/doc/lua_api.md) ·
[ContentDB](https://content.luanti.org/) · [Craftium](https://github.com/mikelma/craftium) ·
[Cat's template](https://github.com/catprisbrey/Cats-Godot4-Modular-Souls-like-Template) ·
[GDQuest demo](https://github.com/gdquest-demos/godot-4-3d-third-person-controller) ·
[Ryzom Core](https://github.com/ryzom/ryzomcore)

# Where the camera looks: do the disbelieved readings cost anything?

Asked for by the BOT session, 2026-12-28: in a 5-minute live run the explorer throws away 26 to 240 readings of the view cone on the small map as impossible jumps. Why, and what is lost?

**Answer: change nothing for now.** Practice only, made-up ground; no test was played, because practice showed nothing worth testing.

`patchy.py`: the pretend land with bright and dark patches, a scene that shines through the map, a cone as strong as wanted. `bench.py`: the real explorer in it, 180 seconds a
world, worlds 1-12. `ground.py`: another way to read the cone, by comparing the map with the same ground seen earlier without the cone.

| Ground | Reading | Disbelieved in 5 minutes | Reading over 30 degrees wrong | Direction used over 30 degrees wrong | New squares a world | Lost before the end |
|---|---|---|---|---|---|---|
| patches of a fifth | today | 149 | 17 % | 8 % | 48.8 | 3 of 12 |
| | `ground.py` | 14 | 1.5 % | 1.3 % | 46.8 | 3 |
| patches of a third | today | 373 | 43 % | 31 % | 47.8 | 1 |
| | `ground.py` | 26 | 2.6 % | 1.8 % | 46.8 | 3 |
| a weak cone | today | 459 | 56 % | 42 % | 47.2 | 1 |
| | `ground.py` | 51 | 6 % | 3 % | 47.6 | 2 |

- **Why they are disbelieved:** the brightest quarter of the map is taken for the cone, and bright ground is brighter. Of the disbelieved readings 79 to 87 % really were wrong: `memory.View` does its job.
- **What a wrong direction costs here:** nearly nothing. She still walks forward, only not where she meant to, and new ground lies on every side. So the better reading finds no more squares.
- **What this can't show:** walking to a goal, away from an enemy or off a rock needs the right direction, and the game's map may be bright for other reasons. The strength of the patches was
  chosen to give as many disbelieved readings as live; nobody here has measured the real map.

## The real game says the same (2026-12-28)
One live run of 5 minutes, numbers from the PC: 23 disbelieved readings, and 28 straight pieces on which the way really walked is known. **The direction used was right in 28 of 28**, half of them within
5 degrees, the worst 24 degrees off. The disbelieved readings said something 21 to 84 degrees different. So `memory.View` is right to disbelieve them, and nothing is lost. Closed: no change.

`ground.py` stays as it is, tried in practice only: one call in the place of `heading_scores`, 0.8 ms, needs the place on the map.

# Map helper: scroll the big map, remember it, go straight to a checkpoint (owner, 2026-12-28)

"Create a feature to scroll maps and find checkpoints, so we move it and make the routines faster ... helpful to many MMORPGs."

Until now the explorer used only what the big map showed when it opened, or dragged it in a fixed pattern and needed three known waypoints on every picture. Runs ended with "no waypoint leads out: a statue is needed" while statues existed, just off the screen.

| Step | What it does | Function |
|---|---|---|
| 1. Where am I? | compares the open map with the parts kept before; at least four patches of the picture must agree. In many games the map opens on her: then this is also where she stands. Not sure = "don't know", never a guess | `Scroller.open` |
| 2. Look around, once | drags to parts nobody has looked at, notes checkpoints, finds the map's edges (three drags in a row must end at the same place: a game does not take every drag) | `Scroller.survey` |
| 3. Remember | places, kinds, names, kept pictures, in one folder on the PC. A mark not found three times is taken out | `Atlas` |
| 4. Go there | nearest checkpoint to a goal, or one by its name; scrolls straight to it, checks where it is after every drag, gives back the pixel | `Atlas.nearest`, `named`, `Scroller.bring` |
| 5. Other maps | from her saved map or the small map to this one and back, with an error: from four or more moments when both places were known | `fit`, `there`, `back` |

**It never clicks.** The panel check, the list of quiet places and the jump stay with `outdoor_map/teleport.py`. A drag starts away from every known mark and is at least 40 pixels long, so that it can't become a click on one.
Lost after a drag: the same drag back, look again, shorter drags. Map gone from the screen: stop, nothing more is sent.

**Another game** needs one `Look`: where the map is on the screen, where a click is safe, and a function that finds its checkpoint icons. Nothing else is tied to a game.
It is for flat maps that are dragged, at one zoom. Not covered: maps that turn, a zoom that changes on the way (keep one atlas for each zoom), floors above each other.

## The rule, written before the test (2026-12-28)
Made-up maps (`made_up_maps.py`: sea, land, roads, 45 marks, buttons over the map, moving clouds, a drag that is 0.75 to 1.3 times as long as asked, gliding, 4 % of the drags not taken, a finder that misses 5 % and sees a wrong mark now and then).
Maps 1-56 are practice. **Maps 1001-1080, once.** On each: look at the whole map, save; then ten times: a new run, she stands somewhere else, bring a checkpoint far away onto the screen. It passes if
1. at least 95 % of the checkpoints are brought, within 12 pixels of where they really are,
2. **none is at a wrong place** (saying "don't know" is allowed, being wrong is not),
3. at least 90 % need at most 2 drags more than the shortest way,
4. the whole map was looked at on at least 90 % of the maps, at least 97 % of the marks are known, at most 1 % of the known ones are not there.

Made up is not the game. Before it is used there: twenty openings of the real map with a person looking whether the pixel is right, moving only, no jump.

    python devtools/map_helper/made_up_maps.py --maps 1-20 --work 3

## Practice (2026-12-28)
Maps 11-26: 155 of 160 brought, one wrong (a mark seen once by mistake), looking around stopped too early. Maps 27-40, repaired: 140 of 140, none wrong, but three maps with a part missing that were called whole: ignored drags taken for the map's edge. Repaired again; maps 41-56 decide whether the test is played: all four rules must hold there.
Maps 41-56: 157 of 160 brought, none wrong, 98.6 % of the marks known, 15 of 16 maps whole (one said that it skipped a part): all four rules hold, so the test is played.

**The test's first start (12:55) ended with an error before any result was written or seen:** the line that writes the report asked for a number that is missing when looking around stops early. Only that line was changed (the helper was not), and the same maps 1001-1080 are played; a map where looking around stopped early counts as not whole.

## The test: passed (2026-12-28, maps 1001-1080, numbers: `repo-archive/docs/map-helper-results/test-1.json` on Hugging Face)
| | Needed | Got |
|---|---|---|
| checkpoints brought onto the screen (800 tries) | 95 % | **99.4 %** |
| at a wrong place | 0 | **0** |
| at most 2 drags more than the shortest way | 90 % | **97.2 %** (3.7 drags on average) |
| whole map looked at | 90 % | **78 of 80** |
| checkpoints known / known ones that are not there | 97 % / at most 1 % | **97.6 % / 0** |

The first start had stopped with an error in the report line (above): it was the map (1070) where looking around ended early, and it counts as not whole. Looking at a whole map takes about 70 drags, once.
Made-up maps only. **Next: twenty openings of the real map with a person looking, moving only.**

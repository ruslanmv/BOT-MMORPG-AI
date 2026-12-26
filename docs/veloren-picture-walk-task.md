# Veloren: walk a path from the picture alone (keys and mouse)

The first lesson an AI needs in any third-person open-world RPG: see the path, hold W, turn the camera with the mouse and
arrive. Players' recordings can teach it but cannot test it; here the AI really walks, in our own offline world, and is
measured. Our quest network gets the ground heights from the game, which other games do not give. This one gets
**only the picture**, 160 x 90, ten a second, the size and speed of the app's own recordings.

**Rule, written 2026-12-26 before any recording or training**
- **Controls:** W A S D, space and mouse turns through our own patched client (`devtools/veloren/pilot/`). The map,
  position and path finder are used only to record the teacher, to correct training runs and to score.
- **Route:** one fixed route of 60-120 s in practice world 1101, from a town along a path. Chosen by the teacher being
  able to walk it, not by how well the AI does.
- **Training:** any number of runs on that route, including runs that start wrong or are pushed off the path.
- **Two simple players to beat:** hold W and never turn; and the best single fixed turn.
- **Final, once, network frozen by sha256:** 20 runs with start places up to 4 m aside and headings up to 40 degrees off,
  drawn from seed 9001 and never used in training. Arrived = within 6 m of the goal within twice the teacher's time.
- **PASS:** at least 12 of 20, and at least 6 more than the better simple player on the same 20 starts.
- **Told as well, not part of the pass:** the same network on a route it never saw. A pass says that it learned **this**
  route, not that it can walk anywhere.
- Crashes and missing runs count as not arrived.

## Log
- 2026-12-26 01:45: the patched client works on the first run: 10.1 pictures a second in a hidden window, W walked 16.9 m
  in 5 s, a mouse turn of 0.5 turned the camera by 0.5 both ways, no drift while standing, GPU 64 C, the PC's own mouse
  untouched. Building it needed the real window icon from the installed game (a light checkout holds placeholders).

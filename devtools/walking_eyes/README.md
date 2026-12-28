# Walking, or not? Looking only at the icons

2026-12-28. The explorer counts "climbing" whenever the skill corner does not look like walking (`ex.Hud.score` below 0.55). The PC looked at one such picture: Keqing stood in dense bushes before
dark rock, the icons were there. The corner is compared in grey as a whole, with the land that shines through. How often that happens is being counted on the PC's `not_walking_*.jpg`.

- `icons.py`: only the white strokes that are there on most of the learned walking pictures; the score is how many of them are there now, chance taken off.
- `icon_check.py`: both scores for folders of pictures somebody looked at; prints numbers only, sends and writes nothing.
- `made_up.py`: made-up icons over real textures, to see that the scripts work. **No proof**: icons drawn by us. There: without icons never over 0.00 (160 pictures); with icons in very bright land from 0.45, greyed from 0.16.

## The rule, written before any real picture was measured
On the PC's own pictures, at least 15 on which she stands or walks (among them the ones today's score called "not walking") and at least 15 on which she really climbs, swims, glides or a menu is open,
none of them used for learning: "today's score at least 0.55, **or** icons at least T" goes to BOT if for one T of 0.3, 0.4, 0.5
1. it sees at least half of the walking pictures that today's score misses,
2. **it says "walking" on none of the others.** While she climbs or swims or a menu is open no walking key may be pressed.
With 15 pictures "none" still allows up to about 1 in 5, so BOT first lets it run beside today's score without deciding anything, and looks at every picture on which the two disagree.

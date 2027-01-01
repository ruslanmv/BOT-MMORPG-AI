# Extreme Tux Racer: can an AI win on mountains it has never seen?

Status: **practice** (2027-01-01). Free game, GPL-2+, https://sourceforge.net/projects/extremetuxracer/ (version 0.8.3, unchanged physics).

## The task
One run down the mountain, start to finish. The score is the game's own: 10 points for each fish, 10 points less for each second,
plus the length of the course. A run that does not reach the finish counts 0.

## The players
- **AI:** a small neural network (2,164 numbers). It gets numbers from the game (speed, slope and snow or ice ahead, trees, the nearest fish), not
  the picture. Ten choices a second: steer, paddle, brake, jump. It learns only by practice: changes that bring more points stay.
- **Simple players:** random; straight down; and a hand-written rule: steer to the nearest fish, go around trees, paddle when slow.

## The split (fixed before training, `devtools/extreme_tux_racer/courses.py`)
26 practice courses, 6 check courses (only to choose the best brain), 12 final courses: the game's five cup races and seven drawn at random.
Honest note: the simple players ran once on the five cup races before this was written, to test the program. Nothing was tuned on them.

## Pass rule (written before training)
One run on each final course, from the normal start, no second try. The AI passes when
1. it gets more points than the hand-written rule on at least **9 of 12** courses, and
2. it reaches the finish on at least **10 of 12**.

Reported too, but not part of the rule: bronze, silver and gold by the game's own limits on the five cup races.

## How it learns
1. It copies the hand-written rule (97,222 choices on practice mountains; 99% the same paddling).
2. Then practice (`practice.py`): 64 slightly different brains race on 8 practice mountains each round; changes that bring more points stay.
The program is the unchanged game physics without a picture (`practice.patch`, `agent.inc`); trees are looked up by place, with the same results.
Tree sizes: on the first load of a course the game invents them and saves them in `items.lst`; the practice program does this with one fixed seed.

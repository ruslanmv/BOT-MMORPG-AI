# FooBillard++ · Split the pack

A private one-stroke challenge with two targets and two obstacles. This is a
new task with its own student, helper and seeds. Leave the last-nine evaluation
untouched. No screen control, public release, full match or public game credit.

## Rules before training

Start with the cue, yellow 1, blue 2, violet 4 and black 8 on a seven-foot
table. Call the 1 or the 2, one of six pockets and 18%, 26% or 38% power.
The controller aims the cue centre one ball diameter behind the target on
the pocket line, without spin. FooBillard++ 3.43~svn170 resolves all collisions.
The called ball must be hit first and enter the called pocket. The cue, 4 and
8 must stay on the table. Any ball flying off the table fails. Sinking the
other legal target too is allowed. A miss or foul always counts. An invalid
engine result aborts the comparison.

Draw centres in metres on [-0.42, 0.42] × [-0.94, 0.94] with at least 0.12 m
between balls. On odd layouts place a blocker across the easiest cut, before
or after impact, with enough room for separate starting balls. Alternate the
blocker's colour. On even layouts use independent random placement subject
to spacing. No filtering by shot outcome or requiring a solvable table.

Use distinct random streams under `foobillard_multi` for practice, 1,024
teacher layouts, 160 development layouts and 300 single-use final layouts.
The teacher tests all 36 choices and supplies the outcomes, including failed
shots. Require 80% clean pots on development before teaching. Train one shared
32-unit neural action scorer on CPU using only teaching layouts, including
unsolvable ones. The student sees geometry and candidate power. It must choose
without consulting simulations, a teacher or cached answers. Freeze the plan,
code, native binary, lessons and weights by hash before the final test.

## Pass rule

On development and independently on the one final comparison, require all of

- at least 70% clean called pots overall and 55% on deliberately blocked tables
- at most 10% scratches
- at least 25 percentage points over a uniform random choice and 10 over the
  smallest cut at medium power, ignoring obstacles
- use both targets and at least two powers each on 10% or more of all tables.

Report the best-of-36 teacher, a clear-lane smallest-cut heuristic at medium
power and the same student's called ball and pocket forced to medium.
Compare all policies on identical layouts. Show paired gains and losses for
variable power. A gate pass alone does not establish that power helps.

Use a separate practice stream for app checks and private footage. Require
the exported model to complete three shots with visible outcomes on 17–19
and successfully cancel another on 20. Score pots separately. Check the
original model still works. Produce private review footage from real practice
only and label selected highlights. Keep weights, logs and video out of Git.

# Blobby Volley 2 • learn to convert returns

The first two students remain failed (9 and 8 wins in different 48-match
tests). Never replay their final starts. Use the same offline Debian
1.1.1+ds DuelMatch, stock rules, stock rivals and 75 Hz inputs.

## Before scoring

- Build the teacher with practice **reduced, hyp014, axji-0-2** only.
  Use seeds 100–999 for lessons, including corrective labels after
  imperfect actions, excluding diagnostic seed 341. Use 17–99 only
  for Play, compatibility and footage. Make decisions from the visible
  players, ball, contacts, service and physics estimates. No identity,
  clock, future state or opponent code. No teacher at inference.
- Compare on 36 starts on seed 341 with delays 24, 17, 8, both sides
  and first servers. The v2 student won 21, including 4 of the 12
  receiving first at delays 17 and 8. Require more wins on both counts.
  Record points and timeouts. This diagnostic can inform model selection.
- Development stays Union at 1201 and 1202 with delays 24 and 17, both
  sides and first servers. Require at least 8/16. No training on these.
- Verify each candidate script on compatibility seed 51 against idle
  input on each side at each delay. Require moving service and a point.
  old/hyperion03 exited in all six probes. Use old/com_10 and the first
  compatible of old/Union3, old/com_04d, old/axji in this order.
  Only technical failure permits replacement. Commit a freeze with
  final names, engine and assets, source, plan and initial and trained
  model hashes before any scored match against these opponents.

## One-time test

Pair the two compatible opponents, seeds 6301 and 6302, delays 24,
17 and 8, both player sides and both opening servers. Same 48 matches
for the teacher, neural player, follow-and-jump baseline and identical
network at random initialization. First to 3 with a two-point lead.
13,500 ticks without a decision is a non-win even if ahead. Keep every
loss and timeout. Record points and duration. Starts and script families
can be correlated. No claims of independent trials.

**Pass** requires at least 24 student wins, at least one against each
opponent, and at least 12 more wins than the untrained model. Separately
report a first-to-15 exhibition against reduced, seed 54, delay 18, left
serving first and playing, two-point lead, 67,500 ticks. Verify app
Play and Stop on practice starts. Private review before publication.

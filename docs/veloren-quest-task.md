# Veloren quest player: a model that completes a whole MMORPG quest (rule written 2026-12-25, before any training)

**Owner's aim (2026-12-25):** models that complete missions end to end, or quests for an MMORPG/RPG.
**Game:** Veloren weekly 2026-12-18 (commit 3c8b90d2), GPL-3.0, free and good-looking, 🟢 eligible. Our own offline
server (`veloren-server-cli`, unmodified, bound to 127.0.0.1, no other players). Nothing here can join a public server.

## The mission
Veloren's own **"message" courier quest**, exactly as a player does it:
1. walk to a villager and ask for work; accept a message quest (other offers are declined, then we ask again);
2. travel to the person named in the quest, often in another village;
3. find that person and tell them the message;
4. **the game** pays the reward (coins handed over in the claim dialogue). That payment is the only proof of success.

## What is learned and what is a rule (said on the card, kind: hybrid)
- **Learned (neural network):** every step of the walking: which way to go and when to jump, from what the character
  senses (the ground around it, water, its own speed) and the direction it wants to go. 5 decisions per second.
- **Rules:** choosing dialogue answers, the rough route on the world map every player has, and which person to talk to.
- **Teacher (training only, never in the test):** the path finder Veloren's own villagers walk with.
- **What it sees:** the information the official server sends to every player's game. It does not read pixels or memory.

## Worlds
- **Practice (training and tuning, any number of runs):** seeds 1101-1109.
- **Check (choosing the model):** seeds 1201-1202.
- **Final (never generated before the final):** seeds **1301, 1302, 1303, 1304**.

## Final test (once, model frozen first: sha256 written here)
5 quests per final world = **20 quests**, each by a new character, target **80 to 1,500 m** away in a straight line,
up to 10 minutes to be given such a quest (none found = a failure),
time limit 60 s + 1 s per 2 m of straight-line distance (at least 5 minutes). A crash, death without finishing in
time, or a lost connection is a failure; no re-runs. The same 20 quests are also tried by:
- **straight line:** same rules, walking straight at the goal and jumping when blocked (the baseline to beat);
- **the teacher:** for reference only.

**PASS if both hold:** the model completes **at least 12 of 20 quests (60 %)**, and **at least 4 more than the straight
line**. Anything less is a FAIL and is written down as one.

## Progress log
- 2026-12-25: the headless player works: it logs in to a freshly generated world in about 1 s, senses the ground,
  talks to villagers and was given a real message quest after 53 s ("Keen Wodase", 209 m, 150 coins). Practice worlds
  1101-1105 and check world 1201 are generated; the final worlds are not.
- Teacher checked before use: first version silent 86 % of the time and arriving in 24 of 42 walks (path finder called
  too rarely, target height not on the ground); after the fix it leaves houses, cliffs and villages by itself and is
  silent only while swimming, where straight on is used.
- Walks to random places 80-500 m away in the practice worlds (not quests; some places cannot be reached), share reached
  **without any help**: network v0 (teacher's walks only) 13/120; with position-on-block, recent path and slow walking
  21/119; after removing the recorder's lag, round 1 24/109, **round 2 70/128 (55 %)**. Teacher: 88/138 (64 %).
- **Rule history (all before the model was frozen and before any final world was generated):** first "at most 1,500 m";
  then a 200 m minimum, because one practice quest was only 16 m away; then **80 m** (2026-12-25 01:50), a loosening:
  in check world 1201, 5 of 6 searches (3 network, 3 straight line) were never offered a target between 200 and 1,500 m
  in 10 minutes. A village is about 200 m wide and the next town about 4 km away, so such quests hardly exist. The claim
  is therefore "completes a delivery quest across a village", not "travels between towns".
- 2026-12-25 evening: walking up to villagers 40 m or more away in the check worlds, alone, 60 s each, without lag:
  **network v2 29/40**, teacher 24/37, plan rule without learning 14/30, straight line 8/25.
- Whole quests (check worlds, 8 attempts each): network 2 (of 3 quests it was given), straight line 1 (of 4 given). 9 of
  16 attempts were never given a quest: the worlds ran a full day every 60 minutes and villagers do not work at night,
  and saved villagers kept their old clock and had spent their coins. **Setup change for all walkers, before the
  freeze:** it stays 11:00 in every world and villagers are fresh at every start.
- The owner's PC lost power twice under this work. From now on at most 2 worlds and 6 characters, one job at a time
  (`devtools/windows_pc/gentle.py`); the final runs its 4 worlds two at a time, 5 + 5 + ... quests, never more than 6 at
  once. The rule itself does not change.
- 2026-12-25 19:39, worlds in daylight with fresh villagers, check worlds, within the gentle limits: **network v2
  completed 4 of 6 whole quests** (17-21 s each); one was never offered a quest, one (299 m) ran out of time.
- `devtools/veloren/overnight.py` trains alone through the night: record, train and test one after the other, saved after
  every step and every training epoch, stops when the PC is unplugged, the battery drains although plugged in, the GPU
  gets hot, three rounds bring nothing new, or a STOP file appears. The final test is not part of it.
- 2026-12-26, night training (6 characters, gentle limits). Walks in the check worlds, network against straight line:
  **round 4 51/78 (65 %)** against 18/50; round 5 45/75 (60 %) against 20/54; round 6 37/66 (56 %) against 20/53. Round 7
  was stopped by the heat rule in its last epoch and is untested. More rounds of the same did not help.
- **How the network for the final test is chosen (written before these quests are played):** round 4 and round 2 each play
  12 whole quests in check worlds 1201 and 1202, and so does the straight line (`quest_choice.py`). The network with more
  quests done is chosen; a tie goes to round 4. The final test is only run if the chosen one does **at least 7 of 12 and
  at least 3 more than the straight line**; otherwise the final worlds stay unused and the network is improved first.
- 2026-12-26 05:19, **choice by the rule above: no final test.** Whole quests done: round 4 7 of 12, round 2 7 of 12, straight
  line 5 of 12. The chosen network (round 4, tie) reaches 7 but is only 2 ahead of the straight line, and 3 are asked for. The
  final worlds stay ungenerated. Most failures are not about walking: no villager offered a quest within 10 minutes in 4 of 12
  (round 4), 4 of 12 (round 2) and 6 of 12 (straight line). Of the quests they were given: 7 of 8, 7 of 8 and 5 of 6. So for
  these mostly short quests walking is no longer the bottleneck, **finding a villager with work is**. Next: a better search
  (ask more villagers, change town earlier), the same for every walker, and longer quests to tell the walkers apart.

# 🎮 PS5 mission partner: the plan

**The goal (owner, 2026-12-27):** connect a PS5 through an Elgato card, open Grand Theft Auto VI, and let the AI read the
screen, understand the mission and do it, with several small expert AIs working together, including one that drives.

```mermaid
flowchart LR
    A["🎮 PS5"] -->|HDMI picture| B["🎥 Elgato"]
    B --> C["👀 Reader<br/>mission, words, buttons"]
    B --> D["🛣️ Fast experts<br/>drive, walk, aim"]
    C --> E["🧠 Planner<br/>what next?"]
    E --> F["🔀 Chooser<br/>which expert now?"]
    D --> F
    F --> G["✋ Hands<br/>the gamepad"]
```

## The gamepad: what is possible
An HDMI card carries picture and sound only. Buttons need their own way in.

| Way | Reads your buttons | Presses buttons | Verdict |
|---|---|---|---|
| Elgato alone | no | no | the AI can watch, read and advise |
| **Official PS Remote Play on the PC, your DualSense plugged into the PC** | **yes, to be tested** | no | **best way to learn from you**; the store page lists Remote Play for GTA VI |
| **PlayStation Access controller** (official), with a small board that closes its 3.5 mm switch ports | no | **yes, to be tested** | the best way for hands: Sony made these ports for outside switches and says they need no licence. Costs money, needs the owner's decision |
| A finger robot on a normal DualSense | no | yes | works in principle, slow and fiddly |
| Cronus or Titan boxes, or a pretend gamepad inside Remote Play | - | - | **not used**: they pretend to be a real gamepad, and Sony has blocked such a device before |

Until the owner decides about the Access controller, the project's rule stays as it is: **no console control**.
Story mode only. Never GTA Online. No pictures, videos or models of the game are published.

## Steps, each with its own test
Rules are written before the test.

| Step | What | Passes when | Needs |
|---|---|---|---|
| 1 | **Picture:** the card gives a clear, moving picture | 10 minutes, no black or frozen picture, 30 a second | the owner connects the card |
| 2 | **Read:** mission, goal, subtitles, button prompts | a person checks 100 new pictures: at least 90 goals right, at most 2 made-up texts | step 1, a vision model on the PC |
| 3 | **Understand:** say the next step in one line, and notice "passed" and "failed" | 10 missions: at least 8 whole goal lists in the right order | step 2 |
| 4 | **Learn from you:** record picture and gamepad together | each button matches the picture within 0.1 s; nothing recorded outside the game | Remote Play test |
| 5 | **Driving expert:** follow the road and the map line | first in free driving games; then, on roads it never saw, at least 30 points better than always going straight | step 4 |
| 6 | **Chooser and planner:** driving, walking, talking or menu, then the right expert | scene right in 90 of 100 pictures | steps 2 and 5 |
| 7 | **Hands:** press through the official accessory | every button arrives; Stop lets go within 0.2 s; a person can always take over | owner's decision |
| 8 | **One easy mission from start to end** | 3 of 5 tries | all of the above |

A reading model needs about a second for a picture. It plans; it must not steer. Small, fast networks steer.

**In the app:** Premium AutoTeach → 📜 [To read the missions](read-missions.md). The card is an Elgato HD60 X; the PS5 picture was
seen in Elgato's own app on 2026-12-27 (1080p, HDR on). Our own code has not opened it yet: that is step 1.

**Ready now:** `mission/reader.py` and `devtools/windows_pc/mission_watch.py` (steps 1 and 2), tested here with made-up
answers only. **Not tested yet:** a real PS5, a real card, a real vision model on game pictures.

## What the owner does first
1. On the PS5: Settings → System → HDMI → turn **Enable HDCP** off (Sony's own switch; needed for any capture card). Help: [Black picture? (HDCP)](capture-card-troubleshooting.md).
2. PS5 HDMI out → Elgato **In**. Elgato **Out** → TV. Elgato USB → PC (a fast USB 3 port).
3. Close other apps that use the card. Then tell the command center: "the PS5 is connected".

## What a good MMORPG bot needs, and where we are

| Feature | Today | Next |
|---|---|---|
| Learn from your play, all keys and mouse | ✅ in the app | test in a real MMORPG |
| Stop, take over, time limit, practice | ✅ in the app | |
| Finds its own way with a map | ✅ mazes only | open land: two of three rules passed |
| Reads quests and messages | 🟡 built, not in the app | step 2, then a panel in the app |
| Notices when it is stuck and tries something else | 🟢 in the app, a switch (off at first) | try it in more games |
| Drinks a potion when health is low | 🟢 in the app for straight bars, a switch (off at first) | round health globes; try it in more games |
| Fights: right skill at the right time, dodges | 🟡 learned from you; mission AI has not passed | mission AI version 3 |
| Farming with a goal ("collect 20 herbs") | 🟡 test world only | needs the reader to count loot |
| Whole quests | ❌ failed twice in Flare (0 of 10) | reader, map and planner together |
| Knows it died, and goes back | ❌ | reader notices the message |
| Breaks and a daily limit | 🟡 time limit only | simple "rest" setting |
| Sums up the session for you | 🟢 in the app: play time, take-overs, potions, stuck (goals later) | "You got..., 3 new goals, stuck 2 times" |

Order: stuck, potion, session summary, reader panel (all four are in the app), then goals and quests. Each one is a simple switch with one sentence
next to it, and stays off until the player turns it on.

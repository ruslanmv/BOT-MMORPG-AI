# Optional plug-ins for the game coach (plan only, 2026-12-27)

> **Owner, 2026-12-27:** this project's priority is making models. The companion (voice, talking with the player) belongs in
> **GamePilot**, not here. This plan is kept as a handoff for GamePilot; BOT-MMORPG-AI only supplies the driving model and its advice.

The owner asked for a plan, not code yet: optional plug-ins around the coach (`devtools/drive/coach.py`), so a player can talk with it in
real time while playing. Every plug-in is **off until the player switches it on**, runs **on this PC first**, and moves to **OllaBridge Cloud**
only when the PC is too busy and the player is signed in with OllaBridge and has agreed. The coach works without any of them.

```mermaid
flowchart LR
  C[Coach: picture in, advice out] --> V[1 Voice out]
  M[Microphone] --> E[2 Ears] --> B[3 Smart answers]
  B --> V
  R[4 Mission reader] --> B
  C --> B
  B -. too heavy or not on this PC .-> O[OllaBridge Cloud, signed in and agreed]
```

## Where each plug-in runs

| Plug-in | What it does | On this PC (first choice) | When too heavy: OllaBridge Cloud | What leaves the PC in the cloud case |
|---|---|---|---|---|
| 1 Voice out | says "left", "brake!", answers | Windows' own voice (offline, no install), or SonicAgent on loopback | SonicAgent's online service (`BOTMMO_SONIC_URL`, https) | the words to say |
| 2 Ears | hears "coach what now", "coach quiet" | Windows' offline recognizer, a few fixed phrases only; the DualSense headset microphone works | SonicAgent transcription, for free questions | the question as sound, only while a button is held |
| 3 Smart answers | answers free questions ("where is the mission?", "which way to the bridge?") from what the coach knows | OllaBridge Local with a local model (Ollama) | OllaBridge Cloud chat (a route alias may pick the model; the served model is recorded) | the question and the coach's short state as text; **no pictures** unless the player allows them once more |
| 4 Mission reader | reads the goal on screen (already in the app: "To read the missions") | qwen2.5vl:7b in Ollama (downloaded 2026-12-27) | an OllaBridge Cloud vision model, with the app's own consent question | one picture every few seconds |

"Too heavy" is measured, not guessed: the plug-in moves to the cloud only when `system_health` says busy or full, or when one answer takes more than
2 s on the PC (voice: 0.5 s), and it says so on screen. Offline stays the default; the cloud never gets more than the table says.

## Rules for all of them

1. Off by default; one switch each, in the coach window and as a command-line option.
2. The coach's advice never waits for a plug-in: they run beside it, and a slow answer is dropped, not queued.
3. Nothing heard or said is stored, except an optional text log the player turns on.
4. The microphone listens for the fixed phrases only, or only while the player holds a key (free questions).
5. Cloud: only with the player signed in with OllaBridge (`~/.config/botmmo/pair.json`), after a clear yes; cost $0 unless the owner says otherwise. Keys are never printed or stored in the project.
6. Commercial games: pictures stay on this PC unless the player allows the cloud for them; nothing from them is published.

## Other plug-ins worth adding later

| Plug-in | Idea |
|---|---|
| 5 Route guide | the player says where to go; the mission reader and the map give "next turn left in 200 m" |
| 6 Session summary | after playing: what the coach got right and wrong, read from the log (like the app's "Your session") |
| 7 Recorder by voice | "coach record" and "coach stop" start and end a driving lesson without the keyboard |

## Steps and their tests

| # | Step | Passed when |
|---|---|---|
| 1 | Voice out, offline | a new piece of advice is said within 0.3 s; the same advice is not repeated; at most one word every 1.5 s, but "brake" cuts in |
| 2 | Ears, fixed phrases | 9 of 10 spoken commands understood with the game's sound on; fewer than 1 false command in 10 minutes of play |
| 3 | Smart answers, local | answers in under 2 s on this PC while the coach runs, and the coach's advice is never late because of it |
| 4 | The cloud switch | with OllaBridge Cloud signed in and agreed, the same answers; without the yes, nothing goes out (a test proves it) |
| 5 | A real drive with voice | the owner drives 10 minutes with voice on and says whether it helps or distracts |

Draft code for steps 1 and 2 was started and taken back on the owner's word; the design above is what to build when the owner says go.

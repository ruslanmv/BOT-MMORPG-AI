# "Make your own gaming AI": seven short videos for beginners

Owner's request, 2026-12-29: simple short videos that show teenagers (about 15) how to use the app and make their own AI. The BOT session
gives the facts and the app recordings, the AI Video Studio makes the videos, the owner approves each one before anything is public.

## Rules for every video
- **One video, one thing.** 45 to 60 seconds, wide (16:9) and phone (9:16) made together. The trailer: 30 seconds.
- **First 3 seconds: the result.** Then the steps. At most 4 steps, each with its big number.
- **Short sentences, everyday words.** Not: dataset, epoch, inference, neural network. Say: your recording, practice, AI.
- **Real app, real game, real score.** Zoom in on the button, circle it, say its name exactly as on the screen. Waiting time is cut, and the video says so ("2 hours later").
- **Show one mistake of the AI** in the series trailer and in video 4. No "always wins", no "while you sleep".
- Same robot, same colours, same sound in all seven. End card: one next video, nothing else.
- Free games only. No Genshin, GTA or other commercial game in the picture (publishing guardrail).
- Section 4 of `docs/video-tutorials-handoff.md` stays valid (voice, captions, AI-voice note, credits).

## The seven videos

| # | Title | The one thing | Ends with |
|---|---|---|---|
| 0 | **Make your own gaming AI** (trailer, 30 s) | You play. It learns. It plays. | Watch video 1 |
| 1 | **Install it in 1 minute** | From download to the first screen | Video 2 |
| 2 | **Watch an AI play** | Download a ready AI and press ▶ Play | Video 3 |
| 3 | **Teach your AI** | Record 5 minutes of your own play | Video 4 |
| 4 | **Train it. Is it any good?** | Approve, wait, read the score | Video 5 |
| 5 | **Let it play your game** | Practice first, then ▶ Play my game, F9 = you again | Video 6 |
| 6 | **Make it smarter** | Three tricks for a better AI | Video 0 |

### 0 · Make your own gaming AI
1. A free game plays by itself, nobody at the keyboard. "Nobody is touching this keyboard."
2. The AI makes a silly mistake. "Okay, it's not perfect."
3. Three fast pictures: play, train, ▶ Play. "You play. It learns. Then it plays."
4. "No code. Free. On your own PC. Let's make yours."

### 1 · Install it in 1 minute
1. GitHub page → **Releases** → the `.exe`. "Windows 10 or 11. That's all you need."
2. Run it. If Windows shows a blue warning: say what it is ("our app is new and not signed yet"), show the page it came from.
3. The app opens. **Dashboard**: pick your game.
4. "Done. Next: watch an AI play."

### 2 · Watch an AI play
1. **ModelHub → Download models**. "Every card is an AI somebody already trained."
2. Tap **🎮 Runnable**, choose **FlightGear**, **Download**. Why FlightGear: of our published AIs with a ▶ Play button it is the only one whose game is a normal Windows download ([flightgear.org](https://www.flightgear.org/download/)). SuperTuxKart, CarRacing and
   Miniworld need a Python add-on: a beginner would be stuck there. Football has no ▶ Play in the app yet.
3. The app says if the game itself is missing and gives the link. Show that honestly.
4. **▶ Play**. "Now lean back." Then **■ Stop**.

### 3 · Teach your AI
1. **Premium · AutoTeach** → "What should your AI learn?" → **🎮 To play the game**.
2. "How long": 5 minutes. **Start (5 second countdown)**, click your game, a sound says go.
3. Play normally. "Do ONE thing again and again. One track. One farm route."
4. "It saves your game picture and your keys. Not your chat. Your recording stays on your PC."

### 4 · Train it. Is it any good?
1. **Approve and train**. "Your PC practises now." Cut: "a while later".
2. The score: "**100 points** would be: the same keys as you, every moment. A wrong key costs points, a forgotten key too." Next to it: the score without looking at the picture.
3. "Not yet"? Show that screen too. "Not a fail. It needs more of your play."
4. "Checked on play it never saw. No cheating."

(The number in the video is the real one from the recorded training, whatever it is.)

### 5 · Let it play your game
1. **👀 Practice (presses nothing)**: it shows the keys it would press.
2. "Many online games ban bots. Check your game's rules first." Tick the box.
3. **▶ Play my game**. Hands off.
4. Touch a key, or **F9**: "You're back in control."

### 6 · Make it smarter
1. "Record again. Your AI learns from ALL your recordings of that game."
2. "One thing per recording. Not a bit of everything."
3. Switch on **Get unstuck** and **Drink a potion**.
4. Side by side: first AI, better AI, with both real scores.

## Who films what

| Recording | Where | State |
|---|---|---|
| App screens of video 2 and ▶ Play of FlightGear | BOT session, cloud (`devtools/ui_checks/howto_record.js`) | recorded 2026-12-29, in the private handoff dataset `how-to/video2/`; the smooth flight is the PC film of 2026-12-23 (job 2026-12-23-ea1e9c); "You need the game first" is in `how-to/video2/missing/` |
| Video 4: a real training and its score | BOT session, cloud, with the practice game | can be made now |
| Video 1: installing on real Windows | owner's PC, after the new release | waits for the release |
| Videos 3 and 5: real person, real keys, real game | owner's PC with a free game from a normal download (SuperTuxKart from its own website, or Veloren) | waits for the owner's first full run; **if the AI does not play well enough, we say so and improve it before filming** |
| Videos 0 and 6 | from the recordings above | last |

**Order:** video 2 first, as the sample for style. The owner says yes or changes it. Then 4, 1, 3, 5, 6, 0.

## Handing over
Each app recording comes as 1920×1080, 30 pictures a second, without a mouse jumping around, plus a small list: second, button, position. No private folder names, keys or accounts in the picture.

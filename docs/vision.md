# 🎮 Our aim: create your own gaming AI

**Teach it. Train it. Challenge it. Share it.**

BOT-MMORPG-AI should let anyone, also a 15-year-old who never wrote code, make their own gaming AI:

1. 🎮 **Choose a game.**
2. ✨ **Create an AI** and give it a name, like *Max*.
3. 🙋 **Show it how to play**: you play, it watches.
4. 🧠 **Watch Max learn.**
5. ⚔️ **Test Max** against another AI.
6. 🔍 **See where Max is weak.**
7. 💪 **Make Max better** (it also learns from its own mistakes).
8. 🛒 **Share Max** with friends, once it passes the test and is approved.

While playing, they learn how AI really works.

## Who it is for

| Who | What they get |
|---|---|
| Gamers | Their own AI gaming companion |
| Teenagers | A fun way to learn about AI |
| Students | Real machine-learning experiments |
| Researchers | Fair, repeatable tests of game AIs |
| Game developers | Tools to build and test game agents |

## What we have and what is next (honest status)

| | Status |
|---|---|
| 🙋 Teach by playing ("I'm the teacher", ▶ Play my game) | ✅ in the app |
| 🔁 Learn from its own mistakes | ✅ in our model factory and the Mission Manager; 🟡 not yet a button in the app |
| 🏆 Honest public tests (wins **and** fails) | ✅ [AI Lab page](benchmarks.html), built from our result files |
| 🌍 Many games | ✅ [Game Library](games.html) |
| 🛒 Get ready-made AIs | ✅ Model Store in the app (approved models only) |
| 💻 Runs on your own PC | ✅ |
| 🔓 Open source | ✅ |
| ⚔️ AI Arena (watch two AIs compete) | 🟡 our bots already compete in tests; no arena screen yet |
| 🗣️ Missions in plain words ("collect 10 herbs in 5 minutes") | ✅ first version in our mission world (`bot-ai mission "..."`, offline rules or an OllaBridge model, always checked and shown back first); 🟡 not in the app screen yet |
| 🌐 Skills that carry over to new games | 🧪 research (Smart Base) |
| 🧩 For developers: `bot-ai` command and `bot_mmorpg.engine` (Environment, Agent) | ✅ first version: list games and models, test AIs in our mission world, how to play each AI |

**Our most important test of all:** can someone who never trained an AI make a useful one by themselves? We measure
that too, the same honest way.

## How we build it (rules)

- **Add, never break**: new features are small additions; everything that works keeps working.
- **Honest results**: the rule to pass is written before the test, the test runs once, fails are shown too.
- **Safe sharing**: only approved models are shared; nothing leaves your PC unless you choose to share it.
- **Simple words first**: technical details stay one click away, for those who want them.

Next big idea (design only): the [AI Learning Lab](learning-lab/architecture.md): teachers, judges and coaches that work for many games.

Plan for the next steps: [Evolution plan](claude-session-handoff.md) · How AIs are tested: [AI Lab](benchmarks.html).

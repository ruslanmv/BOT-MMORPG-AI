# 🎮 BOT-MMORPG-AI - Gamer's Setup Guide

**Welcome, Gamer!** 👋

This guide shows you, step by step, how to get your own gaming AI. You don't need to code. You install an app, watch an AI play, and then teach your own.

| | Part | Time |
|---|---|---|
| 1 | [Install the app](#-part-1-install-the-app) | a few minutes |
| 2 | [Watch an AI play](#-part-2-watch-an-ai-play) | 10 minutes |
| 3 | [Get your game ready](#-part-3-get-your-game-ready) | 5 minutes |
| 4 | [Teach your AI](#-part-4-teach-your-ai) | 10 minutes |
| 5 | [Train it and check it](#-part-5-train-it-and-check-it) | depends on your PC |
| 6 | [Let it play](#-part-6-let-it-play) | as long as you like |
| 7 | [The classic way](#-part-7-the-classic-way) | if you want every setting |
| 8 | [Tips](#-part-8-tips) | |

🎬 **Rather watch?** Short videos are in our [Game Library](https://ruslanmv.com/BOT-MMORPG-AI/games.html).

---

## 📋 What You'll Need (Checklist)

- [ ] A Windows PC (Windows 10 or 11)
- [ ] A game. No game yet? [SuperTuxKart](https://supertuxkart.net/) and [FlightGear](https://www.flightgear.org/) are free.
- [ ] At least 5 GB of free disk space
- [ ] An NVIDIA graphics card makes training much faster, but you can start without one

You do **not** need to install Python. The app brings its own.

---

## 🚀 Part 1: Install The App

1. Open the [Releases](https://github.com/ruslanmv/BOT-MMORPG-AI/releases) page.
2. Under the newest version, download the file that ends with **`setup.exe`**.
3. Double-click it and follow the steps.
4. Start **BOT-MMORPG-AI**.

**Windows shows a warning?** Our app has no paid signature yet, so Windows doesn't know it. Check that you downloaded it from the page above. Then click **More info** → **Run anyway**.

![The app's start page](docs/images/launcher/dashboard.png)

✅ **Success!** The app is running.

---

## 🍿 Part 2: Watch An AI Play

See what an AI can do before you make your own. We take **FlightGear**, a free flying game.

1. Install [FlightGear](https://www.flightgear.org/download/) (it's a big download).
2. In our app, open **ModelHub** → **Download models** → **🎮 Runnable**.
3. Find **FlightGear** and click **Download**.
4. Click **▶ Play**. The game opens and the AI keeps the wings level, even in the wind.
5. Click **■ Stop** any time.

![Download models: the Runnable AIs can really play](docs/images/model-store/store-runnable.png)

This AI does one job: it keeps the wings level. It can't take off or land.

✅ **Success!** You've seen a real AI play.

---

## 🎮 Part 3: Get Your Game Ready

Your AI learns best when the game always looks the same.

1. **Open your game** and log in.
2. **Choose one thing to teach:** one lap, one path or one farming spot. Start small!
3. **Always start at the same place.**
4. **Keep the same graphics settings and window size** when you teach and when the AI plays.

**Example with Genshin Impact:** start at the bridge of Mondstadt and look towards Thousand Winds Temple.

![Starting Position](./assets/images/posts/README/step-0.png)

Set the time in the game to **12:00**, so the light is always the same.

![Time Setting](./assets/images/posts/README/step-2.png)

> ⚠️ **Many online games forbid bots and can ban your account.** Genshin Impact is one of them. Read the rules of your game first. You use the app on your own PC and at your own responsibility.

✅ **Success!** Your game is ready.

---

## 🎓 Part 4: Teach Your AI

Now you play and the AI watches.

1. On the **Dashboard**, choose your game.
2. Open **Premium · AutoTeach**. ("Premium" is only its name. It's free.)
3. Click **Get started** → **To play the game**.

![What should your AI learn?](docs/images/teach-goal-question.png)

4. **How long:** 5 minutes is a good start. **Keys:** leave "All my keys + mouse".
5. Click **Start (5 second countdown)**, then click your game. A sound tells you when it begins.
6. Play! Do the same thing again and again.

**Good to teach:** the same route a few times, the same enemies, the same lap.

**Better not:** menus, cutscenes, or standing around.

The app looks only at your game window. It doesn't save what you type in the chat, and your recording stays on your PC.

💡 **Tip:** record a few times. Your AI learns from all your recordings of this game.

✅ **Success!** Your AI has something to learn from.

---

## 🧠 Part 5: Train It And Check It

1. Click **Show the training plan**.
2. Choose **Quick**, **Normal** or **Long (best)**. Take Quick the first time.
3. Click **Approve and train**. The app shows how much time is left. You can close your game: that makes it faster.

Then the app tests your AI on parts of your play it has never seen:

| The app says | What it means |
|---|---|
| ✓ **Your AI plays like you** | Good! Go to Part 6. |
| **Not yet** | It needs more practice. Record 10 minutes more of the same thing and train again. |

"Not yet" is normal the first time. The points say how well your AI copies you. They don't say that it wins the game.

⚡ **NVIDIA card?** Open **Settings** → **System Tools** → **Install GPU PyTorch**. Training gets much faster.

✅ **Success!** Your AI is trained.

---

## 🤖 Part 6: Let It Play

1. Open your game and go to **the same starting place**.
2. In our app, look at step **4 ▶ Play**. Check that the name of your game window is right.
3. Try **👀 Practice** first: the app shows what the AI would press, but presses nothing.
4. Read the sentence about online games and tick the box.
5. Click **▶ Play my game** and go to your game.

![Step 4: Practice or Play my game](docs/images/teach-to-play.png)

**You are always the boss:**

- **Touch your keys or mouse:** the AI lets go at once. It goes on two seconds after you stop.
- **Click another window:** the AI waits.
- **■ Stop** ends it. The app also shows a stop key, for example **F9**.

![Your AI is playing](docs/images/teach-playing.png)

**It doesn't work well yet?**

| Problem | Try this |
|---|---|
| It stands still | Start at the same place and with the same graphics settings as in your recording |
| It gets stuck | Tick **🧗 Get unstuck**, and record how you walk around obstacles |
| It does strange things | Record more play of the same thing and train again |

✅ **Success!** Your own AI is playing.

---

## 🔧 Part 7: The Classic Way

The app has a second way, with every setting in your hands. You choose the type of AI, and you judge yourself if it's good. New here? Take Part 4 first.

1. **Teach (Record)** → **Start recording**, play 10 to 15 minutes, then stop.
2. **Train Brain** → choose your recording and start the training.
3. **ModelHub** → **My models** → **Set Active**.
4. **Run Bot** → **START BOT**.

![Teach (Record): record your play](docs/images/launcher/teach.png)

![Run Bot: start your AI](docs/images/launcher/run-bot.png)

More pictures: [Gamer Guide](GAMER_GUIDE.md).

---

## 🎯 Part 8: Tips

- **One job for each AI.** An AI for one route learns faster than an AI for everything.
- **More play of the same thing = smarter AI.**
- **Play the way you want it to play.** It copies your mistakes too!
- **Stay nearby** while your AI plays.
- **Close other programs** if your PC gets slow.
- **Little space on your disk?** In **Settings** → **Recordings** you can save new recordings on another drive.

---

## ❓ Common Questions (FAQ)

### Q: Do I need to know programming?
**A:** Nope! Just follow this guide.

### Q: Will I get banned?
**A:** It can happen. Many online games forbid bots. Read the rules of your game, and use the app at your own risk. Free offline games are the safe way to learn.

### Q: Can I use this against other players?
**A:** Please don't. It's not fair to them, unless the game is made for bots.

### Q: My game is not in the list. Will it work?
**A:** Type the name of your game and try it. The app isn't limited to certain games. How well it works depends on the game and on your recordings.

### Q: Can I use this with a PlayStation or a Switch?
**A:** The AI can **watch** a console through a capture card and learn to see what's on the screen. It can't press the buttons of a console. "To play the game" works with PC games.

### Q: How much does this cost?
**A:** FREE! It's open source (Apache 2.0 license).

### Q: I'm stuck! Where can I get help?
**A:** Join our Slack community: [#bot-mmorpg-ai](https://ruslanmv.slack.com/archives/C0A5N63DKSS)

---

## 🆘 Getting Help

### If Something Goes Wrong

1. **Read the message** - it usually tells you what's wrong
2. **Check our GitHub Issues**: [Issues Page](https://github.com/ruslanmv/BOT-MMORPG-AI/issues)
3. **Ask in Slack**: [#bot-mmorpg-ai](https://ruslanmv.slack.com/archives/C0A5N63DKSS)
4. **Email**: contact@ruslanmv.com

### When Asking For Help, Include:

- What you were trying to do
- The exact message (a screenshot helps!)
- Your Windows version and the version of our app
- What you've already tried

---

## 👨‍💻 For Coders: Without The Installer

<details>
<summary>Click to open the command-line way</summary>

You need [Python](https://www.python.org/downloads/) 3.9, 3.10 or 3.11 (tick "Add Python to PATH") and [Git](https://git-scm.com/download/win).

```bash
git clone https://github.com/ruslanmv/BOT-MMORPG-AI.git
cd BOT-MMORPG-AI
pip install -e .
```

| Step | Command | Keys |
|---|---|---|
| Record | `python versions/0.01/1-collect_data.py` | `T` pause, `Q` stop and save |
| Train | `python versions/0.01/2-train_model.py` | |
| Play | `python versions/0.01/3-test_model.py` | `T` pause, `ESC` stop |

With `make`: `make install`, `make collect-data`, `make train-model`, `make test-model`.

To start the whole app from the source code you also need [Rust](https://rustup.rs/). See the [README](README.md).

</details>

---

## 🎉 Congratulations!

You've successfully set up your AI gaming bot! Here's what you accomplished:

- ✅ Installed the app
- ✅ Watched an AI play
- ✅ Recorded your gameplay
- ✅ Trained an AI on your playstyle
- ✅ Let your own AI play!

**Welcome to the future of gaming!** 🚀

### What's Next?

- Experiment with different routes
- Train multiple bots for different tasks
- Share your results in our community
- Help other gamers get started!

### Show Off Your Bot!

Got cool results? Share them!
- Post in our Slack channel
- Tweet with #BOTMMORPGAI
- Make a YouTube video

---

## 📚 Additional Resources

- **Main README**: [README.md](README.md) - Technical documentation
- **Contributing**: [CONTRIBUTING.md](CONTRIBUTING.md) - Want to improve the bot?
- **Changelog**: [CHANGELOG.md](CHANGELOG.md) - What's new in each version

---

## ❤️ Thank You!

Made with ❤️ by **Ruslan Magana Vsevolodovna**

- 🌐 Website: [ruslanmv.com](https://ruslanmv.com/)
- 📧 Email: contact@ruslanmv.com
- ⭐ Star this repo if it helped you!

**Happy Farming!** 🎮✨

---

*Remember: Use responsibly and respect your game's Terms of Service. This is an educational project!*

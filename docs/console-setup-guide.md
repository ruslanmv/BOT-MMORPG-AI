# 🎮 Connect your PS5 or Switch, step by step

You need about 15 minutes. You only do most of this **one time**.

![The console goes into the card, the card goes to your TV and to your PC](images/diagram-console-capture.svg)

## What do you want to do?

| I want the AI to… | Use | Works today? |
|---|---|---|
| **see my game** and read my missions | **Way 1:** a capture card, like Elgato | ✅ In the app. We are testing it with a real PS5 now. |
| **learn from my buttons** | **Way 2:** PS Remote Play (PS5 only) | ⏳ Not yet. You can already install it. |

A capture card sends **picture and sound**. The AI can watch, but it can't press buttons on your console.

---

## 🅰️ Way 1: capture card (PS5, Switch, Switch 2)

**You need:** the console, the card, **two HDMI cables**, the card's USB cable, a TV and your PC.

### Step 1: turn off HDCP (PS5 only)
HDCP is a copy protection for films. With it on, the picture is black.
1. Plug the PS5 **straight into the TV**, without the card.
2. On the PS5: **Settings → System → HDMI**.
3. Turn **Enable HDCP** **off**.

On a **Switch** you can skip this. Put it in its **dock**.

### Step 2: plug in the cables
1. Console → card **HDMI IN**.
2. Card **HDMI OUT** → TV.
3. Card **USB** → a **USB 3** port on your PC (often blue, or marked SS).

✅ *You should see the game on your TV as always.*

### Step 3: close other apps
Close **Elgato 4K Capture Utility**, OBS and GamePilot. Only one app can use the card at a time.

### Step 4: choose the card in our app
1. Open BOT-MMORPG-AI → **⚙️ Settings → Capture card**.
2. Press **↻ Refresh** and pick the card with the **★**. (Not your webcam!)
3. Press **Test**.
4. Press **Use this source**.

✅ *You should see your console's picture and the word "Ready".*
❌ *Black? [Fix it here](capture-card-troubleshooting.md).*

### Step 5: let the AI read your missions
1. Install and start **OllaBridge Local** on your PC. In **Settings → AI Teacher**, choose a model that can read pictures.
2. Open **Premium · AutoTeach → 📜 To read the missions**.
3. Press **👀 Start reading** and play.

![Three choices: to see the game, to play the game, to read the missions](images/console/1-choose.png)

The app shows your goal and what people say. More: [Read the missions](read-missions.md).

---

## 🅱️ Way 2: PS Remote Play (PS5)

PS Remote Play is Sony's free app. It shows your PS5 in a window on your PC. **You play with your own controller.** Our app
can't learn from it yet, but you can get everything ready.

**You need:** Windows 10 or 11, your PS5, your DualSense, a **USB cable** and good internet (15 Mbps is best).

### Step 1: install it on your PC (one time)
1. Open [Sony's download page](https://remoteplay.dl.playstation.net/remoteplay/lang/en/1100001.html).
2. Read the two texts, tick the box and press **Download**.
3. Open the file and press **Next** until it is done. The folder it suggests is fine.
4. If it asks to download extra software, follow the steps on the screen.

### Step 2: switch it on in your PS5 (one time)
1. **Settings → System → Remote Play → Enable Remote Play → on**.
2. Do you want to wake the PS5 from your PC? **Settings → System → Power Saving → Features Available in Rest Mode**. Turn on
   **Stay Connected to the Internet** and **Enable Turning On PS5 from Network**.

### Step 3: play
1. Turn on the PS5.
2. Plug your DualSense into the **PC** with the USB cable.
3. Open **PS Remote Play** and press **Sign In**. Use the **same account** as on your PS5.
4. Press **PS5** and wait until it finds your console.

✅ *You should see your PS5 in a window, and your controller should move the menu.*

---

## 🛟 Something is wrong?

| Problem | Try this |
|---|---|
| Black picture | [HDCP help](capture-card-troubleshooting.md) |
| The card is not in the list | Another USB 3 port, then **↻ Refresh** |
| "The card is in use" | Close Elgato's app, OBS and GamePilot |
| Dark or strange colours | PS5: **Settings → Screen and Video → Video Output → HDR → Off** |
| Remote Play can't find the PS5 | Is the PS5 on? Same account? Try it close to the PS5 first |

**Keep it safe:** never share your password or a code from Sony with anyone, and not with an AI either. Our app never asks for
your PlayStation account. Are you under 18? Ask a parent before you sign in or buy anything.

*Remote Play steps from Sony's page, HDCP steps from Elgato's page, both read in December 2026.*

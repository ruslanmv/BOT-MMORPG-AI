# 🖤 Capture card: black picture? (HDCP)

Your console is on, the TV shows the game, but the app shows **black**? Most of the time the reason is **HDCP**.

## What is HDCP?

HDCP is a copy protection in the picture that goes through your HDMI cable. It stops people from recording films and TV shows. **An Elgato card
cannot show a picture that HDCP protects.** So for games, HDCP must be off. PlayStation gives you a switch for it.

Elgato explains it here: **[HDCP and Elgato capture devices](https://help.elgato.com/hc/en-us/articles/360040482032-HDCP-and-Elgato-Capture-devices)**

## 🎮 PlayStation 5 and PS5 Pro

HDCP is **on** when you buy a PS5. Turn it off one time:

1. Plug the PS5 **straight into your TV**. Leave the Elgato out for now.
2. On the PS5, open **Settings → System → HDMI**.
3. Turn **Enable HDCP** **off**.
4. Now connect: PS5 → card **HDMI IN**. Card **HDMI OUT** → TV. Card **USB** → PC.
5. In our app: **Settings → Capture card → Test**. You should see "Ready".

[Elgato's steps for PS5](https://help.elgato.com/hc/en-us/articles/360040482032-HDCP-and-Elgato-Capture-devices#h_01M6SCB96SMW4AN8H51JYF2TFW)

## 🕹️ Nintendo Switch and Switch 2

HDCP is **off** for games. You don't have to change anything. It turns on when you open an app like Netflix or Hulu.

- Still black after you closed that app? **Restart the console.**
- The Switch must sit in its **dock**, because the picture comes out of the dock's HDMI port.

[Elgato's help for Switch](https://help.elgato.com/hc/en-us/articles/360040482032-HDCP-and-Elgato-Capture-devices#h_01G2MFT16M4G601J97BFRWP8AC)

## Still black? Check these

| Check | What to do |
|---|---|
| Is the console awake? | Wake it up and open a game. |
| Is a film or TV app open? | Close it. Films are always protected. If it stays black, restart the console. |
| Are the cables the right way round? | Console → **HDMI IN**. TV → **HDMI OUT**. |
| Does another app use the card? | Close Elgato's **4K Capture Utility**, OBS and GamePilot. Only one app can use the card at a time. |
| Is it dark or are the colours strange? | HDR may be the reason. On PS5: **Settings → Screen and Video → Video Output → HDR → Off**. |
| Is it slow or jumpy? | Use a **USB 3** port (often blue, or marked SS). |
| Is the right card chosen? | Settings → Capture card → **↻ Refresh**, pick the one with ★, then **Test**. |

## 📸 See what the card sees

In **Settings → Capture card**, press **Test**: the app shows you the picture from your console. **📸 Take a picture** saves
a full-size picture on your PC. Nothing is uploaded.

Working with an AI helper like Claude Code on this PC? It can take the same picture with its `card_screenshot` tool. The
helper then sees what is on your screen, so close anything private first.

## Which consoles?

| Console | HDCP, says Elgato | Our app |
|---|---|---|
| **PS5, PS5 Pro** | on, you can turn it off | ✅ **our focus now** |
| **Switch, Switch 2** | off for games | ✅ **our focus now** |
| [PS4, PS4 Pro](https://help.elgato.com/hc/en-us/articles/360040482032-HDCP-and-Elgato-Capture-devices#h_01G2MFS5W8Z8C301TSSZ2NFB7Y) | on, turn it off in Settings → System | should work, tested later |
| [Xbox One, Series X and S](https://help.elgato.com/hc/en-us/articles/360040482032-HDCP-and-Elgato-Capture-devices#h_01G2MFSW249BRR2SVW987CVCFV) | off for games | should work, tested later |
| [iPhone, iPad](https://help.elgato.com/hc/en-us/articles/360040482032-HDCP-and-Elgato-Capture-devices#h_01G2MFTM0GBRRSPYA9MBKBTR1Q) | off for games | should work with an HDMI adapter, tested later |
| [Android](https://help.elgato.com/hc/en-us/articles/360040482032-HDCP-and-Elgato-Capture-devices#h_01G2MFTFC9R3R6ZA1X961SK7WG) | different for each phone | try it |
| [PS3](https://help.elgato.com/hc/en-us/articles/360040482032-HDCP-and-Elgato-Capture-devices#h_01G2MFSAAXKYW1R5YC502ZQC0J) | always on | ❌ not over HDMI |
| [Google Stadia](https://help.elgato.com/hc/en-us/articles/360040482032-HDCP-and-Elgato-Capture-devices#h_01G2MFTA7683F83FZ8Q0RT59RT) | always on | ❌ |
| [DVD and Blu-ray players](https://help.elgato.com/hc/en-us/articles/360040482032-HDCP-and-Elgato-Capture-devices#h_01G2MFTM0GBRRSPYA9MBKBTR1Q123) | always on | ❌ |
| [Netflix, Disney+ and others](https://help.elgato.com/hc/en-us/articles/360040482032-HDCP-and-Elgato-Capture-devices#h_01G2MFTM0GBRRSPYA9MBKBTR1Q123456) | always on | ❌ |

The app uses the picture from the card, so it does not matter much which console sends it. But we have **not tested real
consoles yet**; the PS5 is first.

**Please don't try to trick HDCP.** We only use the switch your console gives you. Films and TV shows stay protected, and
that is fine: our AI plays games.

*Steps and HDCP facts from Elgato's page, read in December 2026.*

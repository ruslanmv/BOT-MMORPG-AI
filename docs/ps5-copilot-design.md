# PS5 co-pilot: how the app manages the play (design, 2026-12-27)

The owner asked for a design in which the app runs the AI on the PS5: it looks, decides and acts. This is the design. **Only the watching and
learning parts may be built now.** The acting part (mode 3) needs the owner's decision, an accessory and a change of the project rule
"no console control". Parent plan: [ps5-mission-partner.md](ps5-mission-partner.md).

```mermaid
flowchart LR
  P[PS5] -->|picture, Elgato| E[Eyes: scene, road, goal]
  D[Your DualSense] -->|buttons, read only| M
  E --> C[Chooser: drive, walk, talk, menu, unknown]
  C --> X[Expert: next action]
  X --> M{App: mode and safety}
  M -->|1 coach| Y[Screen and voice: you press]
  M -->|2 shadow| R[Compare with what you pressed]
  M -.->|3 hands, not built| B[Switch board] -.-> A[Access controller] -.-> P
```

## Two ways to see, one way to press

| | Capture card (Elgato) | PS Remote Play window |
|---|---|---|
| Picture | the PS5's own picture, 60 a second, not compressed | sent over the network, compressed, can stutter |
| Measured delay | 0.143 s (20 of 20 presses) | not measured yet |
| Needs | the card and its cable | Remote Play open, the PS5 on the same network |
| Buttons from the PC | **no**: a card only carries picture and sound | **only from a real controller**; fake ones are refused (crash, 2026-12-27) |

Both are only eyes. The app can take its picture from either, the card first. To press buttons, both need the same hands: the Access controller and switch board below.
With Remote Play, the owner's DualSense on the PC stays useful for lessons and for taking over.

## Three modes, one app

| Mode | What the app does | Who presses | State |
|---|---|---|---|
| 1 Coach | shows and says the next step ("turn left", "brake") | you | may be built now |
| 2 Shadow | decides silently; the app compares its choice with your buttons | you | may be built now, needs lessons |
| 3 Hands | closes the switch inputs of Sony's Access controller | the app, you can always take over | **owner's decision first** |

Every expert gives the same answer in all modes: `{steer: -1..1, gas: 0..1, brake: 0..1, press: [buttons], sure: 0..1}`. So mode 3 would add one small
part and change nothing in the AI. An expert goes from 2 to 3 only after it passed its test in mode 2.

## Mode 3: what is known and what is not

Sony says ([support](https://www.playstation.com/en-us/support/hardware/access-expansion/),
[product page](https://www.playstation.com/en-us/accessories/access-controller/)): four 3.5 mm ports for each Access controller, for outside buttons and
switches; its USB port takes no accessories; one or two Access controllers can be combined with a DualSense as one player.

Sony's pages do **not** say whether a computer may close the switches, or what the ports need electrically. So before buying: ask Sony's support in writing and
read the current terms of PlayStation and the game. Possible consequences for the account are the owner's to weigh.

- **Parts:** one or two Access controllers and a USB relay board with isolated contacts (8 channels). Price to be looked up when the owner decides.
- **Eight switches at most:** steer left, steer right, gas, brake, cross, circle, triangle, L1. Switches are on or off, so steering and gas are short pulses: rougher than a stick.
- **Not used:** a pretend gamepad inside Remote Play, boxes that pretend to be a controller, anything that gets around Sony's checks.
  Seen on this PC (2026-12-27): PS Remote Play 9.5.1 crashed right after the login, 18 times, while a virtual gamepad driver (Oculus ViGEmBus) and the
  Interception keyboard driver were installed, and ran normally once both were off. So a pretend gamepad is not only against the rule: Sony's app reacts to them.
- **Price:** Sony's list price was 89.99 USD at launch; Sony's own US store showed 54.99 to 59 in December 2026 (check before buying).

## Safety, the same in every mode

1. Starts in Coach. Mode 3 is off, and switched on by the owner for one session at a time.
2. **Your controller wins:** any button or stick you move releases everything for 3 seconds.
3. **Stop** in the app and on the keyboard. The board itself opens all switches when it hears nothing for 0.2 s, also if the PC freezes.
4. Scene unknown, menu, shop, chat, online or sign-in screen: release everything and ask you.
5. Story mode only. Never GTA Online, never purchases.
6. Pictures, recordings and models of the game stay on this PC and are never published.

## Time

The picture arrives 0.143 s after a press (20 presses, 0.127 to 0.170; `play_delay.py`). With 0.03 s of thinking and an unmeasured time for the board, the AI reacts to a road
that is about 0.2 s old. Shadow mode must be tested with that delay, or it looks better than it is.

## Steps and their tests

| # | Step | Passed when |
|---|---|---|
| 1 | Lessons: `drive_lesson.py`, 6 x 10 min of free driving, day and night | each recording is sound (its own report) and at least half of it is driving |
| 2 | Driving expert, trained on 5, checked on 1 it never saw | steering side right in 80 of 100 moments in which you steered; in 65 of 100 moments in which you **start** to steer, and there at least 10 points better than always the same side; steering error below "always straight" |
| 3 | Shadow mode in the app | the same numbers live, for 10 minutes on a new road |
| 4 | Coach mode in the app | you drive A to B by its advice alone, 8 of 10 |
| 5 | Decision about mode 3 | Sony's answer, the terms, the cost, the owner's yes |
| 6 | Hands on a test bench, no PS5 | every switch right 100 of 100; Stop within 0.2 s, 20 of 20 |
| 7 | Hands on an empty road, slowly | 8 of 10 without your help |

The limits in step 2 were fixed on 2026-12-27 before the first training (`passed` in `devtools/drive/drive_net.py`). "Same as a moment ago" was dropped as a comparison: it is nearly always right within a turn, so the start of a turn is judged instead. Copying a player is known to look good in step 2 and still drift off the road in step 7: lessons
must include small mistakes and their corrections.

## Results

| Date | Learned from | Checked on | Turns | Side right | Same side always | Turn starts right | Same side always | Steer error | Always straight |
|---|---|---|---|---|---|---|---|---|---|
| 2026-12-27 | first 4/5 of the driving in lesson 1 (night, 8 min, 3,467 moments) | its last fifth (880 moments) | 130 | 0.62 | 0.57 | 0.67 (79) | 0.54 | 0.153 | 0.101 |

First look only, not the test of step 2: one lesson, and the check is the end of the same drive. It learned a little about the side of a turn, but its steering
error is worse than never steering, and its training error kept falling while the check stayed weak: it learns this one drive by heart. More lessons come first.

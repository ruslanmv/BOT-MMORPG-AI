# Speed Dreams: a race driver that learns by practice

Speed Dreams 2.3.0 is a free, good-looking 3D racing game (code GPL-2 or later; some cars and tracks have their own licences:
read their readme files before using pictures). It has an official interface for robot drivers. We never bundle the game.

## Why this game
It is a younger relative of TORCS, where our driver already learned. So we can measure something we need for an AI that learns
new games by itself: **does knowledge from an older game make learning a new one faster?**

## The task
Alone on the track, 3 laps from a standing start, car `sc-boxer-96`. Score: the total time. The driver gets what the robot
interface gives every driver: its own car and the shape of the road (no pictures). It is a **hybrid**: a small neural network
chooses the speed, the braking and how far to leave the racing line; fixed code turns the wheel and the pedals. The code is the
one made for TORCS (`devtools/torcs/driver/botmmo.cpp`), with this car's setup.

## Tracks (fixed on 2027-01-01, before any training)
`devtools/speed_dreams/tracks.py`: asphalt circuits and roads that at least two of the three game drivers finish; tracks that also
exist in TORCS are never final tracks; the others are divided by a hash of their name.
- **Practice:** 19 game tracks and generated roads, seeds 1-400. **Check:** 8 game tracks and generated roads 5001-5024.
- **Final (our AI never drives them before):** hidden-valley, melbourne, sao-paulo, inuksuk, lombaro, prenzlau, and 20 new
  generated roads: from seed 9501 up, the first 20 that all three game drivers finish. They are made only when the final runs.

Not used: speedways (ovals) and dirt roads. The driver is not made for them and we say so.

## Rule (fixed on 2027-01-01, before any training)
Opponents, same car, same 3 laps, alone on the track: the game's own drivers simplix, dandroid and shadow. PASS when all hold:
1. our AI finishes all 26 final tracks;
2. it is faster than at least 2 of the 3 game drivers on at least 4 of the 6 game tracks and at least 14 of the 20 generated roads;
3. over all 26 tracks it is faster than itself before practice (the average of time / time before).

Car damage is shown in the results. The final runs once, after code and weights are frozen. Racing against other cars is not part
of this task.

## Before practice (one basic track and three generated roads, seconds for 3 laps)
| Track | Our driver, network silent | With the TORCS weights | simplix | dandroid | shadow |
|---|---|---|---|---|---|
| espie | 335.7 | 400.2 | 313.1 | 319.6 | 320.8 |
| gen-1 | 310.6 | - | 302.4 | 309.5 | 303.8 |
| gen-2 | 225.6 | - | 243.6 | 234.9 | 242.7 |
| gen-3 | 163.3 | - | 149.0 | 161.0 | 158.9 |

The fixed code works in the new game at once. The TORCS weights do not fit this car: the driver goes too fast into corners.

## Does TORCS help? (plan)
Two practice runs with the same number of races, the same tracks and the same random numbers: one from a silent network, one from
the TORCS weights. We compare the check score after every 10 rounds.

## Practice (2027-01-01, one run each)
32 check tracks, "beats" = faster than at least 2 of the 3 game drivers:

| Rounds | From a silent network | From the TORCS weights |
|---|---|---|
| 0 | 18 | 0 (7 not finished) |
| 10 | 24 | 30 |
| 20 | 27 | 32 |
| 30 | 27 | 31 |
| 40 | 32 | stopped (time limit) |
| 60 | 32 | |

**Does old knowledge help?** We repeated it with other luck, and with the TORCS numbers shuffled inside each layer (same size, no knowledge).
Check tracks won of 32:

| Rounds | Silent 1 | Silent 2 | TORCS 1 | TORCS 2 | TORCS shuffled |
|---|---|---|---|---|---|
| 0 | 18 | 17 | 0 | 0 | 1 |
| 10 | 24 | 15 | 30 | 13 | 1 |
| 20 | 27 | 25 | **32** | **32** | 5 |
| 30 | 27 | 26 | 31 | 31 | 8 |
| 40 | 32 | 23 | stopped | 32 | 11 |

After 20 rounds both TORCS starts won everything, the silent starts 25 and 27, the shuffled one 5. So it is the knowledge that helps, not just
other starting numbers. Two runs each: a clear hint, not yet a proof.

## Choice (practice and check tracks only)
On 87 practice and check tracks: the silent start after round 60 beats at least 2 of 3 on 87, the TORCS start after round 20 on 84;
both finish all. Frozen: the silent start, round 60 (`speed-dreams-results/frozen.json`). The weights are in the private backup.

## Final test v1 (2027-01-02, run once): **PASS**
| Rule | Needed | Result |
|---|---|---|
| Finished | 26 of 26 | **26 of 26** |
| Faster than at least 2 of the 3 game drivers, game tracks | 4 of 6 | **5 of 6** |
| The same on new generated roads | 14 of 20 | **20 of 20** |
| Time compared with itself before practice | below 1 | **0.951** |

On 19 of the 26 tracks it was faster than all three game drivers; on average its time was 0.981 of the fastest game driver's.
Seconds for 3 laps (all 26 in `speed-dreams-results/final.json`):

| Track | Our AI | Before practice | simplix | dandroid | shadow | Damage |
|---|---|---|---|---|---|---|
| hidden-valley | **545.3** | 580.6 | 561.1 | 585.1 | 566.3 | 0 |
| melbourne | **379.6** | 392.0 | 375.6 | 406.5 | 387.9 | 0 |
| sao-paulo | **324.5** | 331.8 | 333.0 | 326.9 | 339.6 | 0 |
| inuksuk | **354.6** | 359.7 | 379.9 | 382.0 | 386.5 | 0 |
| lombaro | 278.3 | 288.4 | 257.0 | 279.0 | 262.5 | 159 |
| prenzlau | **253.0** | 280.9 | 245.8 | 268.7 | 265.4 | 155 |

**The weather changes a little every time** (found by the Video Studio session after the final). The game draws the air temperature from
the second a race starts, in January -10 to -1 degrees. The final counts as it was driven, once. To know how safe it is, we drove the frozen
driver again at other start times, without changing anything:

| Later drives | Finished | Faster than at least 2 of 3 |
|---|---|---|
| Five game tracks, 16 each | 80 of 80 | 80 of 80 |
| Lombaro, 16 | **13 of 16** (Video Studio: 60 of 64) | 9 of 16 |
| 20 generated roads, 5 each | 99 of 100 | 99 of 100 |

So Lombaro is a real weak spot, and with less luck the final could have missed "26 of 26". The game drivers' times were measured once each.
Next version: practise at many temperatures (also summer ones), count a track only if it is finished at each of them, and a new set of final tracks.

**What it does not show:** racing among other cars, other cars than `sc-boxer-96`, ovals, dirt roads or rain. The AI gets the shape of
the road from the game, not a picture. The generated roads are like the ones it practised on; the six game tracks are not.

## As a download (public since 2027-01-02)
`devtools/speed_dreams/pack.py --video FILM` makes the store package: the driver's source, its learned numbers, its car setup, `install.py`, the
card, all results and the film. It refuses without a PASS or when a frozen file changed. The installer builds the driver on the player's PC.

The player's version drives like the frozen one. It differs in how it starts: it finds its numbers and car setup in its own folder, fills up for the
number of laps the player chose, and says hello in the way both game versions understand. (In 2.4.2 the old hello cleared more memory than the
game had reserved, and the game crashed.)

| Tried like a player would, 3 laps | Seconds |
|---|---|
| 2.3.0, espie (practice track), our installer | 309.3 (frozen driver: 309.3) |
| 2.4.2 (official Ubuntu files), espie with the 2.3.0 car and track | 310.0 |
| 2.4.2, Jarama: a track it had never seen | 320.7, finished |

Published on the owner's yes as [autoteach-speed-dreams-driver](https://huggingface.co/ruslanmv/autoteach-speed-dreams-driver). Not tested: the Boxer 96 from the 2.4.2 download menu; clicking through the game's menus;
other drivers on the same track in 2.4.2. AppImage and Flatpak are locked: no driver can be added.

### Windows (public since 2027-01-02)
`devtools/speed_dreams/windows.py` builds the driver for the official 32-bit Windows game (2.4.2) here on Linux and races it in that game through Wine.
The player right-clicks `INSTALL-windows.bat` (a second file takes the driver out again). No compiler needed.

| 3 laps | Windows game (Wine) | Linux game |
|---|---|---|
| Jarama | 320.7 | 320.7 |
| espie | 310.0 | 310.0 |

**Found while testing, and fixed in the second version of 2027-01-02:** the first public version (Linux only) had this too. 2.4.2 makes up opponents when a car class has fewer than five drivers. It gives
them a random driver program. When that was ours, our driver got a made-up name and sometimes another car (2 of 8 clean starts). Now the driver puts
its own description back at every start: in 8 clean starts the game picked our program 5 times, and name, car and time stayed right each time.

Not tested: a real Windows PC with the real game, and clicking through its menus. GitHub's Windows computers try the installer with a pretend game folder.

# Focus mode: several enemies, one target

The owner, 2026-12-27: with several enemies "enable focus mode, select the one which has less health and attack", with the best combat techniques found on the internet.
`focus.py` answers every look with one short act. It never decides **whether** to fight: that stays with `strategy.py`, and fighting stays off until its two checks have passed.

## Where the rules come from
| Rule | Source |
|---|---|
| One target until it falls; the weakest first, with a small bonus for the nearest | TorchCraft's "weakest" mode: [tutorial](https://torchcraft.github.io/TorchCraftAI/docs/microtut-intro.html); focus fire and keeping away from enemies as the standard techniques: [Liu, UNR](https://www.cse.unr.edu/~simingl/papers/publish/CIG2014IMPFMicro.pdf) |
| Dodge with a short sprint when hit or when an attack comes; it protects for a moment (about 0.3 s by one guide, 20 frames for the whole dash by another) | [KQM frames](https://library.keqingmains.com/combat-mechanics/frames), [guide](https://news.bittopup.com/news/genshin-impact-dash-cancel-guide-30-dps-boost-techniques) (weak source) |
| A dash costs 15 or more strength and is not possible below that: at least 1.2 s between two | [KQM movement](https://library.keqingmains.com/evidence/general-mechanics/movement-and-physics) (tested 2021) |
| After four or five hits there is a pause: use it for a step | [Gamepressure](https://www.gamepressure.com/genshin-impact/advanced-guide/z9db12) |
| Skill whenever it is ready; the burst for two or more, or a tough one | area attacks for groups: [FFXIV forum](https://forum.square-enix.com/ffxiv/threads/119506-Some-dungeon-questions); [GameSpot](https://gamespot.com/articles/genshin-impact-combat-guide-elemental-types-attack-patterns-and-more-explained/1100-6498360/) |
| Dash **back**, not sideways: the protection is the same and everyone stays in the picture | found here: sideways lost the enemy out of sight and cost most fights |
| Enemies on both sides: walk out first, so that they come from one side | found here |
| The bar is gone but the enemy was weak and straight ahead: hit on for a moment | found here |

Not known, to be measured on the PC: whether a normal attack turns by itself to the nearest enemy; how long bars look; which characters' skills reach all around.

## Something to check first: half-beaten enemies may be invisible
`healthbar.find` drops everything shorter than 0.034 of the picture's height, 24 pixels at 720. The one bar measured on the PC was about 50 pixels long when full. By these numbers an enemy with less than
half of its health is **not seen**, in a fight and by survival mode ("nobody left"). `Focus.near` takes shorter bars where an enemy is already known, and for 12 seconds after a weakened one went out of
sight. Needed from the PC: three pictures of one enemy at about 70, 40 and 15 %: the lengths found.

## Rule for the test, written before fights 2001-2100 were ever run
`python devtools/combat/ring.py 2001 2101`; practice was on 1-40. Focus mode counts as better if, over the 100 fights of each group:
1. 1, 2 and 3 small enemies: won at least 95 %,
2. one strong enemy, alone or with 2 small: won at least 80 %,
3. in every group at least as many won as today's way **even if that saw every bar**, and less health lost,
4. harsh (hits hurt 1.5 times as much, a dash protects half as long, 3 of 10 bars missed): 1 to 3 small won at least 80 %.

Made-up fights: they show mistakes in the rules, not how well she fights in Genshin.

## Result: all four hold (2026-12-27, fights 2001-2100, once)
Won / health lost:

| Group | Today | Today, if it saw every bar | **Focus** | Focus, harsh |
|---|---|---|---|---|
| 1 small | 0 % / 100 % | 81 % / 30 % | **100 % / 5 %** | 100 % / 8 % |
| 2 small | 0 % / 100 % | 82 % / 49 % | **100 % / 9 %** | 100 % / 15 % |
| 3 small | 0 % / 100 % | 79 % / 76 % | **100 % / 15 %** | 100 % / 22 % |
| 4 small | 0 % / 100 % | 12 % / 99 % | **100 % / 19 %** | 100 % / 29 % |
| 1 strong | 0 % / 100 % | 12 % / 97 % | **100 % / 51 %** | 94 % / 74 % |
| 1 strong, 2 small | 0 % / 100 % | 0 % / 100 % | **99 % / 55 %** | 71 % / 78 % |

Blind for short bars, focus still beats every group of small ones, but only half of the fights with a strong enemy (24 % when harsh): the eyes matter as much as the rules.

What these numbers do not mean: today's way won 6 of 6 real fights against weak enemies on the PC, so this ring is harder than those were, or real bars are seen for longer. Focus also uses skill and burst
again whenever they are ready; today's way uses the skill once. A strong enemy costs half of the health even here: `strategy.py` should go on refusing those.

## With bad eyes: may it be wired in before the bar finder is better? (asked by BOT)
Bad eyes: bars below 24 pixels never seen, 1 look in 10 without any bar, directions up to 5 degrees off. **Rule, written before fights 3001-3100 were run** (`ring.py bad 3001 3101`;
practice on 1-40, where nothing had to be changed). Yes, if for 1, 2 and 3 small enemies, normal and harsh:
1. won at least 95 % (harsh 90 %),
2. at least as many won and less health lost than today's way with **good** eyes.
Strong enemies are not part of it: `strategy.py` refuses them. For information only: the same without skill and burst, because real skills don't all reach around her.

**Result: both points hold (2026-12-27, once).** Won / health lost:

| Group | Today, good eyes | **Focus, bad eyes** | the same, harsh | Focus, bad eyes, no skill and burst |
|---|---|---|---|---|
| 1 small | 84 % / 27 % | **100 % / 12 %** | 100 % / 17 % | 100 % / 20 % |
| 2 small | 84 % / 47 % | **100 % / 22 %** | 100 % / 34 % | 94 % / 44 % |
| 3 small | 83 % / 77 % | **100 % / 25 %** | 100 % / 40 % | 88 % / 55 % |
| 4 small | 19 % / 98 % | **100 % / 29 %** | 100 % / 46 % | 75 % / 71 % |
| 1 strong | 14 % / 96 % | **48 % / 83 %** | 27 % / 94 % | 5 % / 99 % |
| 1 strong, 2 small | 0 % / 100 % | **65 % / 81 %** | 16 % / 93 % | 15 % / 97 % |

Today's way with bad eyes won none. So focus mode may be wired in before the bar finder is better, for small enemies. Three small ones without skills cost half of the health: with a character whose skill
does not reach around her, two at a time is the honest limit. Nothing here was tried in Genshin.

# Publishing guardrail for videos, models and pages (owner, 2026-12-20)

**What this is NOT:** it does not limit the app. BOT-MMORPG-AI keeps every capability: players can record,
train and run their own AI for any game on their own PC (including commercial games), and our local research
(bots, simulators, measurements) continues. The guardrail only decides what **we publish**: videos, models,
screenshots, store and roadmap pages, and promotion.

## The app keeps working with every game (players' responsibility)

The categories never switch features off. Anyone can use BOT-MMORPG-AI to record, train and run their own AI
for any game on their own PC, including 🟡 and 🔴 games. Doing so is **their own choice and responsibility**
under that game's terms of service; the project does not publish, distribute or endorse models or media for
those games and is not responsible for how individuals use the app with them.

Our own development sessions follow `CLAUDE.md`: they may train locally on recorded gameplay of any game, but
send bot input into a game whose rules forbid bots only when the owner names that exact game on their own PC and
account, at their own risk, single player (owner, 2026-12-26; `docs/pc-control.md`). They never read game memory, never
work around a game's protection and never touch GTA Online, and they publish nothing for those games.

## Four categories (every game has one: `devtools/next_games/rights.py`)

| | Category | What we may publish |
|---|---|---|
| 🟢 | **distribution_eligible** | Free/open games whose code and assets allow it: models, videos, screenshots and store pages under the normal rules (honest test, evidence video, tutorial). |
| 🔵 | **official_ai_license** | The publisher gives an official AI interface and a machine-learning licence (StarCraft II: Blizzard's API + AI and Machine Learning License). We develop, train and test AI models freely; publishing models, gameplay videos or promotion needs extra caution: the owner reviews each item against the licence and the publisher's video policy. |
| 🟡 | **research_only** | Local experiments are fine. No public model, gameplay video, screenshot or promotion until the owner approves that exact material (and, for franchise IP, a lawyer reviews it). Numeric research results and our own original code are lower risk but still go through the owner. |
| 🔴 | **restricted** | Online games whose terms forbid bots (Genshin Impact, Fortnite, Apex, …): **we publish nothing** for them (no models, videos, screenshots, pages or promotion). The app still works with them (see below). |

The **software licence** is recorded separately from the **franchise IP**: e.g. Pokémon Showdown's simulator is
MIT, but Pokémon characters, names, sprites and music are protected IP, so the game is 🟡 research only.

Current split (100 games): 83 🟢, 2 🔵 (StarCraft II, StarCraft II real footage), 8 🟡 (Pokémon Showdown,
Rocket League, Dota 2, TF2, CS2, Trackmania, Dwarf Fortress, GTA V Story Mode), 7 🔴.

## Where it is enforced (automatic)
- **Public roadmap / website** (`public_roadmap.py`): only 🟢 games appear.
- **Video handoff** (`docs/video-handoff/ready.json`): `ready` holds only 🟢 games; 🟡 games go to
  `needs_review`, where the AI Video Studio session must not make public videos, thumbnails or promotion.
- **Model publishing** (connector `model_publish`): refuses any game that isn't 🟢 with model distribution
  `allowed`, and any game with no recorded rights.
- **Mission Control** shows each game's rights and the reason.
- Tests: `tests/test_publishing_guardrails.py`.

## Changing a game's category
Only on the owner's word, by editing `OVERRIDES` in `rights.py` with the reason (and the review that cleared it),
then `registry.py build`. Lower-risk formats for 🟡 games, once approved: original charts and diagrams of our
own results ("Can an AI beat a random strategy?"), no franchise imagery, no suggestion of official endorsement.
A disclaimer alone is not permission.

This is a cautious engineering policy, not legal advice.

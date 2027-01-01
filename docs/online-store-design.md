# Online Game Store: new games without a new app version

**Status (2027-01-01): step 1 is built and the first list is online. No signing key is set yet.**

**Goal:** the app is small and ships no game list. Games live online. When we add a game, every player sees it
within an hour, without updating the app.

## The idea, next to Steam

| Steam | Ours |
|---|---|
| The Steam app | BOT-MMORPG-AI |
| Store database | One small file, `store.json`, on Hugging Face |
| Game files | One Hugging Face repo per AI, as today |
| Your library | Only the AIs this player downloaded |
| Update | The store names a newer version than the one on the PC |
| Store review | Our tests, then the owner's yes |

The game itself is still never installed by the app: the store links to its official website.

## Where things live

```mermaid
flowchart LR
  A[GitHub: text and checks for each game] -->|owner says yes, one command| B[Hugging Face: store.json + covers]
  B --> C[App: search, download, play]
  B --> D[Website: same list]
  E[Hugging Face: one repo per AI] --> C
```

- **GitHub** keeps what people review: `docs/games/catalog.json` stays the one place where texts are written.
- **Hugging Face** keeps what the app downloads, in the dataset we already use, `ruslanmv/bot-mmorpg-ai-approved`,
  in a new folder `store/v1/`. No server to run, $0, and the app already talks to this host only.
- `approved.json` stays as it is, so the apps players have today keep working.

## What one game looks like in `store.json`

```json
{
  "id": "supertuxkart-play", "title": "SuperTuxKart", "genre": "racing", "tags": ["karts", "offline"],
  "line": "The AI drives a whole race by itself.", "score": "…the honest score…",
  "kind": "runnable", "place": "app", "state": "live", "featured": 1, "added": "2027-01-01",
  "repo": "ruslanmv/autoteach-…", "revision": "<exact version>", "sha256": "<fingerprint>", "size": 4200000,
  "cover": "covers/<fingerprint>.jpg", "site": "https://…official website…",
  "needs": ["play.v1"]
}
```

- `place`: `app` (good-looking games) or `web` (simple-looking ones: website, videos and Hugging Face only). This is the
  owner's rule, and the publishing command enforces it.
- `state`: `live`, `retired` (no new downloads, whoever has it keeps it) or `blocked` (broken or unsafe: Play stops too).
- `needs`: what the app must be able to do (`watch.v1`, `play.v1`, `bot.v1`; `window-player.v1` comes with step 2). If
  the app is too old, the game is still shown, with "Update the app to get this AI".

**Size, measured on our 53 games today:** about 580 bytes per game. 1,000 games are about 570 KB, far less when
compressed. So the app downloads the whole list once and searches it on the PC: instant, private, and it works
offline. Only above about 5,000 games would the list need to be split.

## What the player sees

1. **My games:** what is on this PC. Empty at first, with one button: "Find your first AI".
2. **Store:** a few featured games, "New", the genres, and a search box. Covers load as you scroll.
3. **Game page:** cover, one sentence, honest score, video link, size, and one big button that changes:
   **Download → ▶ Play → Update**.

Offline, the last list and covers still show, with a small note. Community models stay behind their own filter and
their own warning, as today.

## How the app gets the list

1. Opening the store asks Hugging Face "is there something newer?" (at most once an hour, or with Refresh).
2. If yes, it downloads `store.json`, checks the signature and keeps it. A broken, unsigned or older list is refused
   and the last good one stays.
3. Covers come one by one through the app's own local service, checked by fingerprint and kept on the PC. The app's
   window itself still may not load anything from the internet.
4. A download always checks the AI's fingerprint. An AI that plays is taken in the exact approved version; an AI that
   only watches keeps its newest card, so it shows **Update** only when the AI itself changed.

Nothing about the player is sent: no account, no search words.

## The hard part: ▶ Play for a new game

Search and download for new AIs work without an app update already. What still sits inside the app today: covers,
short texts, and **the program code that plays each game**. Three levels solve this:

| Level | What is downloaded | Good for | New app needed? |
|---|---|---|---|
| **1. Screen player** | Only data: the AI, its keys, picture size, window name | Any game in a normal window | No |
| **2. Built-in player** | Only the AI | The games that have a player in the app today | No |
| **3. Player pack** | A small signed program for one game | Games that need their own engine | No, but it runs code |

- **Level 1 is the way to scale.** The app already has this engine: "▶ Play my game" looks at the game's window and
  presses keys, with the stop key, take-over and time limit. A store AI only adds its data. One engine, any number of
  games.
- **Level 3 comes last, and only signed by the owner.** Downloading code is the risky part of any store, so it would
  run in its own process, and community packs would never be allowed.
- Honest limit: a level 1 AI must pass its final test **through the screen**. Many of our players today use a game's own
  engine, so they do not become level 1 by themselves.

## Safety

- **Signed list.** The app knows the owner's public key and refuses any list without a valid signature. The code for
  this exists (`signing.py`) but no key is set yet. The private key stays with the owner, never in Git or online.
- **Counting number.** Each list has a higher number than the last, so nobody can bring back an old one.
- **Only data at levels 1 and 2.** AI files are loaded in the safe way we use now, which cannot start a program.
- **Mistakes are easy to undo.** Publishing the last good list again, with a new number, brings everything back.

## Adding a game (one command)

`python devtools/model_store/admin.py store-publish` (shows what changes), then the same with `--upload`

1. Takes the games from `docs/games/catalog.json` and the approved list.
2. Points out what is missing: a cover, a catalog text, a tutorial for a featured game. Tests, rights and fingerprint
   were checked when the AI was approved; an AI that is not approved stays internet only.
3. Shows what changes: "+2 new, 1 updated, 0 removed".
4. After the owner's yes: signs (`--key`) and uploads list and covers together, then reads them back to check.

## Build order

| Step | What players get | Done when |
|---|---|---|
| **1** | Store page from the online list, My games, covers, offline copy, Update button | A test game added online appears in an unchanged app; a changed list is refused; offline works |
| **2** | ▶ Play for new window games from data only | One new free game is added and played with no app change |
| **3** | Signed player packs, if step 2 is not enough | The owner decides |

Players need **one last normal app update** for step 1. After it, new games need none.

With step 1, the 47 covers and the text list now inside the app (about 0.5 MB) go away. Players keep every AI they have
downloaded.

## Why not the other ways

- **A real server and database (like Steam's):** costs money and needs care day and night. The list format would let us
  move to one later by changing one address.
- **List only on GitHub:** possible, but its history would fill with data and pictures, and the AIs are on Hugging Face
  anyway.
- **Only the live Hugging Face search, as today:** no covers, no featured games, needs internet for every search, and
  cannot tell good-looking games from test worlds.

## Where the code is

- App: `plugins/ai_training/store_index.py` (list, covers, updates), `tauri-ui/js/modelstore.js` (the page).
- Publishing: `devtools/model_store/store_list.py`. Take an AI back: `admin.py state REPO retired|blocked --why "…"`, then
  `store-publish`.
- Tests: `tests/test_store_index.py`; in a browser with the real sidecar: `devtools/ui_checks/online_store.js`.
- If the list is not online or can't be reached and there is no copy, the page searches Hugging Face directly, as before
  (without covers). So **put the list online before the first release with this page**.

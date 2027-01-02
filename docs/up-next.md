# "Up next": which video comes after this one

`docs/games/recommend.js` picks the next videos on the watch page. It compares the games in `docs/games/catalog.json`.

1. **Tutorials with a voice always come first.** Gameplay without sound comes last. After silent gameplay, the same game's own tutorial comes first.
2. **Then similar games:** the same kind of game, the same special words (rare words count more), the same game.
3. **Good-looking games** win when two fit equally well.
4. **Mixed:** not the same game again and again. Videos you already played with sound move to the end.

When a video ends, a card offers the best one: **Play next** or **Watch again**. Nothing starts by itself.

- **Private:** what was played is only kept in the page's memory. Nothing is saved or sent.
- **A new game** needs no extra work: a good `genre` and `tags` in the catalog are enough.
- Without the file, the page uses the library's own order.

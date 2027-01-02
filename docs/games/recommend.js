/* "Up next": which video fits after this one? Simple and the same for everybody, no tracking: it compares the games in
 * games/catalog.json. Only an addition: without this file the library's own order is used. Guide: docs/up-next.md
 *
 *   window.BotRecommend.next(game, clip, games, seen) -> [{game, clip}]    clip: another narrated video of a game, or null
 *
 * 1. Videos with a voice (tutorials) always come before gameplay without sound.
 * 2. Then the most similar game: same kind of game, same special words (rare words count more), same game.
 * 3. Good-looking games win when two fit equally well. Videos already played in this visit move to the end.
 * 4. Not the same game again and again.
 */
(function () {
  "use strict";
  // kinds of games that the same people like
  var FAMILY = {racing: "driving", action: "shooter", rpg: "survival", platformer: "jump", puzzle: "think", strategy: "think"};
  // words that say nothing about the game itself
  var PLAIN = /^(runnable|bot|free|free game|open source|offline|test world|experiment|passed|not passed|still learning|standalone|hybrid|helper|ai plays|3d|beginner friendly|windows and linux|neural network|learned by practice|thinks ahead)$/;

  function words(g) {
    return (g.tags || []).join(",").toLowerCase().split(/\s*,\s*/).filter(function (w) { return w && !PLAIN.test(w); });
  }
  function name(g) { return g.title.toLowerCase().split(/[:(·]/)[0].trim(); }
  function plays(g) { return g.kind === "runnable" || (g.tags || []).indexOf("Runnable") >= 0; }

  function next(now, clip, games, seen) {
    seen = seen || {};
    var count = {}, mine = words(now), rest = [], out = [], used = {};
    games.forEach(function (g) { words(g).forEach(function (w) { count[w] = (count[w] || 0) + 1; }); });
    // after gameplay without sound: this game's own tutorial
    if (now.tutorial && clip && !/^(tutorial|short|episode-)/.test(clip) && !seen[now.id])
      out.push({game: now, clip: {kind: "tutorial", label: "Tutorial", sub: "The same game, explained with a voice.", duration: now.tutorial.duration}});
    // more narrated videos of this game come first, in their order
    (now.media || []).forEach(function (m) {
      if (/^episode-/.test(m.kind) && m.kind !== clip && !seen[now.id + "/" + m.kind]) out.push({game: now, clip: m});
    });
    games.forEach(function (g, i) {
      if (g.id === now.id) return;
      var s = 0;
      if (g.genre === now.genre) s += 4;
      else if ((FAMILY[g.genre] || g.genre) === (FAMILY[now.genre] || now.genre)) s += FAMILY[g.genre] === "think" ? 1.5 : 3.5;
      words(g).forEach(function (w) { if (mine.indexOf(w) >= 0) s += 3 / count[w]; });
      if (name(g) === name(now)) s += 2;
      if (plays(g) === plays(now)) s += 0.5;
      if (g.audience === "public") s += 1.5;
      rest.push({game: g, clip: null, score: s, at: i, silent: g.tutorial ? 0 : 1, seen: seen[g.id] ? 1 : 0});
    });
    used[name(now)] = 1;
    while (rest.length) {
      rest.forEach(function (x) { x.now = x.score - 2.5 * (used[name(x.game)] || 0); });
      rest.sort(function (a, b) { return a.silent - b.silent || a.seen - b.seen || b.now - a.now || a.at - b.at; });
      var best = rest.shift();
      used[name(best.game)] = (used[name(best.game)] || 0) + 1;
      out.push({game: best.game, clip: null});
    }
    return out;
  }
  window.BotRecommend = {next: next};
})();

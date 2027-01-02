/* Store page media gallery rules (Steam-style), the same for every game in games/catalog.json.
 * Main rail, at most 6 items, in this order: Gameplay (the "showcase" video), Tutorial (when published),
 * then the Short for standalone players, more narrated videos ("episode-...") and up to 4 screenshots. A game without a showcase video uses its narrated
 * gameplay video ("watch") or its first other real video as "Gameplay".
 * Everything else (clean capture, test clips, the vertical short, the pilot clip) is kept, with its metadata,
 * for the collapsed "AI performance & testing" section. Pure function: no DOM, so tests can run it in Node. */
(function (root) {
  "use strict";
  var MAX = 6, MAX_SHOTS = 4;
  var FALLBACK = ["watch", "clean", "evidence", "test", "pilot"];  // a real video to show when there is no showcase

  function split(g, url) {
    var t = g.tutorial, media = g.media || [], used = {};
    var main = [], extra = [];

    function video(m) {
      if (m.kind === "tutorial") return t ? {kind: "tutorial", label: "Tutorial", duration: t.duration || null,
        src: url(t.video), poster: url(t.thumbnail), cc: url(t.captions_vtt)} : null;
      if (m.kind === "short") return t && t.short ? {kind: "short", label: g.standalone ? "Short" : "Short (vertical)", duration: t.short_duration || null,
        src: url(t.short), poster: url(t.short_thumbnail || t.thumbnail), cc: url(t.short_captions_vtt || t.captions_vtt)} : null;
      if (!m.src) return null;
      return {kind: m.kind, label: (m.label || "Video").replace(/^[^A-Za-z0-9]+\s*/, ""), duration: m.duration || null,
              src: url(m.src, m.local), poster: url(m.poster || g.cover, true), cc: url(m.captions) || null, note: m.sub || "", disclosure: m.disclosure || ""};
    }

    var show = media.filter(function (m) { return m.kind === "showcase" && m.src; })[0];
    if (!show) {
      for (var k = 0; k < FALLBACK.length && !show; k++) {
        show = media.filter(function (m) { return m.kind === FALLBACK[k] && m.src; })[0];  // eslint-disable-line no-loop-func
      }
    }
    if (show) {
      var gp = video(show);
      gp.kind = "gameplay"; gp.label = "Gameplay"; gp.from = show.kind;
      main.push(gp);
      used[media.indexOf(show)] = true;
    }
    var tm = media.filter(function (m) { return m.kind === "tutorial"; })[0];
    var tv = tm ? video(tm) : (t ? video({kind: "tutorial"}) : null);
    if (tv) { main.push(tv); if (tm) used[media.indexOf(tm)] = true; }
    if (g.standalone) {
      var short = media.find(function (m) { return m.kind === "short"; });
      if (short && t && t.short) {
        main.push(video(short));
        used[media.indexOf(short)] = true;
      }
    }
    media.forEach(function (m, i) {  // more narrated videos of the same game, e.g. StarCraft II against Terran and Zerg
      if (/^episode-[a-z0-9-]+$/.test(m.kind) && main.length < MAX) { main.push(video(m)); used[i] = true; }
    });
    (g.screenshots || []).slice(0, Math.min(MAX_SHOTS, MAX - main.length)).forEach(function (p, i) {
      main.push({kind: "screenshot", label: "Screenshot " + (i + 1), img: url(p, true), poster: url(p, true)});
    });
    media.forEach(function (m, i) {
      if (used[i] || m.kind === "tutorial") return;
      var v = video(m);
      if (v) extra.push(v);
    });
    return {main: main, extra: extra};
  }

  function playerZip(g) {
    var spec = g.standalone;
    if (!spec || g.listed !== true || g.kind !== "runnable" ||
        !/^ruslanmv\/autoteach-[a-z0-9][a-z0-9-]*$/.test(g.repo) ||
        !/^[a-f0-9]{40}$/.test(spec.revision) || !/^[a-f0-9]{64}$/.test(spec.weights_sha256) ||
        !/^[a-f0-9]{64}$/.test(spec.player_sha256)) return null;
    return "https://huggingface.co/" + g.repo + "/resolve/" + spec.revision + "/player.zip?download=true";
  }
  var api = {split: split, playerZip: playerZip, MAX: MAX};
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.BotGallery = api;
})(this);

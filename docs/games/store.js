/* Game Library store pages (Steam-style, simpler), rendered from games/catalog.json.
 * One renderer for every game: the static #stkStore block in games.html stays as the
 * no-JavaScript fallback. Text goes in with textContent only (never innerHTML).
 * Muted autoplay only when the player is on screen, never with reduced motion or data saver. */
(function () {
  "use strict";
  var holder = document.getElementById("featured");
  if (!holder || !window.fetch) return;
  var catalog = null, observer = null;

  function el(tag, attrs, kids) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === "text") e.textContent = attrs[k];
      else if (k === "class") e.className = attrs[k];
      else if (attrs[k] !== null && attrs[k] !== undefined) e.setAttribute(k, attrs[k]);
    });
    (kids || []).forEach(function (c) { if (c) e.appendChild(c); });
    return e;
  }
  function url(path, local) {
    if (!path) return null;
    return local || /^https:\/\//.test(path) ? path : catalog.videos_base + path;
  }

  function svg(d, size, filled) {  // small fixed icons, built with DOM calls (never innerHTML)
    var NS = "http://www.w3.org/2000/svg", s = document.createElementNS(NS, "svg"), p = document.createElementNS(NS, "path");
    s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("width", size); s.setAttribute("height", size); s.setAttribute("aria-hidden", "true");
    p.setAttribute("d", d);
    if (filled) p.setAttribute("fill", "currentColor");
    else { p.setAttribute("fill", "none"); p.setAttribute("stroke", "currentColor"); p.setAttribute("stroke-width", "2"); }
    s.appendChild(p);
    return el("span", {"class": "ic"}, [s]);
  }
  function playIcon() { return svg("M8 5v14l11-7z", 14, true); }
  function mediaOf(g) { return window.BotGallery.split(g, url); }
  var LONG = 60;  // facts longer than this move to "AI performance & testing"

  function render(g) {
    var gal = mediaOf(g), media = gal.main, t = g.tutorial;
    if (!media.length) return;  // keep the static block
    var video = el("video", {controls: "", playsinline: "", muted: "", preload: "metadata", crossorigin: "anonymous",
                             poster: media[0].poster, "aria-label": g.title + " video", "class": "store-video"});
    video.muted = true;
    var track = el("track", {kind: "captions", srclang: "en", label: "English", src: t ? url(t.captions_vtt) : null});
    // captions belong to the video that has them (tutorial, or an extra video with its own file): shown only while it plays
    if (t || gal.extra.some(function (m) { return m.cc; })) video.appendChild(track);
    function captions(on) { for (var i = 0; i < video.textTracks.length; i++) video.textTracks[i].mode = on ? "showing" : "disabled"; }
    video.addEventListener("loadedmetadata", function () { captions(!!(cur && cur.cc)); });
    var cur = null;
    var shot = el("img", {"class": "store-shot", alt: g.title + " screenshot", hidden: "", tabindex: "0", role: "button",
                          "aria-label": "Open the screenshot full screen", title: "Full screen"});
    function full() { if (shot.requestFullscreen) shot.requestFullscreen().catch(function () {}); }
    shot.addEventListener("click", full);
    shot.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); full(); } });
    var rail = el("div", {"class": "rail", role: "group", "aria-label": "Gameplay, tutorial and screenshots"});
    var chapters = el("ol", {"class": "chapters", "aria-label": "Tutorial chapters"});
    (t ? t.chapters : []).forEach(function (c) {
      var m = Math.floor(c[0] / 60), s = ("0" + (c[0] % 60)).slice(-2);
      chapters.appendChild(el("li", {}, [el("button", {type: "button", "data-t": String(c[0])},
        [el("b", {text: m + ":" + s}), document.createTextNode(" " + c[1])])]));
    });
    var times = {}, current = null;
    function thumb(m) {
      var kids = [el("img", {loading: "lazy", src: m.poster, alt: "", width: "640", height: "360"})];
      if (!m.img) {
        kids.push(el("span", {"class": "cap"}, [playIcon(), el("span", {text: m.label})]));
        if (m.duration) kids.push(el("span", {"class": "dur", text: m.duration}));
      }
      var b = el("button", {type: "button", "aria-pressed": "false",
                            "aria-label": m.label + (m.duration ? " (" + m.duration + ")" : "")}, kids);
      b._m = m;
      return b;
    }
    var buttons = media.map(function (m) { var b = thumb(m); rail.appendChild(b); return b; });
    function pick(m, b, seek) {
      buttons.forEach(function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
      if (b && b.scrollIntoView && rail.scrollWidth > rail.clientWidth) b.scrollIntoView({block: "nearest", inline: "nearest"});
      if (current && !video.hidden) times[current] = video.currentTime;  // come back to the same moment later
      if (m.img) {  // a screenshot: same player area, video paused
        video.pause(); video.hidden = true; shot.src = m.img; shot.hidden = false;
        chapters.style.display = "none";
        return;
      }
      video.hidden = false; shot.hidden = true;
      if (current !== m.src) {
        current = m.src;
        video.poster = m.poster;
        video.src = m.src;
        cur = m;
        if (m.cc && track.getAttribute("src") !== m.cc) track.setAttribute("src", m.cc);
        captions(!!m.cc);
        if (times[m.src] && typeof seek !== "number") {
          var back = times[m.src];
          video.addEventListener("loadedmetadata", function once() { video.removeEventListener("loadedmetadata", once); video.currentTime = back; });
        }
      }
      chapters.style.display = m.kind === "tutorial" && t && t.chapters.length ? "" : "none";
      if (typeof seek === "number") { video.currentTime = seek; video.muted = false; video.play().catch(function () {}); }
    }
    buttons.forEach(function (b, i) {
      b.addEventListener("click", function () { pick(b._m, b); if (!b._m.img) video.play().catch(function () {}); });
      b.addEventListener("keydown", function (e) {  // arrow keys move along the rail
        var j = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : -1;
        if (j >= 0 && j < buttons.length) { e.preventDefault(); buttons[j].focus(); }
      });
    });
    chapters.addEventListener("click", function (e) {
      var c = e.target.closest("button[data-t]"); if (!c) return;
      var tb = buttons.filter(function (x) { return x._m.kind === "tutorial"; })[0];
      if (tb) pick(tb._m, tb, +c.getAttribute("data-t"));  // chapters belong to the tutorial
    });
    pick(media[0], buttons[0]);

    // compact facts beside the player; long explanations go to "AI performance & testing"
    var facts = el("dl", {"class": "facts"}), longFacts = el("dl", {"class": "facts long"});
    g.facts.forEach(function (f) {
      var box = String(f[1]).length > LONG ? longFacts : facts;
      box.appendChild(el("dt", {text: f[0]})); box.appendChild(el("dd", {text: f[1]}));
    });
    var req = el("ul");
    g.requirements.forEach(function (r) {
      var li = el("li", {}, [el("b", {text: r[0] + ": "})]);
      if (r[2]) li.appendChild(el("a", {href: r[2], rel: "noopener", text: r[1]}));
      else li.appendChild(document.createTextNode(r[1]));
      req.appendChild(li);
    });
    var fine = el("p", {"class": "fine"});
    if (t) {
      fine.appendChild(document.createTextNode("Tutorial made with "));
      fine.appendChild(el("a", {href: "https://github.com/ruslanmv/ai-video-studio", rel: "noopener", text: "AI Video Studio"}));
      fine.appendChild(document.createTextNode(" · narrated by an AI voice · real gameplay."));
    } else {
      fine.textContent = "All videos show real gameplay, recorded offline. A narrated tutorial comes after the owner's review.";
    }
    var clips = el("div", {"class": "clips"});
    gal.extra.forEach(function (m) {
      var b = el("button", {type: "button", "aria-label": "Play " + m.label + " in the player"},
        [el("img", {loading: "lazy", src: m.poster, alt: "", width: "640", height: "360"}), el("span", {}, [playIcon(), el("span", {text: m.label})]),
         m.note || m.duration ? el("small", {text: [m.duration, m.note].filter(Boolean).join(" · ")}) : null]);
      b.addEventListener("click", function () {
        pick(m, null); video.play().catch(function () {});
        player.scrollIntoView({behavior: "smooth", block: "center"});
      });
      clips.appendChild(b);
    });
    var tick = "M3 17l6-6 4 4 8-8M15 7h6v6", screen = "M3 4h18v12H3zM8 20h8M12 16v4";
    function fold(icon, title, kids) {
      var sum = el("summary", {}, [svg(icon, 22, false), el("span", {text: title})]);
      return el("details", {"class": "fold"}, [sum, el("div", {"class": "fold-body"}, kids)]);
    }
    var perf = fold(tick, "AI performance & testing", [
      el("p", {"class": "verdict-note", text: g.verdict.headline + " " + (g.verdict.detail || "") + " " + (g.verdict.note || "")}),
      longFacts.children.length ? longFacts : null,
      gal.extra.length ? el("p", {"class": "fine", text: "More videos: test clips and captures from the honest tests."}) : null,
      gal.extra.length ? clips : null,
      el("div", {"class": "tags"}, g.tags.map(function (x) { return el("span", {text: x}); })),
      fine
    ]);
    var sys = fold(screen, "System requirements", [req]);

    var side = el("aside", {"class": "store-side"}, [
      el("span", {"class": "badge " + (g.audience === "public" ? "ready" : "test"), style: "position:static", text: g.badge}),
      el("h3", {text: g.title}),
      el("p", {"class": "pitch", text: g.pitch}),
      el("div", {"class": "verdict"}, [el("b", {text: g.verdict.headline}), g.verdict.detail ? el("small", {text: g.verdict.detail}) : null]),
      facts,
      el("div", {"class": "buy"}, [el("div", {"class": "price", text: "Free"}),
        g.links.ai ? el("a", {"class": "btn btn-primary", href: g.links.ai, rel: "noopener", text: "Get the AI"}) : null,  // an experiment has no AI to download
        el("a", {"class": "btn btn-secondary", href: g.links.game, rel: "noopener", text: "Get the game"})])
    ]);
    var player = el("div", {"class": "player"}, [video, shot]);
    var store = el("div", {"class": "store", id: g.id === "supertuxkart" ? "stkStore" : "store-" + g.id, "data-game": g.id}, [
      el("div", {"class": "crumbs", role: "navigation", "aria-label": "Breadcrumb"}, [el("a", {href: "#library", text: "Library"}), el("span", {text: " / "}),
        el("span", {"aria-current": "page", text: g.title.split(":")[0]})]),
      el("div", {"class": "store-media"}, [player, rail, chapters]),
      side,
      el("div", {"class": "store-more"}, [perf, sys])
    ]);
    var old = holder.querySelector(".store");
    if (old) old.parentNode.replaceChild(store, old); else holder.querySelector(".section-inner").appendChild(store);

    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var save = navigator.connection && navigator.connection.saveData;
    if (observer) observer.disconnect();
    if (!reduce && !save && "IntersectionObserver" in window) {
      observer = new IntersectionObserver(function (es) {
        es.forEach(function (e) {
          if (e.isIntersecting && video.paused && video.muted && !video.dataset.started) { video.dataset.started = "1"; video.play().catch(function () {}); }
          else if (!e.isIntersecting && video.muted && !video.paused) video.pause();
        });
      }, {threshold: 0.6});
      observer.observe(video);
    }
  }

  /* Library grid (Steam-style capsules), drawn from the same catalog; the static cards in
   * games.html stay as the no-JavaScript fallback. Hover/focus plays a muted preview only on
   * devices that hover, never with reduced motion or data saver. */
  function previewOk() {
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var hover = window.matchMedia && window.matchMedia("(hover: hover)").matches;
    var save = navigator.connection && navigator.connection.saveData;
    return hover && !reduce && !save;
  }
  function card(g) {
    var gal = mediaOf(g), media = gal.main;
    var preview = media.concat(gal.extra).filter(function (m) { return !m.cc && !m.img; })[0];
    // loading must be set before src: a src set first starts the download at once, and lazy loading never applies
    // a 640 px WebP for the small card when the catalog has one (the store page keeps the full-size picture)
    var attrs = {loading: "lazy", decoding: "async", width: "640", height: "360", src: g.cover || (media[0] && media[0].poster), alt: g.title + " screenshot"};
    if (g.cover_small) { attrs.srcset = g.cover_small + " 640w, " + g.cover + " 1280w"; attrs.sizes = "(max-width: 700px) 100vw, 360px"; }
    var img = el("img", attrs);
    var cover = el("div", {"class": "cover"}, [
      el("a", {href: "#game=" + g.id, "aria-label": g.title + " store page"}, [img]),
      el("span", {"class": "badge " + (g.audience === "public" ? "ready" : "test"), text: g.badge}),
      g.needs_review ? el("span", {"class": "badge new", text: "🆕 New"}) : null,
      (function () {
        var vids = media.filter(function (m) { return !m.img; }).length + gal.extra.length, shots = (g.screenshots || []).length;
        return el("span", {"class": "count", text: "🎞 " + vids + (vids === 1 ? " video" : " videos") + (shots ? " · 📷 " + shots : "")});
      })()
    ]);
    if (preview && previewOk()) {
      var v = el("video", {muted: "", loop: "", playsinline: "", preload: "none", "aria-hidden": "true", tabindex: "-1"});
      v.muted = true;
      cover.appendChild(v);
      var on = function () { if (!v.src) v.src = preview.src; cover.classList.add("playing"); v.play().catch(function () {}); };
      var off = function () { cover.classList.remove("playing"); v.pause(); };
      cover.addEventListener("mouseenter", on); cover.addEventListener("mouseleave", off);
      cover.addEventListener("focusin", on); cover.addEventListener("focusout", off);
    }
    var acts = [el("a", {href: "#game=" + g.id, text: "▶ Watch"})];
    if (g.tutorial) acts.push(el("a", {href: "#game=" + g.id, text: "🎓 Tutorial"}));
    (g.media || []).forEach(function (m) {  // a second video about the same game (its own AI may not be released yet)
      if (m.card_label && m.src) acts.push(el("a", {href: url(m.src), rel: "noopener", text: m.card_label}));
    });
    if (g.audience !== "public" && g.links.game && g.links.game !== g.links.ai) acts.push(el("a", {href: g.links.game, rel: "noopener", text: "Get the game"}));
    if (g.links.ai) acts.push(el("a", {"class": "ai", href: g.links.ai, rel: "noopener", text: "Get the AI"}));
    else if (g.links.game) acts.push(el("a", {href: g.links.game, rel: "noopener", text: "Get the game"}));
    return el("article", {"class": "game", "data-genre": g.genre || "other", "data-store": g.id}, [
      cover,
      el("div", {"class": "body"}, [
        el("h4", {}, [el("a", {href: "#game=" + g.id, text: g.title.split(":")[0]})]),
        el("p", {text: g.card_line || g.pitch}),
        el("div", {"class": "score", text: (g.kind === "experiment" ? "🧪 " : "🏆 ") + (g.score_line || g.verdict.headline)}),
        el("div", {"class": "acts"}, acts)
      ])
    ]);
  }
  function renderLibrary() {
    var shelf = document.getElementById("readyShelf");
    if (!shelf) return;
    var games = catalog.games.filter(function (g) { return g.listed !== false; });
    if (!games.length) return;
    var frag = document.createDocumentFragment();
    games.forEach(function (g) { frag.appendChild(card(g)); });
    shelf.textContent = "";
    shelf.appendChild(frag);
    shelf.setAttribute("data-rendered", "catalog");
  }

  /* Rotating Featured banner (Steam-style): featured, recommended and newly released games.
   * Auto-rotates every 6 s; stops on hover/focus and never rotates with reduced motion. */
  function renderBanner() {
    var games = catalog.games.filter(function (g) {
      return g.listed !== false && (g.featured || g.audience === "public" || g.needs_review);
    });
    if (!games.length) return;
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    var i = 0, timer = null;
    var backdrop = el("img", {"class": "bn-bg", alt: ""});
    var badge = el("span", {"class": "badge"}), title = el("h3"), line = el("p"), score = el("div", {"class": "score"});
    var open = el("a", {"class": "btn btn-primary", text: "Open store page"});
    var ai = el("a", {"class": "btn btn-secondary", rel: "noopener", text: "Get the AI"});
    var thumbs = el("div", {"class": "bn-thumbs"});
    var dots = el("div", {"class": "bn-dots", role: "group", "aria-label": "Choose a featured game"});
    var live = el("div", {"class": "bn-text", "aria-live": "polite"}, [badge, title, line, score, el("div", {"class": "bn-acts"}, [open, ai])]);
    function show(k, manual) {
      i = (k + games.length) % games.length;
      var g = games[i], shots = g.screenshots && g.screenshots.length ? g.screenshots : [g.cover];
      backdrop.src = url(shots[0], true);
      badge.className = "badge " + (g.audience === "public" ? "ready" : "test");
      badge.textContent = g.needs_review ? "🆕 New" : g.badge;
      title.textContent = g.title.split(":")[0];
      line.textContent = g.card_line || g.pitch;
      score.textContent = (g.kind === "experiment" ? "🧪 " : "🏆 ") + (g.score_line || g.verdict.headline);
      open.href = "#game=" + g.id; ai.href = g.links.ai || g.links.game; ai.textContent = g.links.ai ? "Get the AI" : "Get the game";
      thumbs.textContent = "";
      shots.slice(0, 4).forEach(function (s) {
        var b = el("button", {type: "button", "aria-label": "Show screenshot"}, [el("img", {loading: "lazy", src: url(s, true), alt: "", width: "640", height: "360"})]);
        b.addEventListener("click", function () { backdrop.src = url(s, true); stop(); });
        thumbs.appendChild(b);
      });
      Array.prototype.forEach.call(dots.children, function (d, n) { d.setAttribute("aria-pressed", n === i ? "true" : "false"); });
      live.setAttribute("aria-live", manual ? "polite" : "off");
    }
    function stop() { if (timer) { clearInterval(timer); timer = null; } }
    function start() { if (!reduce && !timer && games.length > 1) timer = setInterval(function () { show(i + 1, false); }, 6000); }
    games.forEach(function (g, n) {
      var d = el("button", {type: "button", "aria-label": g.title.split(":")[0]});
      d.addEventListener("click", function () { show(n, true); stop(); });
      dots.appendChild(d);
    });
    var prev = el("button", {type: "button", "class": "bn-nav prev", "aria-label": "Previous game", text: "‹"});
    var next = el("button", {type: "button", "class": "bn-nav next", "aria-label": "Next game", text: "›"});
    prev.addEventListener("click", function () { show(i - 1, true); stop(); });
    next.addEventListener("click", function () { show(i + 1, true); stop(); });
    var banner = el("div", {"class": "banner", id: "featuredBanner", "aria-roledescription": "carousel", "aria-label": "Featured games"},
      [el("div", {"class": "bn-main"}, [backdrop, el("div", {"class": "bn-shade"}), live, prev, next]), thumbs, dots]);
    banner.addEventListener("mouseenter", stop); banner.addEventListener("focusin", stop);
    banner.addEventListener("mouseleave", start);
    var inner = holder.querySelector(".section-inner");
    var label = inner.querySelector(".section-label");
    if (label && label.nextSibling) inner.insertBefore(banner, label.nextSibling); else inner.insertBefore(banner, inner.firstChild);
    show(0, false);
    start();
  }

  function wanted() {
    var m = /game=([a-z0-9_-]+)/.exec(location.hash);
    var id = m ? m[1] : null;
    var listed = catalog.games.filter(function (g) { return g.listed !== false; });
    return listed.filter(function (g) { return g.id === id; })[0] || listed[0];
  }
  function show(scroll) {
    render(wanted());
    if (scroll) holder.scrollIntoView({behavior: "smooth", block: "start"});
  }

  if (!window.BotGallery) return;  // games/gallery.js missing: keep the static page
  fetch("games/catalog.json").then(function (r) { return r.json(); }).then(function (c) {
    if (!c || c.schema !== "games-catalog.v1" || !c.games || !c.games.length) return;
    catalog = c;
    renderLibrary();
    renderBanner();
    show(/game=/.test(location.hash));
    window.addEventListener("hashchange", function () { if (/game=/.test(location.hash)) show(true); });
  }).catch(function () { /* keep the static block */ });
})();

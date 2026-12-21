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

  function mediaOf(g) {
    var t = g.tutorial, out = [];
    g.media.forEach(function (m) {
      if (m.kind === "tutorial") {
        if (!t) return;
        out.push({label: m.label + " · " + t.duration, strip: m.label, sub: t.duration + " · " + m.sub,
                  src: url(t.video), poster: url(t.thumbnail), cc: url(t.captions_vtt)});
      } else if (m.kind === "short") {
        if (!t || !t.short) return;
        out.push({label: m.label + " · vertical", strip: m.label, sub: t.short_duration + " · " + m.sub,
                  src: url(t.short), poster: url(t.thumbnail), cc: url(t.captions_vtt)});
      } else {
        out.push({label: m.label + (m.duration ? " · " + m.duration : ""), strip: m.label, sub: m.sub,
                  src: url(m.src, m.local), poster: url(m.poster || g.cover, true), cc: null});
      }
    });
    (g.screenshots || []).forEach(function (path, i) {
      out.push({label: "📷 Screenshot " + (i + 1), strip: "📷 Screenshot", sub: "real gameplay frame",
                img: url(path, true), poster: url(path, true), cc: null});
    });
    return out;
  }

  function render(g) {
    var media = mediaOf(g), t = g.tutorial;
    var video = el("video", {controls: "", playsinline: "", muted: "", preload: "metadata", crossorigin: "anonymous",
                             poster: media[0].poster, "aria-label": g.title + " video", "class": "store-video"});
    video.muted = true;
    var track = el("track", {kind: "captions", srclang: "en", label: "English", src: t ? url(t.captions_vtt) : null});
    if (t) { track.default = true; video.appendChild(track); }
    var now = el("span", {"class": "now", text: media[0].label});
    var shot = el("img", {"class": "store-shot", alt: g.title + " screenshot", hidden: ""});
    var strip = el("div", {"class": "strip", role: "group", "aria-label": "Videos"});
    var chapters = el("ol", {"class": "chapters", "aria-label": "Tutorial chapters"});
    (t ? t.chapters : []).forEach(function (c) {
      var m = Math.floor(c[0] / 60), s = ("0" + (c[0] % 60)).slice(-2);
      chapters.appendChild(el("li", {}, [el("button", {type: "button", "data-t": String(c[0])},
        [el("b", {text: m + ":" + s}), document.createTextNode(" " + c[1])])]));
    });
    var buttons = media.map(function (m, i) {
      var b = el("button", {type: "button", "aria-pressed": i === 0 ? "true" : "false"},
        [el("img", {src: m.poster, alt: "", loading: "lazy"}),
         el("span", {text: m.strip}, [el("small", {text: m.sub})])]);
      b._m = m;
      strip.appendChild(b);
      return b;
    });
    function pick(b, seek) {
      buttons.forEach(function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
      if (b._m.img) {  // a screenshot: show it large in the player, pause the video
        video.pause(); video.hidden = true; shot.src = b._m.img; shot.hidden = false;
        now.textContent = b._m.label; chapters.style.display = "none";
        return;
      }
      video.hidden = false; shot.hidden = true;
      if (video.getAttribute("data-current") !== b._m.src) {
        video.setAttribute("data-current", b._m.src);
        video.poster = b._m.poster;
        video.src = b._m.src;
        for (var i = 0; i < video.textTracks.length; i++) video.textTracks[i].mode = b._m.cc ? "showing" : "disabled";
        chapters.style.display = b._m.cc && t && t.chapters.length ? "" : "none";
      }
      now.textContent = b._m.label;
      if (typeof seek === "number") { video.currentTime = seek; video.muted = false; video.play().catch(function () {}); }
    }
    buttons.forEach(function (b) { b.addEventListener("click", function () { pick(b); if (!b._m.img) video.play().catch(function () {}); }); });
    chapters.addEventListener("click", function (e) {
      var c = e.target.closest("button[data-t]"); if (!c) return;
      var cur = buttons.filter(function (x) { return x.getAttribute("aria-pressed") === "true"; })[0];
      pick(cur && cur._m.cc ? cur : buttons[0], +c.getAttribute("data-t"));  // chapters belong to the tutorial cuts
    });
    video.src = media[0].src;
    video.setAttribute("data-current", media[0].src);
    chapters.style.display = media[0].cc && t && t.chapters.length ? "" : "none";

    var facts = el("dl", {"class": "facts"});
    g.facts.forEach(function (f) { facts.appendChild(el("dt", {text: f[0]})); facts.appendChild(el("dd", {text: f[1]})); });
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
    var side = el("aside", {"class": "store-side"}, [
      el("span", {"class": "badge " + (g.audience === "public" ? "ready" : "test"), style: "position:static", text: g.badge}),
      el("h3", {text: g.title}),
      el("p", {text: g.pitch}),
      el("div", {"class": "verdict"}, [el("b", {text: g.verdict.headline}), document.createTextNode(" " + g.verdict.detail + " "),
                                       el("small", {text: g.verdict.note})]),
      facts,
      el("div", {"class": "tags"}, g.tags.map(function (x) { return el("span", {text: x}); })),
      el("div", {"class": "buy"}, [el("div", {"class": "price", text: "Free"}),
        el("a", {"class": "btn btn-primary", href: g.links.ai, rel: "noopener", text: "Get the AI"}),
        el("a", {"class": "btn btn-secondary", href: g.links.game, rel: "noopener", text: "Get the game"})]),
      el("details", {"class": "sysreq"}, [el("summary", {text: "System requirements"}), req]),
      fine
    ]);
    var store = el("div", {"class": "store", id: g.id === "supertuxkart" ? "stkStore" : "store-" + g.id, "data-game": g.id}, [
      el("div", {"class": "store-media"}, [el("div", {"class": "player"}, [video, shot, now]), strip, chapters]),
      side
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
    var media = mediaOf(g);
    var preview = media.filter(function (m) { return !m.cc; })[0];
    var img = el("img", {src: g.cover || (media[0] && media[0].poster), alt: g.title + " screenshot", loading: "lazy"});
    var cover = el("div", {"class": "cover"}, [
      el("a", {href: "#game=" + g.id, "aria-label": g.title + " store page"}, [img]),
      el("span", {"class": "badge " + (g.audience === "public" ? "ready" : "test"), text: g.badge}),
      g.needs_review ? el("span", {"class": "badge new", text: "🆕 New"}) : null,
      (function () {
        var vids = media.filter(function (m) { return !m.img; }).length, shots = media.length - vids;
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
    if (g.audience !== "public" && g.links.game && g.links.game !== g.links.ai) acts.push(el("a", {href: g.links.game, rel: "noopener", text: "Get the game"}));
    acts.push(el("a", {"class": "ai", href: g.links.ai, rel: "noopener", text: "Get the AI"}));
    return el("article", {"class": "game", "data-genre": g.genre || "other", "data-store": g.id}, [
      cover,
      el("div", {"class": "body"}, [
        el("h4", {}, [el("a", {href: "#game=" + g.id, text: g.title.split(":")[0]})]),
        el("p", {text: g.card_line || g.pitch}),
        el("div", {"class": "score", text: "🏆 " + (g.score_line || g.verdict.headline)}),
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
      score.textContent = "🏆 " + (g.score_line || g.verdict.headline);
      open.href = "#game=" + g.id; ai.href = g.links.ai;
      thumbs.textContent = "";
      shots.slice(0, 4).forEach(function (s) {
        var b = el("button", {type: "button", "aria-label": "Show screenshot"}, [el("img", {src: url(s, true), alt: "", loading: "lazy"})]);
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

  fetch("games/catalog.json").then(function (r) { return r.json(); }).then(function (c) {
    if (!c || c.schema !== "games-catalog.v1" || !c.games || !c.games.length) return;
    catalog = c;
    renderLibrary();
    renderBanner();
    show(/game=/.test(location.hash));
    window.addEventListener("hashchange", function () { if (/game=/.test(location.hash)) show(true); });
  }).catch(function () { /* keep the static block */ });
})();

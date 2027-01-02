/* Game Library store pages (Steam-style, simpler), rendered from games/catalog.json.
 * One renderer for every game: the static #stkStore block in games.html stays as the
 * no-JavaScript fallback. Text goes in with textContent only (never innerHTML).
 * Thumbnail clicks play with sound, also when the click was on another page of this site. Other direct visits only preview muted video when motion and data settings allow. */
(function () {
  "use strict";
  var holder = document.getElementById("watch-panel");
  if (!holder || !window.fetch) return;
  var catalog = null, observer = null;
  const roadmap = document.body.classList.contains("road");
  const originalTitle = document.title;
  let activeVideo = null;
  let returnFocus = null;
  const seen = {};  // videos played with sound in this visit; only in this page's memory, never saved or sent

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
  function mediaOf(g) {
    const gallery = window.BotGallery.split(g, url);
    // Some experiments publish one narrated clip as both evidence and tutorial.
    if (g.tutorial) gallery.main = gallery.main.filter(m =>
      m.kind !== "gameplay" || m.src !== url(g.tutorial.video));
    if (g.tutorial) gallery.extra = gallery.extra.filter(m => m.src !== url(g.tutorial.video));
    return gallery;
  }
  var LONG = 60;  // facts longer than this move to "AI performance & testing"

  // A visitor who asked for less motion or less data gets no video that starts by itself.
  function calm() {
    return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) || !!(navigator.connection && navigator.connection.saveData);
  }

  // Came here with a click on another page of this site (the Lab, the roadmap): browsers then usually allow sound.
  function fromThisSite() {
    try { return !!document.referrer && new URL(document.referrer).origin === location.origin; } catch (_) { return false; }
  }

  function render(g, clicked, arrived) {
    var gal = mediaOf(g), t = g.tutorial;
    var media = gal.main.filter(m => !m.img);
    if (!media.length) media = gal.main;
    if (g.id === "flightgear-play" && media.some(m => m.kind === "gameplay")) {
      media.find(m => m.kind === "gameplay").src = g.links.ai + "/resolve/main/evidence.mp4";
    }
    var selected = new URLSearchParams(location.search).get("clip") || (t ? "tutorial" : "gameplay");
    var index = Math.max(0, media.findIndex(m => m.kind === selected));
    if (!media.length) return;  // keep the static block
    var video = el("video", {controls: "", playsinline: "", preload: "metadata", crossorigin: "anonymous",
                             poster: media[0].poster, "aria-label": g.title + " video", "class": "store-video"});
    video.muted = !clicked;
    const playButton = el("button", {type: "button", class: "btn btn-primary play-sound", hidden: "", text: "▶ Play with sound"});
    let mutedPreview = !clicked;
    function playClip() {
      // Only undo the initial preview mute. Respect later user volume choices.
      if (mutedPreview) {
        video.muted = false;
        mutedPreview = false;
      }
      playButton.hidden = true;
      video.play().catch(error => {
        if (error.name !== "NotAllowedError" || !video.paused) return;
        playButton.hidden = false;
        // The browser wants a click first: show the video moving without sound, with the sound button on top.
        if (arrived && !calm()) { video.muted = mutedPreview = true; video.play().catch(() => {}); }
      });
    }
    playButton.onclick = () => { video.muted = false; mutedPreview = false; playClip(); };
    video.addEventListener("playing", () => { playButton.hidden = !mutedPreview; });
    video.addEventListener("volumechange", () => { if (!video.muted) { mutedPreview = false; playButton.hidden = true; } });
    // Chromium can retain the old cues when only a track's src changes.
    // Use a fresh track per clip and remove it entirely for silent gameplay.
    function captions(src) {
      const old = video.querySelector("track");
      if (old) {
        old.track.mode = "disabled";  // else its last line stays on the picture
        old.remove();
      }
      if (!src) return;
      var track = el("track", {kind: "captions", srclang: "en", label: "English", src: src});
      video.appendChild(track);
      track.track.mode = "showing";
    }
    var shot = el("img", {"class": "store-shot", alt: g.title + " screenshot", hidden: "", tabindex: "0", role: "button",
                          "aria-label": "Open the screenshot full screen", title: "Full screen"});
    function full() { if (shot.requestFullscreen) shot.requestFullscreen().catch(function () {}); }
    shot.addEventListener("click", full);
    shot.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); full(); } });
    var rail = el("div", {"class": "rail", role: "group", "aria-label": "Choose a video"});
    var times = {}, current = null;
    function thumb(m) {
      var kids = [el("img", {loading: "lazy", src: m.poster, "data-fallback": g.cover, alt: "", width: "640", height: "360"})];
      if (!m.img) {
        kids.push(el("span", {"class": "cap"}, [playIcon(), el("span", {text: m.kind === "gameplay" && g.id === "flightgear-play" ? "Watch it fly" : m.label})]));
        if (m.duration) kids.push(el("span", {"class": "dur", text: m.duration}));
      }
      var b = el("button", {type: "button", "aria-pressed": "false",
                            "aria-label": m.label + (m.duration ? " (" + m.duration + ")" : "")}, kids);
      b._m = m;
      return b;
    }
    var buttons = media.map(function (m) { var b = thumb(m); rail.appendChild(b); return b; });
    function pick(m, b) {
      buttons.forEach(function (x) { x.setAttribute("aria-pressed", x === b ? "true" : "false"); });
      if (b && b.scrollIntoView && rail.scrollWidth > rail.clientWidth) b.scrollIntoView({block: "nearest", inline: "nearest"});
      if (current && !video.hidden) times[current] = video.currentTime;  // come back to the same moment later
      if (m.img) {  // a screenshot: same player area, video paused
        video.pause(); video.hidden = true; shot.src = m.img; shot.hidden = false;
        return;
      }
      video.hidden = false; shot.hidden = true;
      if (current !== m.src) {
        current = m.src;
        failure.hidden = true;
        video.classList.toggle("vertical", m.kind === "short");
        video.poster = m.poster || g.cover;
        history.replaceState(null, "", watchURL(g, m.kind));
        video.src = m.src;
        captions(m.cc);
        ending.hidden = true;
        showNext(m.kind);
        if (times[m.src]) {
          var back = times[m.src];
          video.addEventListener("loadedmetadata", function once() { video.removeEventListener("loadedmetadata", once); video.currentTime = back; });
        }
      }
    }
    buttons.forEach(function (b, i) {
      b.addEventListener("click", function () { pick(b._m, b); if (!b._m.img) playClip(); });
      b.addEventListener("keydown", function (e) {  // arrow keys move along the rail
        var j = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : -1;
        if (j >= 0 && j < buttons.length) { e.preventDefault(); buttons[j].focus(); }
      });
    });
    var failure = el("p", {hidden: "", role: "status"});
    // "Up next": the most similar videos, tutorials first (games/recommend.js). The best one is also offered at the end.
    const upNext = el("div", {"class": "next"}), ending = el("div", {"class": "ending", hidden: "", role: "group", "aria-label": "What to watch next"});
    let playing = null;
    function showNext(kind) {
      playing = kind;
      const picks = window.BotRecommend ? window.BotRecommend.next(g, kind, listed, seen)
        : listed.filter(x => x.id !== g.id).sort((a, b) => Number(b.genre === g.genre) - Number(a.genre === g.genre)).map(x => ({game: x}));
      upNext.replaceChildren(el("h2", {text: "Up next"}), ...picks.slice(0, 9).map(x => card(x.game, x.clip)));
      return picks[0];
    }
    video.addEventListener("timeupdate", () => {
      if (!video.muted && video.currentTime > 20) seen[/^episode-/.test(playing) ? g.id + "/" + playing : g.id] = 1;
    });
    video.addEventListener("play", () => { ending.hidden = true; });
    video.addEventListener("ended", () => {
      const first = showNext(playing);
      if (!first || video.muted) return;
      const again = el("button", {type: "button", class: "btn btn-secondary", text: "↻ Watch again"});
      again.onclick = () => { video.currentTime = 0; playClip(); };
      const link = upNext.querySelector("a.tile"), name = link.querySelector("h3").textContent;
      ending.replaceChildren(el("p", {text: "Up next"}), el("img", {src: link.querySelector("img").src, alt: "", width: "640", height: "360"}), el("b", {text: name}),
        el("div", {}, [el("a", {class: "btn btn-primary", href: link.getAttribute("href"), text: "▶ Play next"}), again]));
      ending.hidden = false;
    });
    video.addEventListener("error", function () {
      failure.hidden = false;
      failure.replaceChildren("Playback failed. ", el("a", {href: current, text: "Open the video directly ↗"}));
    });
    const extra = gal.extra.find(m => m.kind === selected);
    if (extra) pick(extra, null);
    else pick(media[index], buttons[index]);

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
        [el("img", {loading: "lazy", src: m.poster, "data-fallback": g.cover, alt: "", width: "640", height: "360"}), el("span", {}, [playIcon(), el("span", {text: m.label})]),
         m.note || m.duration ? el("small", {text: [m.duration, m.note].filter(Boolean).join(" · ")}) : null]);
      b.addEventListener("click", function () {
        pick(m, null); playClip();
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
      fine,
      // who plays in each narrated video: a watching model, a program with rules or an AI
      ...Array.from(new Set([t && t.disclosure].concat(gal.main.map(m => m.disclosure)).filter(Boolean)), text => el("p", {"class": "fine", text: text}))
    ]);
    var sys = fold(screen, "System requirements", [req]);

    const download = window.BotGallery.playerZip(g);
    const actions = el("div", {class: "watch-actions"}, [
      download ? el("a", {class: "btn btn-primary", href: download, rel: "noopener", text: "Download player ZIP"}) : null,
      g.links.ai ? el("a", {class: download ? "btn btn-secondary" : "btn btn-primary", href: g.links.ai, rel: "noopener", text: download ? "Model card" : "Get the AI"}) : null,  // an experiment has no AI to download
      el("a", {class: "btn btn-secondary", href: g.links.game, rel: "noopener", text: "Get the game"}),
      shareButton()
    ]);
    const about = el("details", {class: "about", open: ""}, [
      el("summary", {}, [
        el("b", {text: g.verdict.headline}),
        el("span", {text: g.verdict.detail || ""}),
        el("span", {class: "badge " + (g.audience === "public" ? "ready" : "test"), text: g.badge})
      ]),
      el("p", {class: "pitch", text: g.pitch}),
      facts
    ]);
    const side = el("aside", {class: "store-side", "aria-label": "Up next"});
    var player = el("div", {"class": "player"}, [video, shot, playButton, ending]);
    var store = el("div", {"class": "store", id: g.id === "supertuxkart" ? "stkStore" : "store-" + g.id, "data-game": g.id}, [
      el("div", {"class": "crumbs", role: "navigation", "aria-label": "Breadcrumb"}, [el("a", {href: "games.html#library", text: "Library"}), el("span", {text: " / "}),
        el("span", {"aria-current": "page", text: g.title.split(":")[0]})]),
      el("div", {"class": "store-media"}, [player, failure, el("h1", {text: g.title}), el("div", {class: "watch-bar"}, [rail, actions]), about, perf, sys]),
      side
    ]);
    side.appendChild(upNext);
    holder.querySelector(".section-inner").replaceChildren(store);
    document.title = g.title + " | BOT-MMORPG-AI";
    store.querySelectorAll("img[data-fallback]").forEach(img => recover(img, img.dataset.fallback));
    activeVideo = video;
    // Keep play() on the click stack, before any asynchronous work.
    if (clicked && !video.hidden) {
      video.focus({preventScroll: true});
      playClip();
      return;
    }
    if (arrived && !calm() && !video.hidden) { playClip(); return; }
    if (!calm() && "IntersectionObserver" in window) {
      observer = new IntersectionObserver(function (es) {
        es.forEach(function (e) {
          if (e.isIntersecting && video.paused && video.muted && !video.dataset.started) { video.dataset.started = "1"; video.play().catch(function () {}); }
          else if (!e.isIntersecting && video.muted && !video.paused) video.pause();
        });
      }, {threshold: 0.6});
      observer.observe(video);
    }
  }


  function shareButton() {
    const button = el("button", {type: "button", class: "btn btn-secondary share", text: "Share"});
    button.onclick = () => {
      if (navigator.share) { navigator.share({title: document.title, url: location.href}).catch(() => {}); return; }
      const say = text => { button.textContent = text; setTimeout(() => { button.textContent = "Share"; }, 1800); };
      if (navigator.clipboard) navigator.clipboard.writeText(location.href).then(() => say("Link copied"), () => say("Copy failed"));
      else say("Copy failed");
    };
    return button;
  }

  const runnable = new Set(Array.from(document.querySelectorAll("#runShelf article"), a => a.dataset.store));
  let listed, askedAgain = false;

  function watchURL(g, clip) {
    return "games.html?watch=" + encodeURIComponent(g.id) + (clip ? "&clip=" + encodeURIComponent(clip) : "");
  }

  function recover(img, fallback) {
    let again = false;
    function retry() {
      if (fallback && (img.srcset || img.getAttribute("src") !== fallback)) {
        img.removeAttribute("srcset");
        img.src = fallback;
      } else if (!again) {  // a short network hiccup must not leave an empty card
        again = true;
        const src = img.src;
        setTimeout(() => { img.src = src + (src.includes("?") ? "&" : "?") + "again"; }, 1500);
      } else img.hidden = true;
    }
    img.addEventListener("error", retry);
    if (img.complete && !img.naturalWidth) retry();
  }

  // Resting the mouse on a card plays its gameplay without sound, like YouTube. Not on touch screens, not when the
  // visitor asked for less motion or less data, and never two at a time.
  let preview;
  function hoverPreview(cover, src) {
    let timer;
    const stop = () => {
      clearTimeout(timer);
      if (!preview || preview.parentElement !== cover) return;
      preview.pause();
      preview.removeAttribute("src");
      preview.load();
      preview.remove();
      preview = null;
    };
    cover.addEventListener("pointerenter", event => {
      if (event.pointerType !== "mouse" || navigator.connection?.saveData ||
          window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
      timer = setTimeout(() => {
        const video = el("video", {class: "peek", playsinline: "", loop: "", "aria-hidden": "true", tabindex: "-1"});
        video.muted = true;
        video.addEventListener("playing", () => video.classList.add("on"), {once: true});
        video.addEventListener("error", stop);
        preview?.remove();
        preview = video;
        cover.append(video);
        video.src = src;
        video.play().catch(() => {});
      }, 450);
    });
    cover.addEventListener("pointerleave", stop);
    cover.addEventListener("click", stop);
  }

  function card(g, one) {  // one: another narrated video of this game
    var attrs = {loading: "lazy", decoding: "async", width: "640", height: "360", src: g.cover, alt: ""};
    if (g.cover_small) {
      attrs.srcset = g.cover_small + " 640w, " + g.cover + " 1280w";
      attrs.sizes = "(max-width: 700px) 100vw, 340px";
    }
    const img = el("img", attrs);
    recover(img, g.cover);
    const t = g.tutorial;
    const label = t ? "Tutorial · " + t.duration : "Gameplay";
    const acts = [];
    const download = window.BotGallery.playerZip(g);
    if (download) acts.push(el("a", {href: download, text: "Download ZIP"}));
    else if (t && mediaOf(g).main.some(m => m.kind === "gameplay")) {
      acts.push(el("a", {href: watchURL(g, "gameplay"), text: "Gameplay"}));
    }
    if (g.links.ai) acts.push(el("a", {href: g.links.ai, text: download ? "Model card ↗" : "Get the AI ↗"}));
    const item = el("article", {class: "game", "data-store": g.id, "data-genre": g.genre || "other"}, [
      el("a", {class: "tile", href: watchURL(g)}, [
        el("div", {class: "cover"}, [img, el("span", {text: "▶  " + label})]),
        el("h3", {text: g.title.split(/:| \(/)[0]}),
        el("p", {text: g.kind === "experiment" && !g.plays ? g.badge : g.card_line || g.pitch})
      ]),
      el("div", {class: "links"}, acts)
    ]);
    const clip = mediaOf(g).main.find(m => m.kind === "gameplay") || mediaOf(g).main.find(m => !m.img);
    if (clip) hoverPreview(item.querySelector(".cover"), clip.src);
    if (one) {
      item.querySelector(".tile").href = watchURL(g, one.kind);
      item.querySelector(".cover span").textContent = "▶  Tutorial · " + one.duration;
      item.querySelector("p").textContent = one.sub;
      if (one.still) { img.removeAttribute("srcset"); img.src = one.still; }  // not twice the same picture
      if (one.kind !== "tutorial") item.querySelector("h3").textContent += " · " + one.label.replace(/^\W+/, "");
      item.querySelector(".links").remove();
    }
    if (t) item.dataset.tutorial = "";
    if (download || (!g.standalone && runnable.has(g.id) && (g.kind !== "experiment" || g.plays))) {
      item.dataset.play = "";
      item.querySelector(".cover").append(el("span", {class: "plays", text: "AI plays"}));
    }
    return item;
  }

  function renderFeatured() {
    const panel = document.getElementById("featured");
    const games = listed.filter(g => g.featured).sort((a, b) => a.featured - b.featured);  // the best-looking first
    if (!games.length) { panel.hidden = true; return; }
    const link = panel.querySelector(".feature-link");
    const img = link.querySelector("img");
    const selectors = panel.querySelector(".selectors");
    const toggle = panel.querySelector(".toggle");
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
    let paused = reduced.matches || !!navigator.connection?.saveData;
    let index = 0;
    let timer;
    let explicitlyPlaying = false;

    function schedule() {
      clearTimeout(timer);
      toggle.textContent = paused ? "Resume" : "Pause";
      if (!activeVideo && games.length > 1 && !paused && !document.hidden &&
          (explicitlyPlaying || (!panel.matches(":hover") && !panel.contains(document.activeElement)))) {
        timer = setTimeout(() => show(index + 1), 6000);
      }
    }

    function show(n) {
      index = (n + games.length) % games.length;
      const game = games[index];
      const tutorial = game.tutorial;
      const title = game.title.split(/:| \(/)[0];
      link.href = watchURL(game);
      img.onerror = () => {
        img.onerror = null;
        img.src = game.cover;
      };
      img.src = game.screenshots?.[0] || game.cover;
      link.querySelector("small").textContent = [game.genre, tutorial ? "Tutorial" : "Gameplay"].filter(Boolean).join(" · ");
      link.querySelector("strong").textContent = title;
      link.querySelector("p").textContent = game.card_line || game.pitch;
      link.querySelector(".btn").textContent = tutorial ? "▶  Watch tutorial · " + tutorial.duration : "▶  Watch gameplay";
      Array.from(selectors.children).forEach((button, i) => button.setAttribute("aria-pressed", i === index));
      schedule();
    }

    games.forEach((g, i) => {
      const button = el("button", {type: "button", "aria-label": "Show " + g.title, title: g.title});
      button.onclick = () => show(i);
      selectors.appendChild(button);
    });
    panel.querySelector(".controls").hidden = selectors.hidden = games.length < 2;
    panel.querySelector(".prev").onclick = () => show(index - 1);
    panel.querySelector(".next-slide").onclick = () => show(index + 1);
    toggle.onclick = () => {
      paused = !paused;
      explicitlyPlaying = !paused;
      schedule();
    };
    panel.addEventListener("keydown", event => {
      if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
        event.preventDefault();
        show(index + (event.key === "ArrowRight" ? 1 : -1));
        if (selectors.contains(event.target)) selectors.children[index].focus();
      }
    });
    function suspend() {
      explicitlyPlaying = false;
      clearTimeout(timer);
    }
    panel.addEventListener("mouseenter", suspend);
    panel.addEventListener("mouseleave", schedule);
    panel.addEventListener("focusin", suspend);
    panel.addEventListener("focusout", () => queueMicrotask(schedule));
    document.addEventListener("visibilitychange", schedule);
    window.addEventListener("popstate", schedule);
    reduced.addEventListener?.("change", () => { if (reduced.matches) paused = true; schedule(); });
    show(index);
  }

  function browse() {
    renderFeatured();
    const shelf = document.getElementById("readyShelf");
    const genre = document.getElementById("genre");
    const search = document.getElementById("search");
    const filter = () => {
      const chip = document.querySelector(".chip[aria-pressed=true]").dataset.f;
      window.BotPager.filter(chip);
      // A search is about every game: nothing in this group, so look in all of them.
      if (search.value.trim() && chip !== "all" && !shelf.querySelector("article:not([data-filtered-out])")) {
        document.querySelector('.chip[data-f="all"]').click();
      }
    };
    [...new Set(listed.map(g => g.genre || "other"))].sort().forEach(x => genre.add(new Option(x.toUpperCase(), x)));
    genre.onchange = search.oninput = filter;
    shelf.replaceChildren(...listed.map(g => card(g)));
    shelf.dataset.rendered = "catalog";
    document.getElementById("runnable").hidden = true;
    if (location.hash.startsWith("#runnable")) {
      document.querySelector('[data-f="play"]').click();
      document.getElementById("library").scrollIntoView();
    } else if (!document.getElementById("library").classList.contains("howto-on")) filter();
  }

  function stopPlayer() {
    if (observer) observer.disconnect();
    if (activeVideo) {
      activeVideo.pause();
      activeVideo.removeAttribute("src");
      activeVideo.load();
      activeVideo = null;
    }
  }

  function route(clicked = false, arrived = false) {
    const id = new URLSearchParams(location.hash.slice(1)).get("game") ||
      new URLSearchParams(location.search).get("watch");
    if (!id && !document.documentElement.classList.contains("watch")) return;
    stopPlayer();
    document.documentElement.classList.toggle("watch", !!id);
    if (roadmap) {
      document.body.classList.toggle("road", !id);
      document.querySelectorAll(".top a[href='games.html'],.top a[href='roadmap.html']").forEach(a => {
        if (a.getAttribute("href") === (id ? "games.html" : "roadmap.html")) a.setAttribute("aria-current", "page");
        else a.removeAttribute("aria-current");
      });
    }
    const box = holder.querySelector(".section-inner");
    if (!id) {
      box.replaceChildren();
      document.title = originalTitle;
      returnFocus?.focus({preventScroll: true});
      return;
    }
    const game = listed.find(g => g.id === id) || catalog.games.find(g => g.id === id && g.tutorial && !g.needs_review);
    if (game) { render(game, clicked, arrived); window.scrollTo(0, 0); }
    else findAgain(id, clicked, arrived);
  }

  // Not in the list: the browser may still hold an older list, so ask the server once. An address that really does not
  // exist opens the library. Nobody lands on an error page (owner, 2027-01-02).
  async function findAgain(id, clicked, arrived) {
    if (!askedAgain) {
      askedAgain = true;
      try {
        const fresh = await fetch("games/catalog.json", {cache: "reload"}).then(r => r.json());
        if (fresh.games.some(g => g.id === id && g.tutorial && !g.needs_review)) {
          catalog = fresh;
          return route(clicked, arrived);
        }
      } catch (error) { console.error(error); }
    }
    if (roadmap || location.search) return location.replace("games.html#library");
    history.replaceState(null, "", "games.html#library");  // the same page: a new # alone would not load it again
    location.reload();
  }

  // A full navigation can lose the user gesture needed for audible playback.
  // Leave new tabs, downloads, and unrelated links to the browser.
  function openWatch(event) {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey ||
        event.altKey || event.shiftKey) return;
    const link = event.target.closest('a[href^="games.html?watch="]');
    if (!link || link.target || link.hasAttribute("download")) return;
    event.preventDefault();
    if (!activeVideo) returnFocus = link;
    history.pushState(null, "", link.href);
    route(true);
  }

  const data = window.gameCatalogRequest || fetch("games/catalog.json", {cache: "no-cache"}).then(r => r.json());
  data.then(result => {
    catalog = result;
    listed = catalog.games.filter(g => g.standalone ? window.BotGallery.playerZip(g) : g.listed !== false || runnable.has(g.id) ||
      (roadmap && document.querySelector('a[href="games.html?watch=' + CSS.escape(g.id) + '"]')));
    if (!roadmap && !new URLSearchParams(location.search).has("watch") && !location.hash.startsWith("#game=")) browse();
    else route(false, fromThisSite());
    document.addEventListener("click", openWatch);
    window.addEventListener("popstate", () => route());
    window.addEventListener("hashchange", () => {
      if (location.hash.startsWith("#game=")) route();
    });
  }).catch(error => {
    console.error(error);
    holder.replaceChildren("Could not load videos. ", el("a", {href: "games.html", text: "Return to library"}));
  });
})();

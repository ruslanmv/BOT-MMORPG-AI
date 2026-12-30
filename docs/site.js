/* Visitor counting for the website (Google Analytics, the same property as ruslanmv.com). We ask first:
   nothing is loaded from Google and no counting cookie is set before the visitor says OK (privacy.html explains it).
   It only runs on ruslanmv.com, so copies of this repository never ask and never count into it. */
(function () {
  "use strict";
  if (!/^(www\.)?ruslanmv\.com$/.test(location.hostname)) return;
  var ID = "G-88BDP322XW", KEY = "botmmo-count-visits", YEAR = 365 * 24 * 3600 * 1000, started = false;

  /* The answer: "yes", "no" or "" (not asked yet, or a year ago). */
  function answer() {
    try {
      var a = JSON.parse(localStorage.getItem(KEY) || "null");
      return a && Date.now() - a.at < YEAR && (a.say === "yes" || a.say === "no") ? a.say : "";
    } catch (e) { return ""; }
  }
  function save(say) {
    try { localStorage.setItem(KEY, JSON.stringify({ say: say, at: Date.now() })); } catch (e) { /* asked again next time */ }
  }

  window.dataLayer = window.dataLayer || [];
  function gtag() { window.dataLayer.push(arguments); }

  function start() {
    window["ga-disable-" + ID] = false;
    if (started) return;
    started = true;
    gtag("js", new Date());
    gtag("config", ID, { allow_google_signals: false, allow_ad_personalization_signals: false, cookie_expires: YEAR / 1000 });
    var s = document.createElement("script");
    s.async = true;
    s.src = "https://www.googletagmanager.com/gtag/js?id=" + ID;
    document.head.appendChild(s);

    /* What visitors really do: download the app, open GitHub, get an AI, watch a video. */
    function kind(url) {
      if (url.hostname === "github.com") return /\/releases/.test(url.pathname) ? "download_click" : "github_click";
      if (url.hostname === "huggingface.co" && !/^\/datasets\//.test(url.pathname)) return "get_ai_click";
      return "";
    }
    document.addEventListener("click", function (e) {
      var a = e.target.closest && e.target.closest("a[href]");
      var name = a && kind(new URL(a.href, location.href));
      if (name) gtag("event", name, { link_url: a.href, link_text: a.textContent.trim().slice(0, 80) });
    }, true);
    var seen = {};
    document.addEventListener("playing", function (e) {
      var v = e.target, src = v.currentSrc || "";
      if (v.tagName !== "VIDEO" || v.muted || seen[src]) return;   /* silent previews are not counted */
      seen[src] = true;
      gtag("event", "video_start", { video_url: src.split("/").slice(-2).join("/"), video_title: document.title });
    }, true);
  }

  function stop() {
    window["ga-disable-" + ID] = true;
    document.cookie.split(";").forEach(function (c) {
      var name = c.split("=")[0].trim();
      if (!/^_ga(_|$)/.test(name)) return;
      ["", ";domain=.ruslanmv.com", ";domain=" + location.hostname].forEach(function (d) {
        document.cookie = name + "=;expires=Thu, 01 Jan 1970 00:00:00 GMT;path=/" + d;
      });
    });
  }

  function choose(say) {
    save(say);
    if (say === "yes") start(); else stop();
    var bar = document.getElementById("count-bar");
    if (bar) bar.remove();
    tell();
  }

  function ask() {
    if (document.getElementById("count-bar")) return;
    var css = document.createElement("style");
    css.textContent = "#count-bar{position:fixed;left:12px;right:12px;bottom:12px;z-index:900;margin:auto;max-width:640px;box-sizing:border-box;" +
      "display:flex;flex-wrap:wrap;align-items:center;gap:10px 14px;padding:12px 16px;border:1px solid #374151;border-radius:14px;" +
      "background:#111827;color:#E5E7EB;font:15px/1.45 'Segoe UI',system-ui,sans-serif;box-shadow:0 8px 30px rgba(0,0,0,.5)}" +
      "#count-bar p{flex:1 1 260px;margin:0}#count-bar a{color:#00F0FF;text-decoration:underline}" +
      "#count-bar button{min-width:84px;min-height:44px;border:1px solid #6B7280;border-radius:10px;background:#1F2937;color:#F9FAFB;font:inherit;font-weight:600;cursor:pointer}" +
      "#count-bar button:hover{border-color:#00F0FF}#count-bar button:focus-visible{outline:2px solid #00F0FF;outline-offset:2px}";
    document.head.appendChild(css);
    var bar = document.createElement("div");
    bar.id = "count-bar";
    bar.setAttribute("role", "region");
    bar.setAttribute("aria-label", "Counting visits");
    bar.innerHTML = '<p>May we count your visit with Google Analytics? It uses cookies and helps us make this site better. ' +
      '<a href="privacy.html">Privacy</a></p><button type="button" data-say="no">No</button><button type="button" data-say="yes">OK</button>';
    bar.addEventListener("click", function (e) {
      var b = e.target.closest("button");
      if (b) choose(b.getAttribute("data-say"));
    });
    document.body.appendChild(bar);
  }

  /* The switch on privacy.html. */
  function tell() {
    var now = document.getElementById("count-now");
    if (now) now.textContent = answer() === "yes" ? "You said OK: your visits are counted." : "Your visits are not counted.";
  }
  Array.prototype.forEach.call(document.querySelectorAll("#count-choice button"), function (b) {
    b.addEventListener("click", function () { choose(b.getAttribute("data-say")); });
  });
  var choice = document.getElementById("count-choice");
  if (choice) choice.hidden = false;

  /* A browser that asks every site not to track (Global Privacy Control) has already answered. */
  var said = answer() || (navigator.globalPrivacyControl ? "no" : "");
  if (said === "yes") start();
  else if (!said) ask();
  tell();
})();

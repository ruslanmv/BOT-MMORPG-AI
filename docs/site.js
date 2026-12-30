/* Visitor counting for the website (Google Analytics, the same property as ruslanmv.com).
   It only runs on ruslanmv.com, so copies of this repository never count into it. */
(function () {
  "use strict";
  if (!/^(www\.)?ruslanmv\.com$/.test(location.hostname)) return;
  var ID = "G-88BDP322XW";
  window.dataLayer = window.dataLayer || [];
  function gtag() { window.dataLayer.push(arguments); }
  window.gtag = window.gtag || gtag;
  gtag("js", new Date());
  gtag("config", ID);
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
})();

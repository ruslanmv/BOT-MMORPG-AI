/* The home page's "2,700+ downloads". GitHub counts the installers; we only ask for the total. No cookies, nothing saved.
 * When GitHub does not answer, the line stays hidden. */
(function () {
  "use strict";
  var line = document.getElementById("downloads");
  if (!line || !window.fetch) return;
  fetch("https://api.github.com/repos/ruslanmv/BOT-MMORPG-AI/releases?per_page=100")
    .then(function (r) { return r.ok ? r.json() : []; })
    .then(function (list) {
      var n = 0;
      list.forEach(function (r) { r.assets.forEach(function (a) { if (/\.exe$/.test(a.name)) n += a.download_count; }); });
      n = Math.floor(n / 100) * 100;
      if (n) { line.textContent = n.toLocaleString("en-US") + "+ downloads"; line.hidden = false; }
    })
    .catch(function () {});
})();

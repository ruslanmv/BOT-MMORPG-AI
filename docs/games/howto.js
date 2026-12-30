/* The "How to" videos of games.html, from games/howto.json. They live inside the Game library behind the "How to" button
   (owner, 2026-12-30), not in a row of their own; games.html#howto opens them. Pictures first; a video is loaded only
   after a click. No video in the list, or no list: the button stays hidden. */
(function () {
  "use strict";
  const row = document.getElementById("howto");
  const library = document.getElementById("library"), chip = document.querySelector('.chip[data-f="howto"]');
  if (!row || !library || !chip) return;
  const SAFE = /^[a-z0-9-]+$/;

  function el(tag, props, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) k in e ? (e[k] = v) : e.setAttribute(k, v);
    e.append(...kids.filter(Boolean));
    return e;
  }

  function play(list, v) {
    const base = list.base + v.folder + "/";
    const phone = matchMedia("(max-width: 700px) and (orientation: portrait)").matches;
    const video = el("video", { controls: true, playsInline: true, preload: "metadata", crossOrigin: "anonymous", poster: phone ? "" : base + "thumbnail.jpg", src: base + (phone ? "tutorial-9x16.mp4" : "tutorial-16x9.mp4") },
      el("track", { kind: "captions", srclang: "en", label: "English", src: base + "captions-en.vtt" })); // off at first: the words are already in the picture; the CC button turns them on
    const close = el("button", { type: "button", className: "howto-close", "aria-label": "Close video", textContent: "✕" });
    const box = el("dialog", { className: "howto-dialog" + (phone ? " phone" : ""), "aria-label": v.title },
      el("div", { className: "howto-bar" }, el("strong", { textContent: v.title }), close), video);
    close.onclick = () => box.close();
    box.onclick = (e) => { if (e.target === box) box.close(); };
    box.onclose = () => { video.pause(); video.removeAttribute("src"); video.load(); box.remove(); };
    document.body.append(box);
    box.showModal();
    video.play().catch(() => {}); // the click allows sound; otherwise the player's own button is there
  }

  fetch("games/howto.json").then((r) => r.json()).then((list) => {
    const videos = (list.videos || []).filter((v) => SAFE.test(v.folder)).sort((a, b) => a.number - b.number);
    if (!videos.length || !/^https:\/\/huggingface\.co\//.test(list.base)) return;
    row.append(
      el("div", { className: "howto-head" }, el("h2", { textContent: "How to" }), el("p", { textContent: list.series })),
      el("div", { className: "howto-list" }, ...videos.map((v) => {
        const card = el("button", { type: "button", className: "howto-card", "aria-label": "Watch: " + v.title + ", " + v.duration },
          el("span", { className: "howto-pic" }, el("img", { src: list.base + v.folder + "/thumbnail.jpg", alt: "", loading: "lazy", width: 640, height: 360 }),
            el("i", { "aria-hidden": "true", textContent: "▶" }), el("span", { textContent: v.duration })),
          el("strong", { textContent: v.title }), el("small", { textContent: v.text }));
        card.onclick = () => play(list, v);
        return card;
      })));
    chip.hidden = false;
    const show = () => {
      const on = chip.getAttribute("aria-pressed") === "true";
      row.hidden = !on;
      library.classList.toggle("howto-on", on);
    };
    new MutationObserver(show).observe(chip, { attributes: true, attributeFilter: ["aria-pressed"] });
    // Searching or choosing a genre is about games: go back to all games.
    for (const id of ["search", "genre"]) {
      document.getElementById(id).addEventListener("input", () => {
        if (chip.getAttribute("aria-pressed") === "true") document.querySelector('.chip[data-f="all"]').click();
      });
    }
    const open = () => { if (location.hash === "#howto") { chip.click(); show(); library.scrollIntoView(); } };
    window.addEventListener("hashchange", open);
    open();
  }).catch(() => {});
})();

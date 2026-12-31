/* The Game Library's two video filters open at #howto and #honestly-tested.
   Each button appears only with a published list. Load videos on demand. */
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
    const phone = matchMedia("(max-width: 700px) and (orientation: portrait)").matches;
    const base = list.base + v.folder + "/";
    watch(v.title, base, phone ? "tutorial-9x16.mp4" : "tutorial-16x9.mp4", "captions-en.vtt", phone, phone ? "" : base + "thumbnail.jpg");
  }

  function watch(title, base, file, captions, phone, poster = "") {
    const video = el("video", { controls: true, playsInline: true, preload: "metadata", crossOrigin: "anonymous", poster, src: base + file },
      el("track", { kind: "captions", srclang: "en", label: "English", src: base + captions })); // off at first: the words are already in the picture; the CC button turns them on
    const close = el("button", { type: "button", className: "howto-close", "aria-label": "Close video", textContent: "✕" });
    const box = el("dialog", { className: "howto-dialog" + (phone ? " phone" : ""), "aria-label": title },
      el("div", { className: "howto-bar" }, el("strong", { textContent: title }), close), video);
    close.onclick = () => box.close();
    box.onclick = (e) => { if (e.target === box) box.close(); };
    box.onclose = () => { video.pause(); video.removeAttribute("src"); video.load(); box.remove(); };
    document.body.append(box);
    box.showModal();
    video.play().catch(() => {}); // the click allows sound; otherwise the player's own button is there
  }

  // These are films only. The store and its model list are independent.
  function testedFilms(tested) {
    const panel = document.getElementById("honestly-tested");
    if (!panel || !/^[a-f0-9]{40}$/.test(tested?.revision) || !Array.isArray(tested.episodes)) return;
    const films = tested.episodes.filter(v => SAFE.test(v.folder) && v.shorts?.length === 2);
    if (!films.length) return;
    const cuts = [
      ["Episode", "tutorial-16x9.mp4", "captions-en.vtt"],
      ["Short 1", "tutorial-9x16.mp4", "captions-short-en.vtt"],
      ["Short 2", "tutorial-9x16-2.mp4", "captions-short-2-en.vtt"]
    ];
    panel.append(
      el("div", { className: "howto-head" }, el("h2", { textContent: "Honestly Tested" }),
        el("p", { textContent: "Watch the wins and misses. Videos only." })),
      el("div", { className: "tested-list" }, ...films.map((v, i) => {
        const base = "https://huggingface.co/datasets/ruslanmv/bot-mmorpg-ai-videos/resolve/" + tested.revision + "/tutorials/" + v.folder + "/";
        const buttons = cuts.map(([label, file, captions], n) => {
          const title = v.title + " · " + label;
          const hint = n ? v.shorts[n - 1] : v.hook;
          const button = el("button", { type: "button", textContent: n ? label : "▶ Episode", title: hint, "aria-label": title + ". " + hint });
          button.onclick = () => watch(title, base, file, captions, n > 0);
          return button;
        });
        return el("div", { className: "tested-film" },
          el("h3", {}, el("small", { textContent: String(i + 1).padStart(2, "0") }), v.title),
          el("p", { textContent: v.hook }), el("div", { className: "tested-cuts" }, ...buttons));
      })));
    enable(panel, document.querySelector('.chip[data-f="honestly-tested"]'));
  }

  fetch("games/howto.json").then((r) => r.json()).then((list) => {
    testedFilms(list.tested);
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
    enable(row, chip);
  }).catch(() => {});

  function enable(panel, button) {
    button.hidden = false;
    const selected = () => button.getAttribute("aria-pressed") === "true";
    const show = () => {
      panel.hidden = !selected();
      library.classList.toggle("howto-on", !!library.querySelector('#howto:not([hidden]), #honestly-tested:not([hidden])'));
    };
    new MutationObserver(show).observe(button, { attributes: true, attributeFilter: ["aria-pressed"] });
    // Searching or choosing a genre is about games: go back to all games.
    for (const id of ["search", "genre"]) {
      document.getElementById(id).addEventListener("input", () => {
        if (selected()) document.querySelector('.chip[data-f="all"]').click();
      });
    }
    const open = () => {
      if (location.hash === "#" + panel.id) {
        button.click();
        show();
        library.scrollIntoView();
      }
    };
    window.addEventListener("hashchange", open);
    open();
  }
})();

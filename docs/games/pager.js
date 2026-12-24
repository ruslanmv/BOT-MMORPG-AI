/* Game Library pagination: at most 12 games per page on each shelf (owner, 2026-12-24).
 *
 * Steam/Google-style numbered pages under each shelf ("‹ Previous 1 2 3 Next ›", "Showing 13–24 of 41 games").
 * Cards on other pages are `hidden`, so their lazy pictures and hover videos are not downloaded until that page is
 * opened: the first view loads 12 covers per shelf instead of every game. All cards stay in the HTML (search engines,
 * no-JavaScript readers and #game=<id> store links keep working). The genre chips filter first, then the result is
 * paginated; a new filter goes back to page 1. store.js rebuilds #readyShelf from catalog.json, so the pager re-applies
 * whenever a shelf's cards change. A link to games.html#library-page=3 opens the Ready Now shelf on page 3
 * (used by the AI Gaming Lab on ruslanmv.com).
 */
(function () {
  "use strict";
  var PER_PAGE = 12;
  var SHELVES = ["runShelf", "readyShelf", "soonShelf"];
  var state = {};
  var want = {};  // a page asked for by a #library-page= link, kept until the full catalogue has that many pages

  function cards(shelf) {
    return Array.prototype.filter.call(shelf.children, function (c) { return c.classList.contains("game"); });
  }

  function button(label, page, opts) {
    var b = document.createElement("button");
    b.type = "button";
    b.className = "pg" + (opts.current ? " on" : "");
    b.textContent = label;
    if (opts.aria) b.setAttribute("aria-label", opts.aria);
    if (opts.current) b.setAttribute("aria-current", "page");
    if (opts.disabled) b.disabled = true;
    b.dataset.page = String(page);
    return b;
  }

  function pageList(cur, total) {
    // 1 … cur-1 cur cur+1 … last, like a search results page
    var out = [], last = 0;
    for (var p = 1; p <= total; p++) {
      if (p === 1 || p === total || Math.abs(p - cur) <= 1) {
        if (last && p - last > 1) out.push("…");
        out.push(p);
        last = p;
      }
    }
    return out;
  }

  function apply(id, scroll) {
    var shelf = document.getElementById(id);
    if (!shelf) return;
    var all = cards(shelf);
    var match = all.filter(function (c) { return !c.hasAttribute("data-filtered-out"); });
    var total = Math.max(1, Math.ceil(match.length / PER_PAGE));
    var page = Math.min(Math.max(1, want[id] || state[id] || 1), total);
    state[id] = page;
    if (want[id] === page) delete want[id];
    var from = (page - 1) * PER_PAGE, to = from + PER_PAGE;
    all.forEach(function (c) { c.hidden = true; });
    match.slice(from, to).forEach(function (c) { c.hidden = false; });

    var nav = document.getElementById(id + "Pager");
    if (!nav) {
      nav = document.createElement("div");  // not <nav>: the page styles every nav as its fixed top bar
      nav.id = id + "Pager";
      nav.className = "pager";
      nav.setAttribute("role", "navigation");
      nav.setAttribute("aria-label", "Pages");
      shelf.parentNode.insertBefore(nav, shelf.nextSibling);
      nav.addEventListener("click", function (e) {
        var b = e.target.closest("button.pg");
        if (!b || b.disabled) return;
        delete want[id];
        state[id] = Number(b.dataset.page);
        apply(id, true);
      });
    }
    nav.textContent = "";
    if (match.length > PER_PAGE) {
      var info = document.createElement("span");
      info.className = "pg-info";
      info.textContent = "Showing " + (from + 1) + "–" + Math.min(to, match.length) + " of " + match.length + " games";
      nav.appendChild(info);
      var row = document.createElement("div");
      row.className = "pg-row";
      row.appendChild(button("‹ Previous", page - 1, { disabled: page === 1, aria: "Previous page" }));
      pageList(page, total).forEach(function (p) {
        if (p === "…") {
          var gap = document.createElement("span");
          gap.className = "pg-gap";
          gap.textContent = "…";
          row.appendChild(gap);
        } else {
          row.appendChild(button(String(p), p, { current: p === page, aria: "Page " + p }));
        }
      });
      row.appendChild(button("Next ›", page + 1, { disabled: page === total, aria: "Next page" }));
      nav.appendChild(row);
    }
    if (scroll) {
      var top = shelf.getBoundingClientRect().top + window.pageYOffset - 110;
      window.scrollTo({ top: top, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    }
  }

  function filter(genre) {
    ["readyShelf", "soonShelf"].forEach(function (id) {
      var shelf = document.getElementById(id);
      if (!shelf) return;
      cards(shelf).forEach(function (c) {
        if (genre !== "all" && c.dataset.genre !== genre) c.setAttribute("data-filtered-out", "");
        else c.removeAttribute("data-filtered-out");
      });
      delete want[id];
      state[id] = 1;
      apply(id, false);
    });
  }

  function fromHash(scroll) {
    var m = /library-page=(\d+)/.exec(location.hash);
    if (!m) return;
    want.readyShelf = Math.max(1, parseInt(m[1], 10));
    apply("readyShelf", scroll);
  }

  function init() {
    fromHash(false);
    window.addEventListener("hashchange", function () { fromHash(true); });
    SHELVES.forEach(function (id) {
      var shelf = document.getElementById(id);
      if (!shelf) return;
      apply(id, id === "readyShelf" && /library-page=/.test(location.hash));
      var pending = false;
      new MutationObserver(function () {  // store.js re-renders #readyShelf from the catalogue
        if (pending) return;
        pending = true;
        requestAnimationFrame(function () {
          pending = false;
          var pressed = document.querySelector(".chip[aria-pressed='true']");
          if (pressed && pressed.dataset.f !== "all" && (id === "readyShelf" || id === "soonShelf")) filter(pressed.dataset.f);
          else apply(id, false);
        });
      }).observe(shelf, { childList: true });
    });
  }

  window.BotPager = { filter: filter, apply: apply, PER_PAGE: PER_PAGE };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();

// Mission Control: read-only dashboard built from registry.json (embedded). No fake activity:
// "Currently developing" shows only jobs recorded in activity.json with a fresh heartbeat.
const D = JSON.parse(document.getElementById('data').textContent);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const tag = (v, extra = '') => v ? `<span class="t ${esc(v)} ${extra}">${esc(String(v).replace(/_/g, ' ').toLowerCase())}</span>` : '';
const img = (g, big) => {
  const im = g.images[0];
  return im ? `<img loading="lazy" src="${esc(big ? im.src : im.card)}" alt="${esc(g.title)} screenshot" onerror="this.replaceWith(Object.assign(document.createElement('div'),{className:'ph',textContent:'Gameplay preview coming soon'}))">`
            : `<div class="ph">Gameplay preview coming soon</div>`;
};
const LABELS = { total_games: 'Total games', available_models: 'Available models', currently_developing: 'Developing now',
  training: 'Training', passed_evaluation: 'Passed evaluation', ready_for_recording: 'Ready to record',
  ready_for_studio: 'Ready for Studio', published_tutorials: 'Published tutorials', runnable_games: '🎮 Runnable (the AI really plays)', official_ai_license: '🔵 Official AI licence', research_only: '🟡 Research only', restricted: '🔴 Restricted' };
const RIGHTS = { distribution_eligible: '🟢 publishable', official_ai_license: '🔵 official AI licence', research_only: '🟡 research only', restricted: '🔴 restricted' };
let view = 'grid';

function featured() {
  const act = D.games.filter((g) => g.dev.active_job);
  if (!act.length) {
    const next = D.games.filter((g) => g.priority).sort((a, b) => a.priority - b.priority)[0];
    return `<section class="featured"><div>${next ? img(next, true) : '<div class="ph">—</div>'}</div><div class="info">
      <div class="kicker">No active development job</div><h2>Next planned: ${esc(next?.title)}</h2>
      <dl><dt>Next action</dt><dd>${esc(next?.dev.next_action || '—')}</dd></dl></div></section>`;
  }
  return act.map((g) => `<section class="featured"><div>${img(g, true)}</div><div class="info">
    <div class="kicker">Currently developing</div><h2>${esc(g.title)}</h2>
    <div class="tags">${tag(g.dev.stage)} ${tag(g.eval.status)} ${tag(g.platform)}</div>
    <dl><dt>Current task</dt><dd>${esc(g.dev.current_task)}</dd><dt>Job</dt><dd>${esc(g.dev.active_job)}</dd>
    <dt>Latest milestone</dt><dd>${esc(g.dev.latest_milestone || '—')}</dd><dt>Next action</dt><dd>${esc(g.dev.next_action || '—')}</dd>
    <dt>Last activity</dt><dd>${esc(g.dev.last_activity)}</dd></dl></div></section>`).join('');
}

function filters() {
  const opt = (id, vals, label) => `<select id="${id}" aria-label="${label}"><option value="">${label}</option>${vals.map((v) => `<option>${esc(v)}</option>`).join('')}</select>`;
  const uniq = (f) => [...new Set(D.games.map(f))].sort();
  return `<div class="bar">${opt('fStage', uniq((g) => g.dev.stage), 'Any stage')}${opt('fEval', uniq((g) => g.eval.status), 'Any test result')}
    ${opt('fMedia', uniq((g) => g.media.status), 'Any media')}${opt('fWhere', uniq((g) => g.platform), 'Anywhere')}
    <input id="q" placeholder="Search games…" aria-label="Search games"><select id="sort" aria-label="Sort"><option value="priority">Plan priority</option>
    <option value="looks">Best visuals</option><option value="viral">YouTube potential</option><option value="title">A–Z</option></select>
    <button id="vGrid" aria-pressed="true">Grid</button><button id="vList" aria-pressed="false">List</button></div><div id="list"></div>`;
}

function shown() {
  const v = (id) => document.getElementById(id).value;
  const q = v('q').toLowerCase();
  const rows = D.games.filter((g) => (!v('fStage') || g.dev.stage === v('fStage')) && (!v('fEval') || g.eval.status === v('fEval'))
    && (!v('fMedia') || g.media.status === v('fMedia')) && (!v('fWhere') || g.platform === v('fWhere'))
    && (!q || (g.title + ' ' + g.genre + ' ' + g.notes).toLowerCase().includes(q)));
  const s = v('sort');
  rows.sort((a, b) => s === 'title' ? a.title.localeCompare(b.title) : s === 'priority' ? (a.priority ?? 999) - (b.priority ?? 999) : b[s] - a[s]);
  return rows;
}

function draw() {
  const rows = shown();
  const el = document.getElementById('list');
  if (view === 'grid') {
    el.innerHTML = `<div class="grid">${rows.map((g) => `<button class="card" data-id="${esc(g.game_id)}">${img(g)}<div class="body"><h3>${esc(g.title)}</h3>
      <div class="tags">${tag(g.dev.stage)}${tag(g.eval.status)}${tag(g.platform)}</div></div></button>`).join('')}</div>`;
  } else {
    el.innerHTML = `<table><thead><tr><th>#</th><th>Game</th><th>Where</th><th>Stage</th><th>Test</th><th>Media</th><th>Release</th><th>Rights</th><th>Next action</th></tr></thead><tbody>
      ${rows.map((g) => `<tr class="row" data-id="${esc(g.game_id)}" tabindex="0"><td>${g.priority ?? '✓'}</td><td><b>${esc(g.title)}</b><br><small>${esc(g.genre)}</small></td>
      <td>${tag(g.platform)}</td><td>${tag(g.dev.stage)}</td><td>${tag(g.eval.status)}</td><td>${tag(g.media.status)}</td><td>${tag(g.release.status)}</td><td>${esc(RIGHTS[g.rights.category])}</td>
      <td><small>${esc(g.dev.next_action || '')}</small></td></tr>`).join('')}</tbody></table>`;
  }
  el.querySelectorAll('[data-id]').forEach((n) => { n.onclick = () => open_(n.dataset.id); n.onkeydown = (e) => { if (e.key === 'Enter') open_(n.dataset.id); }; });
}

function open_(id) {
  const g = D.games.find((x) => x.game_id === id);
  const dlg = document.getElementById('dlg');
  const ims = g.images;
  const list = (arr) => arr.length ? `<ul>${arr.map((x) => `<li><code>${esc(x)}</code></li>`).join('')}</ul>` : '<p>none yet</p>';
  dlg.innerHTML = `<button class="close" aria-label="Close">✕</button><div class="dlg"><div class="gallery">
    ${ims.length ? `<img class="main" src="${esc(ims[0].src)}" alt="${esc(g.title)}"><div class="thumbs">${ims.map((m, i) => `<img src="${esc(m.card)}" data-i="${i}" class="${i ? '' : 'on'}" alt="">`).join('')}</div>
    <div class="credit" id="credit">${esc(ims[0].what)}</div>` : '<div class="ph" style="aspect-ratio:16/9">Gameplay preview coming soon</div>'}</div>
    <div class="side"><h2>${esc(g.title)}</h2><div class="tags">${tag(g.dev.stage)}${tag(g.eval.status)}${tag(g.media.status)}${tag(g.release.status)}${tag(g.platform)}</div>
    <h4>Publishing rights</h4><p><b>${esc(RIGHTS[g.rights.category])}</b> · ${esc(g.rights.reason)}<br><small>software: ${esc(g.rights.software_license)} · franchise: ${esc(g.rights.franchise_ip)} · models: ${esc(g.rights.model_distribution)} · YouTube: ${esc(g.rights.youtube_clearance)}</small></p>
    <h4>How our AI connects</h4><p>${esc(g.connects)} · ${esc(g.licence)}</p>
    <h4>Test result</h4><p>${esc(g.eval.verdict || 'not tested yet')}${g.eval.evidence ? ` <small>(${esc(g.eval.evidence)})</small>` : ''}</p>
    <h4>Current task</h4><p>${esc(g.dev.current_task || 'none')}</p><h4>Next action</h4><p>${esc(g.dev.next_action || '—')}</p>
    <h4>Blockers</h4>${list(g.dev.blockers)}<h4>Gameplay recordings</h4>${list(g.media.gameplay)}<h4>Replays</h4>${list(g.media.replays)}
    <h4>Event logs</h4>${list(g.media.event_logs)}<h4>Model</h4><p>${esc(g.model.repo || '—')}</p></div></div>`;
  dlg.showModal();
  dlg.querySelector('.close').onclick = () => dlg.close();
  const main = dlg.querySelector('.main');
  dlg.querySelectorAll('.thumbs img').forEach((t) => { t.onclick = () => {
    main.src = ims[t.dataset.i].src; document.getElementById('credit').textContent = ims[t.dataset.i].what;
    dlg.querySelectorAll('.thumbs img').forEach((x) => x.classList.toggle('on', x === t)); }; });
  if (main) main.onclick = () => { const f = document.createElement('div'); f.className = 'full'; f.innerHTML = `<img src="${esc(main.src)}" alt="">`;
    f.onclick = () => f.remove(); document.body.append(f); };
}

document.body.innerHTML = `<header><h1>BOT-MMORPG-AI <i>Mission Control</i></h1><a href="scout.html">Game Scout</a><a href="plan.html">Technical table</a>
  <span class="sync">Last sync: ${esc(D.built)} · read-only</span></header><main>
  <div class="counters">${Object.entries(D.counters).map(([k, v]) => `<div class="counter"><b>${v}</b><span>${LABELS[k] || k}</span></div>`).join('')}</div>
  ${featured()}${filters()}<section class="history"><h3>Recent activity</h3><ul>${D.history.slice().reverse().map((h) =>
  `<li>${esc(h.time)} · <b>${esc(h.game_id)}</b> · ${esc(h.event)}: ${esc(h.text)}</li>`).join('') || '<li>none recorded yet</li>'}</ul></section></main><dialog id="dlg"></dialog>`;
['fStage', 'fEval', 'fMedia', 'fWhere', 'q', 'sort'].forEach((id) => document.getElementById(id).addEventListener('input', draw));
document.getElementById('vGrid').onclick = () => { view = 'grid'; document.getElementById('vGrid').setAttribute('aria-pressed', 'true'); document.getElementById('vList').setAttribute('aria-pressed', 'false'); draw(); };
document.getElementById('vList').onclick = () => { view = 'list'; document.getElementById('vList').setAttribute('aria-pressed', 'true'); document.getElementById('vGrid').setAttribute('aria-pressed', 'false'); draw(); };
draw();

/* cards.js — pop-up info cards for people and venues, shared by every page on the site.
 *
 * Any page can call   ELitCards.open({person: "Name"})   or   ELitCards.open({venue: "Venue name"}).
 * Clicking outside the card, scrolling, or Esc fades it out. Names inside a card open their own card
 * (with a ← back button). The lookup box in the nav strip opens cards too.
 * Data: atlas/viz_data.json (rebuilt by the pipeline), loaded the first time it's needed.
 * Each block below is independent — tweak one without touching the others.
 */
(function () {
"use strict";
// ---------------------------------------------------------------- block: settings
const ME = document.currentScript && document.currentScript.src;
const DATA_URL = new URL("../atlas/viz_data.json", ME || location.href).href;
const ALONGSIDE = 8;        // TWEAKABLE: "most often alongside" people on a person card
const OVERLAPS = 6;         // TWEAKABLE: overlapping venues on a venue card
const BRIDGES_SHOWN = 25;   // TWEAKABLE: bridge contributors listed on a venue card
const COLOR = {             // vault category -> README territory color
  "Lit Mags": "#d64545", "Academic Journals": "#5fb4f0", "Books": "#5fb4f0", "Blogs": "#5fb4f0", "Presses": "#5fb4f0",
  "Podcasts": "#5fb4f0", "Organizations": "#6cc24a", "Archives": "#9b4dca", "People + Labs": "#6a5fe0", "Anthologies": "#3a7cc2",
  "Conferences": "#d4a800", "Awards": "#ef8a17", "Art Mags": "#ec6fae", "Programs": "#9aa5b1"};

// ---------------------------------------------------------------- block: data (loaded once)
let D = null, loading = null;
function load() {
  return loading || (loading = fetch(DATA_URL).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(prepare));
}
function prepare(d) {
  const people = new Map(), venues = new Map(), members = d.venues.map(() => []), nv = new Int32Array(d.people_names.length);
  d.people_names.forEach((n, i) => people.set(n.toLowerCase(), i));
  d.venues.forEach((v, i) => venues.set(v.name.toLowerCase(), i));
  d.people_appearances.forEach((apps, i) => {
    const seen = new Set();
    for (const a of apps) if (!seen.has(a[0])) { seen.add(a[0]); members[a[0]].push(i); }
    nv[i] = seen.size;
  });
  const nbr = d.venues.map(() => []);
  for (const [a, b, w] of d.edges) { nbr[a].push([b, w]); nbr[b].push([a, w]); }
  nbr.forEach(l => l.sort((x, y) => y[1] - x[1]));
  return (D = {d, people, venues, members, nv, nbr});
}

// ---------------------------------------------------------------- block: card contents
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const fmt = n => n.toLocaleString("en-US");
const dot = cat => `<i class="ec-dot" style="background:${COLOR[cat] || "#9aa5b1"}"></i>`;
const pLink = i => `<button type="button" class="ec-link" data-p="${i}">${esc(D.d.people_names[i])}</button>`;
const vLink = v => `<button type="button" class="ec-link" data-v="${v}">${esc(D.d.venues[v].name)}</button>`;
const span = (a, b) => a == null ? "undated" : (b && b !== a ? `${a}–${b}` : `${a}`);

function personHTML(i) {
  const {d, members, nv} = D, per = new Map();
  for (const [v, s, e] of d.people_appearances[i]) {          // one row per venue: earliest start, latest end
    const r = per.get(v) || {v, s: null, e: null}, end = e || s;
    if (s && (r.s == null || s < r.s)) r.s = s;
    if (end && (r.e == null || end > r.e)) r.e = end;
    per.set(v, r);
  }
  const rows = [...per.values()].sort((a, b) => (a.s ?? 1e4) - (b.s ?? 1e4) || d.venues[a.v].name.localeCompare(d.venues[b.v].name));
  const ys = rows.flatMap(r => [r.s, r.e]).filter(Boolean);
  const shared = new Map();
  for (const r of rows) for (const p of members[r.v]) if (p !== i) shared.set(p, (shared.get(p) || 0) + 1);
  const along = [...shared].filter(([, c]) => c >= 2).sort((a, b) => b[1] - a[1] || nv[b[0]] - nv[a[0]]).slice(0, ALONGSIDE);
  let html = `<h3>${esc(d.people_names[i])}</h3>
    <p class="ec-meta">${rows.length} venue${rows.length === 1 ? "" : "s"}${ys.length ? ` · ${span(Math.min(...ys), Math.max(...ys))}` : ""}${rows.length >= 2 ? " · bridge" : ""}</p>
    <h4>Venues, in date order</h4><ul class="ec-list">${rows.map(r => `<li><span class="ec-yr">${span(r.s, r.e)}</span>${dot(d.venues[r.v].category)}${vLink(r.v)}</li>`).join("")}</ul>`;
  if (along.length) html += `<h4>Most often alongside</h4><ul class="ec-list">${along.map(([p, c]) => `<li>${pLink(p)}<span class="ec-n">${c} shared</span></li>`).join("")}</ul>`;
  else if (rows.length === 1) html += `<p class="ec-meta">Appears in one venue, alongside ${fmt(members[rows[0].v].length - 1)} other contributors.</p>`;
  return html;
}

function venueHTML(v) {
  const {d, members, nv, nbr} = D, V = d.venues[v];
  const ppl = members[v], bridges = ppl.filter(p => nv[p] >= 2).sort((a, b) => nv[b] - nv[a] || d.people_names[a].localeCompare(d.people_names[b]));
  const shown = bridges.slice(0, BRIDGES_SHOWN), more = bridges.length - shown.length, onlyHere = ppl.length - bridges.length;
  let html = `<h3>${esc(V.name)}</h3>
    <p class="ec-meta">${dot(V.category)}${esc(V.category)} · ${V.dated ? span(V.year_start, V.year_end) : "undated"} · ${fmt(ppl.length)} contributors · ${fmt(bridges.length)} bridges</p>`;
  if (nbr[v].length) html += `<h4>Shares the most people with</h4><ul class="ec-list">${nbr[v].slice(0, OVERLAPS).map(([o, w]) => `<li>${dot(d.venues[o].category)}${vLink(o)}<span class="ec-n">${fmt(w)}</span></li>`).join("")}</ul>`;
  if (shown.length) html += `<h4>Bridge contributors</h4><ul class="ec-list">${shown.map(p => `<li>${pLink(p)}<span class="ec-n">${nv[p]} venues</span></li>`).join("")}</ul>`;
  html += `<p class="ec-meta">${more > 0 ? `and ${fmt(more)} more bridges; ` : ""}${fmt(onlyHere)} contributor${onlyHere === 1 ? "" : "s"} appear only here.</p>`;
  return html;
}

// ---------------------------------------------------------------- block: the card element
let card, body, back, history = [], last = {x: innerWidth / 2, y: 120}, shownAt = 0;
function ensureCard() {
  if (card) return;
  card = document.createElement("div"); card.id = "ec-card"; card.setAttribute("role", "dialog"); card.setAttribute("aria-label", "Details");
  card.innerHTML = `<div class="ec-bar"><button type="button" class="ec-back" aria-label="Back" hidden>←</button><button type="button" class="ec-x" aria-label="Close">×</button></div><div class="ec-body"></div>`;
  document.body.append(card);
  body = card.querySelector(".ec-body"); back = card.querySelector(".ec-back");
  card.querySelector(".ec-x").addEventListener("click", close);
  back.addEventListener("click", () => { history.pop(); render(history[history.length - 1], false); });
  card.addEventListener("click", e => {
    const b = e.target.closest(".ec-link"); if (!b) return;
    const t = b.dataset.p != null ? {pi: +b.dataset.p} : {vi: +b.dataset.v};
    history.push(t); render(t, false);
  });
}
function place(at) {
  const w = card.offsetWidth, h = card.offsetHeight, pad = 8;
  let x = at.x + 14, y = at.y + 14;
  if (x + w > innerWidth - pad) x = Math.max(pad, at.x - w - 14);
  if (y + h > innerHeight - pad) y = Math.max(pad, innerHeight - h - pad);
  card.style.left = x + "px"; card.style.top = y + "px";
}
function render(t, reposition, at) {
  if (!D) { body.innerHTML = `<p class="ec-meta">Loading…</p>`; }
  else if (t.pi != null) body.innerHTML = personHTML(t.pi);
  else if (t.vi != null) body.innerHTML = venueHTML(t.vi);
  else body.innerHTML = `<h3>${esc(t.label)}</h3><p class="ec-meta">Not found in the contributor data.</p>`;
  back.hidden = history.length < 2;
  body.scrollTop = 0;
  if (reposition) place(at);
}
function resolve(o) {
  if (o.person != null) { const i = D.people.get(String(o.person).trim().toLowerCase()); return i != null ? {pi: i} : {label: o.person}; }
  if (o.venue != null) { const v = D.venues.get(String(o.venue).trim().toLowerCase()); return v != null ? {vi: v} : {label: o.venue}; }
  return {label: "?"};
}
function open(o) {
  ensureCard();
  const at = o.at || last; history = [];
  render({}, false); card.classList.add("show"); shownAt = performance.now(); place(at);
  load().then(() => { const t = resolve(o); history = [t]; render(t, true, at); })
        .catch(() => { body.innerHTML = `<p class="ec-meta">Couldn’t load the contributor data.</p>`; });
}
function close() { if (card) card.classList.remove("show"); }

// ---------------------------------------------------------------- block: dismiss on click-away, scroll, Esc
const outside = e => card && card.classList.contains("show") && !card.contains(e.target);
document.addEventListener("pointerdown", e => { last = {x: e.clientX, y: e.clientY}; if (outside(e) && !e.target.closest(".site-search-wrap")) close(); }, true);
document.addEventListener("wheel", e => { if (outside(e)) close(); }, {capture: true, passive: true});
document.addEventListener("scroll", e => { if (outside(e) && performance.now() - shownAt > 250) close(); }, true);
document.addEventListener("keydown", e => { if (e.key === "Escape") close(); });

// ---------------------------------------------------------------- block: nav lookup box
function wireSearch() {
  const input = document.querySelector(".site-search"), list = document.querySelector(".site-search-results");
  if (!input || !list) return;
  let hits = [];
  const choose = h => { list.hidden = true; input.blur(); const r = input.getBoundingClientRect(); open({...h.o, at: {x: r.left - 14, y: r.bottom - 6}}); };
  input.addEventListener("focus", () => load().catch(() => {}));
  input.addEventListener("input", () => load().then(() => {
    const q = input.value.trim().toLowerCase(); if (q.length < 2) { list.hidden = true; return; }
    const vs = D.d.venues.map((v, i) => [v.name, i]).filter(([n]) => n.toLowerCase().includes(q)).slice(0, 5)
      .map(([n, i]) => ({label: n, kind: "venue", o: {venue: n}}));
    const starts = [], contains = [];
    for (const n of D.d.people_names) { const l = n.toLowerCase(); if (l.startsWith(q)) starts.push(n); else if (contains.length < 20 && l.includes(q)) contains.push(n); if (starts.length >= 8) break; }
    const ps = [...starts, ...contains].slice(0, 8).map(n => ({label: n, kind: "person", o: {person: n}}));
    hits = [...vs, ...ps];
    list.innerHTML = hits.length ? hits.map((h, k) => `<li><button type="button" data-k="${k}">${esc(h.label)}<span>${h.kind}</span></button></li>`).join("") : `<li class="none">No matches</li>`;
    list.hidden = false;
  }));
  input.addEventListener("keydown", e => { if (e.key === "Enter" && hits[0]) { e.preventDefault(); choose(hits[0]); } if (e.key === "Escape") list.hidden = true; });
  input.addEventListener("blur", () => setTimeout(() => { list.hidden = true; }, 150));
  list.addEventListener("pointerdown", e => { const b = e.target.closest("button"); if (b) { e.preventDefault(); choose(hits[+b.dataset.k]); } });
}
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", wireSearch); else wireSearch();

window.ELitCards = {open, close};
})();

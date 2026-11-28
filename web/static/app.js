"use strict";
const $ = (s) => document.querySelector(s);
const fmt = (n) => n ? n.toLocaleString("cs-CZ") : null;

const L = window.RealityLogic;

// One static snapshot written by build_site.py; all filtering runs in the browser.
let DATA = { generated_at: null, listings: [] };
async function loadData() {
  const r = await fetch("data.json", { headers: { Accept: "application/json" }, cache: "no-cache" });
  if (!r.ok) throw new Error(r.status);
  DATA = await r.json();
}

function energyCodes() {
  return [...document.querySelectorAll("#f-energy input:checked")].map((c) => c.value);
}

// escape untrusted scraped strings before they hit innerHTML (XSS guard)
const esc = (s) => s == null ? "" : String(s).replace(/[&<>"']/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
// only allow http(s) image URLs (the CSP also restricts hosts)
const safeImg = (u) => (typeof u === "string" && /^https?:\/\//.test(u)) ? u : null;

function sources() {
  return [...document.querySelectorAll("#f-source input:checked")].map((c) => c.value);
}

function filters() {
  const en = energyCodes(), src = sources();
  return {
    category: $("#f-category").value,
    // all boxes ticked = no filter, so listings without an energy class still show
    energy: en.length < 7 ? en : [],
    source: src.length < document.querySelectorAll("#f-source input").length ? src : [],
    areaMin: Number($("#f-amin").value) || 0,
    areaMax: Number($("#f-amax").value) || 10000,
    terrace: $("#f-terrace").checked,
    parking: $("#f-parking").checked,
    hasPrice: $("#f-price").checked,
    discounted: $("#f-drop").checked,
    sort: $("#f-sort").value,
  };
}

const fmtDay = (iso) => new Date(iso + "T00:00:00").toLocaleDateString("cs-CZ", { day: "numeric", month: "numeric", year: "numeric" });

// "↓ 5,1 % · −300 000 Kč  původně 5 900 000 Kč (12. 9. 2026)" — the price move
// since the listing was first seen; numbers only, nothing scraped is interpolated.
function deltaHtml(c) {
  if (!c) return "";
  const down = c.diff < 0;
  const pct = Math.abs(c.pct).toLocaleString("cs-CZ", { maximumFractionDigits: 1 });
  return `<div class="delta ${down ? "down" : "up"}" title="poslední změna ${fmtDay(c.changed)}">
      <b>${down ? "↓" : "↑"} ${pct} %</b>
      <span>${down ? "−" : "+"}${fmt(Math.abs(c.diff))} Kč</span>
      <span class="was">původně <s>${fmt(c.first)} Kč</s> (${fmtDay(c.since)})</span>
    </div>`;
}

function card(l) {
  const el = document.createElement("article");
  el.className = "card";
  el.tabIndex = 0;
  const price = l.price_czk
    ? `<div class="price">${fmt(l.price_czk)} Kč${l.price_m2 ? `<span class="pm2">${fmt(l.price_m2)} Kč/m²</span>` : ""}</div>`
    : `<div class="price none">cena na vyžádání</div>`;
  const delta = deltaHtml(L.priceChange(l));
  const img = safeImg(l.image);
  const thumb = img
    ? `<img loading="lazy" decoding="async" alt="" src="${esc(img)}">`
    : `<div class="ph">⌂</div>`;
  const loc = [l.city, l.citypart].filter(Boolean).map(esc).join(" · ");
  const multi = l.n_portals > 1;
  const badge = multi
    ? `<span class="src multi">${l.n_portals}× portál</span>`
    : `<span class="src src-${esc(l.source)}">${esc(l.source)}</span>`;
  const offers = multi
    ? `<table class="ptable mini"><tbody>${(l.offers || []).map(priceRow).join("")}</tbody></table>`
    : "";
  el.innerHTML = `
    <div class="thumb">${thumb}
      ${l.energy ? `<span class="badge ${esc(l.energy)}">${esc(l.energy)}</span>` : ""}
      ${badge}</div>
    <div class="body">
      ${price}
      ${delta}
      <div class="name">${esc(l.name)}</div>
      <div class="meta"><span>${l.usable_area || "?"} m²</span><span>${esc(l.category)}</span><span>${loc}</span></div>
      <div class="tags">
        <span class="tag ${l.terrace ? "on" : ""}">terasa</span>
        <span class="tag ${l.parking ? "on" : ""}">parkování</span>
        ${l.condition ? `<span class="tag">${esc(l.condition)}</span>` : ""}
      </div>
      ${offers}
    </div>`;
  const open = () => showHistory(l);
  el.addEventListener("click", open);
  el.addEventListener("keydown", (e) => { if (e.key === "Enter") open(); });
  return el;
}

function priceRow(l) {
  const href = /^https?:\/\//.test(l.url || "") ? esc(l.url) : "#";
  return `<tr>
    <td><span class="src src-${esc(l.source)} inline">${esc(l.source)}</span></td>
    <td class="pr">${l.price_czk ? fmt(l.price_czk) + " Kč" : "—"}</td>
    <td class="pm2c">${l.price_m2 ? fmt(l.price_m2) : ""}</td>
    <td><a href="${href}" target="_blank" rel="noopener noreferrer" aria-label="otevřít">→</a></td>
  </tr>`;
}

function matchCard(g) {
  const el = document.createElement("article");
  el.className = "card match";
  const img = safeImg(g.image) ? `<img loading="lazy" decoding="async" alt="" src="${esc(g.image)}">` : `<div class="ph">⌂</div>`;
  const loc = [g.city, g.citypart].filter(Boolean).map(esc).join(" · ");
  el.innerHTML = `
    <div class="thumb">${img}
      ${g.energy ? `<span class="badge ${esc(g.energy)}">${esc(g.energy)}</span>` : ""}
      <span class="src-count">${g.sources.length}× portál</span></div>
    <div class="body">
      <div class="name">${esc(g.category)} · ${g.area} m² · ${loc}</div>
      <table class="ptable">
        <thead><tr><th>portál</th><th>cena</th><th>Kč/m²</th><th></th></tr></thead>
        <tbody>${g.listings.map(priceRow).join("")}</tbody>
      </table>
      ${g.spread ? `<div class="spread">rozdíl cen: <b>${fmt(g.spread)} Kč</b></div>` : ""}
    </div>`;
  return el;
}

// Cards are built a batch at a time as the user scrolls: a sentinel after the
// last card asks for the next batch shortly before it comes into view.
const BATCH = 48;
let pending = null;
const sentinel = document.createElement("div");
sentinel.className = "sentinel";
const more = new IntersectionObserver((entries) => {
  if (entries.some((e) => e.isIntersecting)) renderBatch();
}, { rootMargin: "1200px" });

function renderBatch() {
  more.unobserve(sentinel);
  sentinel.remove();
  if (!pending) return;
  const frag = document.createDocumentFragment();
  pending.items.splice(0, BATCH).forEach((x) => frag.appendChild(pending.make(x)));
  $("#grid").appendChild(frag);
  if (!pending.items.length) { pending = null; return; }
  $("#grid").appendChild(sentinel);
  more.observe(sentinel);     // re-observing fires again if it is still in view
}

function render(items, make, countText, emptyText) {
  const grid = $("#grid");
  $("#count").textContent = countText;
  grid.innerHTML = "";
  pending = null;
  if (!items.length) { grid.innerHTML = `<div class="empty">${emptyText}</div>`; return; }
  pending = { items: items.slice(), make };
  renderBatch();
}

function loadMatches() {
  $("#f-matches").classList.add("on");
  const g = L.matches(DATA.listings);
  render(g, matchCard, `${g.length} nemovitostí na ≥2 portálech`, "Žádné shody napříč portály.");
}

function load() {
  $("#f-matches").classList.remove("on");
  const rows = L.filterListings(DATA.listings, filters());
  render(rows, card, `${rows.length} nemovitostí`, "Žádná nemovitost neodpovídá filtru.");
}

// Chart.js is only needed for the price chart, so it is fetched on first use
// (pinned version + subresource-integrity hash).
let chartLib;
function loadChart() {
  chartLib = chartLib || new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = "https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js";
    s.integrity = "sha384-9nhczxUqK87bcKHh20fSQcTGD4qq5GhayNYSYWqwBkINBhOfQLg/P5HG5lF1urn4";
    s.crossOrigin = "anonymous";
    s.onload = resolve;
    s.onerror = () => { chartLib = null; reject(new Error("chart.js")); };   // retry next time
    document.head.appendChild(s);
  });
  return chartLib;
}

let chart, shown;
async function showHistory(l) {
  const d = { points: L.expandHistory(l.h) };
  $("#modal-title").textContent = l.name;
  $("#modal-link").href = /^https?:\/\//.test(l.url || "") ? l.url : "#";  // no javascript: URLs
  $("#modal").hidden = false;
  shown = l.uid;
  try { await loadChart(); } catch { return; }   // the modal still offers the listing link
  if (shown !== l.uid) return;                   // closed or switched meanwhile
  const ctx = $("#chart");
  if (chart) chart.destroy();
  chart = new Chart(ctx, {
    type: "line",
    data: {
      labels: d.points.map((p) => p.date),
      datasets: [{
        label: "Cena (Kč)",
        data: d.points.map((p) => p.price),
        borderColor: "#34e2a8", backgroundColor: "rgba(52,226,168,.15)",
        fill: true, stepped: true, pointRadius: d.points.length > 60 ? 0 : 3,
      }],
    },
    options: {
      plugins: { legend: { display: false } },
      scales: {
        y: { ticks: { color: "#8a99a8", callback: (v) => (v / 1e6).toFixed(1) + "M" }, grid: { color: "#232e3a" } },
        x: { ticks: { color: "#8a99a8" }, grid: { display: false } },
      },
    },
  });
}

function closeModal() { shown = null; $("#modal").hidden = true; if (chart) { chart.destroy(); chart = null; } }

function preset() {
  $("#f-category").value = "";
  document.querySelectorAll("#f-energy input").forEach((c) => { c.checked = "AB".includes(c.value); });
  document.querySelectorAll("#f-source input").forEach((c) => { c.checked = true; });
  $("#f-amin").value = 80; $("#f-amax").value = 115;
  $("#f-terrace").checked = true; $("#f-parking").checked = true;
  $("#f-sort").value = "best";
  load();
}

async function init() {
  try {
    await loadData();
  } catch (e) {
    $("#grid").innerHTML = `<div class="empty">Chyba načítání dat (${esc(e.message)}).</div>`;
    return;
  }
  const s = L.stats(DATA.listings);
  $("#stats").innerHTML =
    `<div><b>${s.total}</b><span>nabídek</span></div>` +
    `<div><b>${s.byty}</b><span>bytů</span></div>` +
    `<div><b>${s.domy}</b><span>domů</span></div>` +
    `<div><b>${s.ab}</b><span>třída A/B</span></div>` +
    `<div><b>${s.down}</b><span>zlevněno</span></div>` +
    `<div><b>${s.up}</b><span>zdraženo</span></div>`;
  const at = new Date(DATA.generated_at || NaN);
  if (!isNaN(at)) {
    $("#updated").textContent = "okres Jihlava · aktualizováno " +
      at.toLocaleString("cs-CZ", { dateStyle: "medium", timeStyle: "short" });
  }
  document.querySelectorAll(".filters input, .filters select").forEach((el) =>
    el.addEventListener("change", load));
  $("#f-preset").addEventListener("click", preset);
  $("#f-matches").addEventListener("click", loadMatches);
  $("#modal-close").addEventListener("click", closeModal);
  $("#modal").addEventListener("click", (e) => { if (e.target.id === "modal") closeModal(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeModal(); });
  load();
}

init();

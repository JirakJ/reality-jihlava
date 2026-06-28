"use strict";
const $ = (s) => document.querySelector(s);
const fmt = (n) => n ? n.toLocaleString("cs-CZ") : null;

async function json(url) {
  const r = await fetch(url, { headers: { Accept: "application/json" } });
  if (!r.ok) throw new Error(r.status);
  return r.json();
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

function query() {
  const p = new URLSearchParams();
  const cat = $("#f-category").value;
  if (cat) p.set("category", cat);
  const en = energyCodes();
  if (en.length && en.length < 7) p.set("energy", en.join(","));
  const src = sources();
  if (src.length && src.length < 4) p.set("source", src.join(","));
  p.set("area_min", $("#f-amin").value || 0);
  p.set("area_max", $("#f-amax").value || 10000);
  if ($("#f-terrace").checked) p.set("terrace", 1);
  if ($("#f-parking").checked) p.set("parking", 1);
  if ($("#f-price").checked) p.set("has_price", 1);
  p.set("sort", $("#f-sort").value);
  return p.toString();
}

function card(l) {
  const el = document.createElement("article");
  el.className = "card";
  el.tabIndex = 0;
  const price = l.price_czk
    ? `<div class="price">${fmt(l.price_czk)} Kč${l.price_m2 ? `<span class="pm2">${fmt(l.price_m2)} Kč/m²</span>` : ""}</div>`
    : `<div class="price none">cena na vyžádání</div>`;
  const img = safeImg(l.image);
  const thumb = img
    ? `<img loading="lazy" alt="" src="${esc(img)}">`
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
      <div class="name">${esc(l.name)}</div>
      <div class="meta"><span>${l.usable_area || "?"} m²</span><span>${esc(l.category)}</span><span>${loc}</span></div>
      <div class="tags">
        <span class="tag ${l.terrace ? "on" : ""}">terasa</span>
        <span class="tag ${l.parking ? "on" : ""}">parkování</span>
        ${l.condition ? `<span class="tag">${esc(l.condition)}</span>` : ""}
      </div>
      ${offers}
    </div>`;
  const open = () => showHistory(l.uid);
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
  const img = safeImg(g.image) ? `<img loading="lazy" alt="" src="${esc(g.image)}">` : `<div class="ph">⌂</div>`;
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

async function loadMatches() {
  $("#f-matches").classList.add("on");
  const grid = $("#grid");
  grid.innerHTML = `<div class="empty">Hledám shody napříč portály…</div>`;
  try {
    const g = await json("/api/matches");
    $("#count").textContent = `${g.length} nemovitostí na ≥2 portálech`;
    grid.innerHTML = "";
    if (!g.length) { grid.innerHTML = `<div class="empty">Žádné shody napříč portály.</div>`; return; }
    const frag = document.createDocumentFragment();
    g.forEach((x) => frag.appendChild(matchCard(x)));
    grid.appendChild(frag);
  } catch (e) {
    grid.innerHTML = `<div class="empty">Chyba načítání (${e.message}).</div>`;
  }
}

async function load() {
  $("#f-matches").classList.remove("on");
  const grid = $("#grid");
  grid.innerHTML = `<div class="empty">Načítám…</div>`;
  try {
    const rows = await json("/api/listings?" + query());
    $("#count").textContent = `${rows.length} nemovitostí`;
    grid.innerHTML = "";
    if (!rows.length) { grid.innerHTML = `<div class="empty">Žádná nemovitost neodpovídá filtru.</div>`; return; }
    const frag = document.createDocumentFragment();
    rows.forEach((l) => frag.appendChild(card(l)));
    grid.appendChild(frag);
  } catch (e) {
    grid.innerHTML = `<div class="empty">Chyba načítání (${e.message}).</div>`;
  }
}

let chart;
async function showHistory(uid) {
  const d = await json(`/api/listings/${encodeURIComponent(uid)}/history`);
  $("#modal-title").textContent = d.name;
  $("#modal-link").href = /^https?:\/\//.test(d.url || "") ? d.url : "#";  // no javascript: URLs
  $("#modal").hidden = false;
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
        fill: true, tension: .25, pointRadius: 3,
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

function closeModal() { $("#modal").hidden = true; if (chart) { chart.destroy(); chart = null; } }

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
    const s = await json("/api/stats");
    $("#stats").innerHTML =
      `<div><b>${s.total}</b><span>nabídek</span></div>` +
      `<div><b>${s.byty}</b><span>bytů</span></div>` +
      `<div><b>${s.domy}</b><span>domů</span></div>` +
      `<div><b>${s.ab}</b><span>třída A/B</span></div>`;
  } catch { /* stats are decorative */ }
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

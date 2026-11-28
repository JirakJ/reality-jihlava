"use strict";
// Pure data logic for the static dashboard: filtering, sorting and cross-portal
// grouping over the listings exported by build_site.py. No DOM access, so it
// also loads under Node (see tests/test_logic.mjs).
(function (root) {
  const DISP_RE = /(\d\s*\+\s*(?:kk|\d))/i;

  // lowercase + strip diacritics, for matching obec names across portals
  const norm = (s) => (s || "").normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase().trim();

  // 'Prodej bytu 3+kk 74 m²' -> '3+kk'; '' when the name has no disposition
  const disp = (name) => {
    const m = DISP_RE.exec(name || "");
    return m ? m[1].replace(/\s/g, "").toLowerCase() : "";
  };

  const avg = (items) => {
    const p = items.map((i) => i.price_czk).filter(Boolean);
    return p.length ? p.reduce((a, b) => a + b, 0) / p.length : null;
  };

  // Partition listings so cross-portal duplicates of one property land in the
  // same group. Key = category + obec + area + disposition; disposition-less
  // names (realingo addresses) attach to the nearest-price same-area bucket;
  // each bucket is split into ±15 % price clusters (the same flat sits within
  // ~15 % across portals, bigger jumps = distinct units). Every row lands in
  // exactly one cluster (non-bucketable / priceless rows become singletons).
  function clusterGroups(rows) {
    const base = (r) => `${r.category}|${norm(r.city)}|${r.usable_area}`;
    const buckets = new Map(), byBase = new Map(), loose = [], singles = [];
    for (const r of rows) {
      if (r.usable_area == null || !r.city) { singles.push([r]); continue; }
      const d = disp(r.name);
      if (!d) { loose.push(r); continue; }
      const b = base(r), key = `${b}|${d}`;
      if (!buckets.has(key)) {
        buckets.set(key, []);
        if (!byBase.has(b)) byBase.set(b, []);
        byBase.get(b).push(key);
      }
      buckets.get(key).push(r);
    }
    for (const r of loose) {
      const b = base(r), cands = byBase.get(b);
      let key = `${b}|`;   // houses never have an X+kk -> group them together
      if (cands && r.price_czk) {
        let best = Infinity;
        for (const k of cands) {
          const d = Math.abs((avg(buckets.get(k)) || 0) - r.price_czk);
          if (d < best) { best = d; key = k; }
        }
      }
      if (!buckets.has(key)) buckets.set(key, []);
      buckets.get(key).push(r);
    }
    const clusters = [];
    for (const items of buckets.values()) {
      const priced = items.filter((i) => i.price_czk).sort((a, b) => a.price_czk - b.price_czk);
      let cur = [];
      for (const it of priced) {
        if (cur.length && it.price_czk > cur[cur.length - 1].price_czk * 1.15) {
          clusters.push(cur); cur = [];
        }
        cur.push(it);
      }
      if (cur.length) clusters.push(cur);
      for (const i of items) if (!i.price_czk) clusters.push([i]);   // priceless -> own card
    }
    return clusters.concat(singles);
  }

  // Price move since the listing was first seen, from its change-point history:
  // {first, last, diff, pct, since (first seen), changed (day of the last move)};
  // null when the price never moved or is unknown.
  function priceChange(l) {
    const h = l.h || [];
    if (h.length < 2) return null;
    const first = h[0][1], last = h[h.length - 1][1];
    if (!first || !last || first === last) return null;
    let changed = h[0][0];
    for (let i = 1; i < h.length; i++) if (h[i][1] !== h[i - 1][1]) changed = h[i][0];
    return { first, last, diff: last - first, pct: (last - first) / first * 100, since: h[0][0], changed };
  }
  const movePct = (r) => { const c = priceChange(r); return c ? c.pct : 0; };

  // Comparators mirror SQLite ordering: NULLs first ascending, last descending.
  const cmp = (a, b) => (a == null ? (b == null ? 0 : -1) : b == null ? 1 : a < b ? -1 : a > b ? 1 : 0);
  const asc = (f) => (a, b) => cmp(f(a), f(b));
  const desc = (f) => (a, b) => cmp(f(b), f(a));
  const chain = (...fs) => (a, b) => { for (const f of fs) { const c = f(a, b); if (c) return c; } return 0; };
  const SORTS = {
    best: chain(asc((r) => Math.abs(r.usable_area - 95)), asc((r) => r.price_m2)),
    price: asc((r) => r.price_czk),
    price_d: desc((r) => r.price_czk),
    area: desc((r) => r.usable_area),
    pm2: asc((r) => r.price_m2),
    newest: desc((r) => r.first_seen),
    drop: chain(asc(movePct), asc((r) => r.price_m2)),   // biggest discount first
  };

  const byPrice = (a, b) => (a.price_czk || Infinity) - (b.price_czk || Infinity);

  // f: {category, energy[], source[], areaMin, areaMax, terrace, parking, hasPrice,
  //     discounted, sort}
  // Returns one card per property; cross-portal duplicates are collapsed onto
  // the first listing in sort order, which carries every portal's offer.
  function filterListings(all, f, limit = 400) {
    const energy = f.energy && f.energy.length ? new Set(f.energy) : null;
    const source = f.source && f.source.length ? new Set(f.source) : null;
    const rows = all.filter((r) =>
      r.usable_area != null && r.usable_area >= f.areaMin && r.usable_area <= f.areaMax &&
      (!f.category || r.category === f.category) &&
      (!source || source.has(r.source)) &&
      (!energy || energy.has(r.energy)) &&
      (!f.terrace || r.terrace === 1) &&
      (!f.parking || r.parking === 1) &&
      (!f.hasPrice || r.price_czk > 0) &&
      (!f.discounted || movePct(r) < 0));
    rows.sort(SORTS[f.sort] || SORTS.best);

    const gid = new Map();
    clusterGroups(rows).forEach((cl, i) => cl.forEach((it) => gid.set(it.uid, i)));
    const reps = new Map();
    for (const r of rows) {
      const g = gid.get(r.uid);
      if (!reps.has(g)) reps.set(g, { rep: r, members: [] });
      reps.get(g).members.push(r);
    }
    return [...reps.values()].slice(0, limit).map(({ rep, members }) => {
      const portals = [...new Set(members.map((m) => m.source))].sort();
      return {
        ...rep, portals, n_portals: portals.length,
        offers: members.map((m) => ({
          source: m.source, price_czk: m.price_czk, price_m2: m.price_m2, url: m.url,
        })).sort(byPrice),
      };
    });
  }

  // The same property listed on >=2 portals, with a per-portal price table.
  function matches(all) {
    const rows = all.filter((r) => r.usable_area != null && r.city != null);
    const out = [];
    for (const group of clusterGroups(rows)) {
      const sources = [...new Set(group.map((i) => i.source))].sort();
      if (sources.length < 2) continue;
      const cl = [...group].sort(byPrice);
      const prices = cl.map((i) => i.price_czk).filter(Boolean);
      const first = (k) => { const hit = cl.find((i) => i[k]); return hit ? hit[k] : null; };
      out.push({
        category: cl[0].category, area: cl[0].usable_area,
        city: cl[0].city, citypart: cl[0].citypart,
        energy: first("energy"), image: first("image"), sources,
        spread: prices.length > 1 ? Math.max(...prices) - Math.min(...prices) : 0,
        min_price: prices.length ? Math.min(...prices) : null,
        listings: cl,
      });
    }
    return out.sort((a, b) => b.sources.length - a.sources.length || b.spread - a.spread);
  }

  function stats(all) {
    const n = (p) => all.filter(p).length;
    return {
      total: all.length,
      byty: n((r) => r.category === "byt"),
      domy: n((r) => r.category === "dum"),
      ab: n((r) => r.energy === "A" || r.energy === "B"),
      down: n((r) => movePct(r) < 0),
      up: n((r) => movePct(r) > 0),
    };
  }

  // build_site.py stores the price history as change points [[date, price], …]
  // ending with the last observation; expand it back to one point per day.
  function expandHistory(h) {
    const out = [];
    if (!h || !h.length) return out;
    const day = (s) => Date.parse(s + "T00:00:00Z");
    const iso = (t) => new Date(t).toISOString().slice(0, 10);
    for (let i = 0; i < h.length; i++) {
      const end = i + 1 < h.length ? day(h[i + 1][0]) : day(h[i][0]) + 1;
      for (let t = day(h[i][0]); t < end; t += 86400000) out.push({ date: iso(t), price: h[i][1] });
    }
    return out;
  }

  root.RealityLogic = { clusterGroups, filterListings, matches, stats, expandHistory, priceChange };
})(typeof globalThis !== "undefined" ? globalThis : this);

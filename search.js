/* Breath AQI: place search.
   Save next to index.html (and app_template.html). Loaded AFTER the main app script, it adds a search bar that
   finds a place, moves the map there and shows the estimated AQI for that spot (same gauge, tiles and map).
   Uses free geocoders, no API key: OpenStreetMap Nominatim, with Open-Meteo geocoding as a fallback. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);

  const style = document.createElement('style');
  style.textContent = `
#search{display:flex;flex-direction:column;gap:6px}
#search .srow{display:flex;gap:8px}
#search input{flex:1;min-width:0;min-height:44px;border-radius:22px;border:1px solid #2C3744;background:#18202A;color:#F2F4F7;padding:0 16px;font:inherit;font-size:15px}
#search input::placeholder{color:#8794A3}
#search input:focus-visible,#search button:focus-visible{outline:2px solid #ffb347;outline-offset:2px}
#qgo{padding:0 18px;border-radius:22px;background:#F2F4F7;color:#0F1419;font-weight:600}
#qgo:disabled{opacity:.5;cursor:default}
#qres{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:6px}
#qres button{width:100%;text-align:left;background:#18202A;border-radius:12px;padding:8px 14px;font-size:14px}
#qres button:hover{background:#232B35}
#search .sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
#qstat.warn{color:#ffb347}
@media (min-width:1000px){#search{grid-column:1;grid-row:2}#ringwrap{grid-row:3}#fc{grid-row:4}#acc{grid-row:5}#mapcard{grid-row:1 / span 5}}`;
  document.head.appendChild(style);

  const form = document.createElement('form');
  form.id = 'search'; form.setAttribute('role', 'search');
  form.innerHTML = '<label for="q" class="sr">Search a place</label>' +
    '<div class="srow"><input id="q" type="search" placeholder="Search a place, e.g. Murthal, Sonipat" autocomplete="off" enterkeyhint="search">' +
    '<button type="submit" id="qgo">Search</button></div>' +
    '<div id="qstat" class="sub" role="status" aria-live="polite"></div><ul id="qres" hidden></ul>';
  const anchor = $('top'); anchor.parentNode.insertBefore(form, anchor.nextSibling);

  const input = $('q'), go = $('qgo'), stat = $('qstat'), res = $('qres'), cache = new Map();
  const setStat = (t, warn) => { stat.textContent = t; stat.className = 'sub' + (warn ? ' warn' : ''); };
  const clearList = () => { res.innerHTML = ''; res.hidden = true; };

  async function jget(url) {
    const c = new AbortController(), t = setTimeout(() => c.abort(), 8000);
    try { const r = await fetch(url, { signal: c.signal, headers: { Accept: 'application/json' } }); if (!r.ok) throw new Error('HTTP ' + r.status); return await r.json(); }
    finally { clearTimeout(t); }
  }
  const short = s => String(s).split(',').slice(0, 3).map(x => x.trim()).join(', ');

  async function geocode(q) {
    const key = q.toLowerCase(); if (cache.has(key)) return cache.get(key);
    const G = D.grid, vb = [G.lon0 - 0.3, G.lat1 + 0.3, G.lon1 + 0.3, G.lat0 - 0.3].join(',');   // bias results to your coverage area
    let out = [];
    try {
      const j = await jget('https://nominatim.openstreetmap.org/search?format=jsonv2&limit=5&countrycodes=in&viewbox=' + vb + '&q=' + encodeURIComponent(q));
      out = j.map(x => ({ label: short(x.display_name), lat: +x.lat, lon: +x.lon }));
    } catch (e) { /* fall through to the second geocoder */ }
    if (!out.length) {
      const j = await jget('https://geocoding-api.open-meteo.com/v1/search?count=5&language=en&countryCode=IN&name=' + encodeURIComponent(q));
      out = (j.results || []).map(x => ({ label: [x.name, x.admin2, x.admin1].filter(Boolean).join(', '), lat: x.latitude, lon: x.longitude }));
    }
    cache.set(key, out); return out;
  }

  const km = (a, b, c, d) => { const R = 6371, r = Math.PI / 180, x = (c - a) * r, y = (d - b) * r;
    const h = Math.sin(x / 2) ** 2 + Math.cos(a * r) * Math.cos(c * r) * Math.sin(y / 2) ** 2; return 2 * R * Math.asin(Math.sqrt(h)); };

  function choose(r) {
    pt = { lat: r.lat, lon: r.lon, label: r.label };           // pt, map, render, D come from the main app script
    map.flyTo([r.lat, r.lon], Math.max(map.getZoom(), 11));
    render(); clearList(); input.value = r.label;
    const G = D.grid, inside = r.lat <= G.lat1 && r.lat >= G.lat0 && r.lon >= G.lon0 && r.lon <= G.lon1;
    let best = null; D.stations.forEach(s => { const d = km(r.lat, r.lon, s.lat, s.lon); if (!best || d < best.d) best = { d, n: s.name }; });
    const far = !inside || (best && best.d > 15);
    setStat('Estimate for ' + r.label + '.' + (best ? ' Nearest station: ' + best.n + ', ' + best.d.toFixed(1) + ' km.' : '') +
            (far ? ' Far from the station network, so treat this as a rough estimate.' : ''), far);
  }

  form.addEventListener('submit', async e => {
    e.preventDefault(); const q = input.value.trim(); if (q.length < 2) return;
    go.disabled = true; setStat('Searching…'); clearList();
    try {
      const r = await geocode(q);
      if (!r.length) setStat('No place found. Try adding the city, e.g. "Murthal, Sonipat".', true);
      else if (r.length === 1) choose(r[0]);
      else {
        setStat('Pick a result:');
        r.forEach(x => { const li = document.createElement('li'), b = document.createElement('button');
          b.type = 'button'; b.textContent = x.label; b.onclick = () => choose(x); li.appendChild(b); res.appendChild(li); });
        res.hidden = false;
      }
    } catch (err) { setStat('Search needs an internet connection. Try again.', true); }
    setTimeout(() => { go.disabled = false; }, 1100);          // stay under the free geocoder rate limit (1 request/second)
  });
  input.addEventListener('keydown', e => { if (e.key === 'Escape') { clearList(); setStat(''); } });

  const baseRender = render;                                   // keep the searched place name in the header
  render = function () { baseRender(); if (pt && pt.label) $('place').textContent = pt.label; };
  map.on('click', () => { clearList(); setStat(''); input.value = ''; });
})();
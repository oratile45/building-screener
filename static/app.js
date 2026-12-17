(() => {
  const CLASS_HEX = { 1: '#4393c3', 2: '#2ca25f', 3: '#fd8d3c', 4: '#de2d26' };
  const CLASS_RGB = { 1: [67, 147, 195], 2: [44, 162, 95], 3: [253, 141, 60], 4: [222, 45, 38] };
  const STATUS_TEXT = { ok: 'Lower risk', check: 'Check first', assess: 'Assess first', stop: 'Inspect now' };
  const $ = id => document.getElementById(id);
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const state = { meta: null, city: 'amsterdam', maps: {}, selected: -1, fileRows: null };
  const mapC = $('map'), ovC = $('overlay');

  async function api(url, opts) {
    const res = await fetch(url, opts);
    const data = await res.json().catch(() => ({ error: 'The server sent an unreadable reply.' }));
    if (!res.ok) throw new Error(data.error || `Request failed (${res.status}).`);
    return data;
  }

  // ── Setup ──────────────────────────────────────────────────
  async function init() {
    state.meta = await api('/api/meta');
    const m = state.meta;
    $('citySeg').innerHTML = Object.entries(m.cities).map(([k, c]) =>
      `<button type="button" data-city="${k}" aria-pressed="${k === state.city}">${esc(c.name)}</button>`).join('');
    $('citySeg').querySelectorAll('button').forEach(b => b.addEventListener('click', () => setCity(b.dataset.city)));
    $('material').innerHTML = Object.entries(m.materials).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('');
    $('use').innerHTML = Object.entries(m.uses).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('');
    $('issues').innerHTML = Object.entries(m.issues).map(([k, v]) =>
      `<label><input type="checkbox" name="issue" value="${k}">${esc(v)}</label>`).join('');
    $('fileCity').innerHTML = Object.entries(m.cities).map(([k, c]) =>
      `<option value="${k}">${esc(c.name)}${k === 'amsterdam' ? ' (adapted model)' : ' (training city)'}</option>`).join('');
    bindTabs();
    $('detailsForm').addEventListener('submit', onAssess);
    $('fileForm').addEventListener('submit', onFile);
    $('fileCity').addEventListener('change', updateExampleLink);
    ovC.addEventListener('click', onMapClick);
    let rt; window.addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(() => { sizeCanvases(); drawOverlay(); }, 120); });
    await setCity(state.city);
  }

  async function setCity(city) {
    state.city = city; state.selected = -1;
    $('citySeg').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.city === city)));
    const c = state.meta.cities[city];
    $('hazards').innerHTML = Object.entries(state.meta.hazards).map(([k, v]) =>
      `<label><input type="checkbox" name="hazard" value="${k}" ${c.default_hazards.includes(k) ? 'checked' : ''}>${esc(v)}</label>`).join('');
    $('hazardHint').textContent = `Pre-selected for ${c.name}. Untick any that don't apply at this site.`;
    $('mapLegend').innerHTML = [1, 2, 3, 4].map(k =>
      `<span><i class="sw" style="background:${CLASS_HEX[k]}"></i>${esc(c.labels[k])}</span>`).join('');
    $('mapNote').textContent = city === 'madrid'
      ? 'Colours show the predicted construction period. Madrid pixels were used to train the model, so these predictions look better than they would for a new city.'
      : `Colours show the predicted construction period. ${state.meta.amsterdam_labels_per_class * 4} of these pixels were used to adapt the model to Amsterdam.`;
    $('fileCity').value = city; updateExampleLink();
    $('selected').textContent = 'No building selected yet. Click a pixel on the map.';
    $('assessBtn').disabled = true;
    $('results').hidden = true;
    await loadMap(city);
  }

  function bindTabs() {
    const tabs = [['tabMap', 'panelMap'], ['tabFile', 'panelFile']];
    tabs.forEach(([t, p]) => $(t).addEventListener('click', () => {
      tabs.forEach(([t2, p2]) => { $(t2).setAttribute('aria-selected', String(t2 === t)); $(p2).hidden = p2 !== p; });
      if (t === 'tabMap') { sizeCanvases(); drawOverlay(); }
    }));
  }

  // ── Map ────────────────────────────────────────────────────
  async function loadMap(city) {
    $('plateMsg').hidden = false; $('plateMsg').textContent = 'Loading map…'; mapC.hidden = ovC.hidden = true;
    try {
      if (!state.maps[city]) {
        const d = await api(`/api/map/${city}`);
        d.grid = new Int32Array(d.w * d.h).fill(-1);
        for (let i = 0; i < d.pred.length; i++) d.grid[(d.h - 1 - d.gy[i]) * d.w + d.gx[i]] = i;
        state.maps[city] = d;
      }
    } catch (e) { $('plateMsg').textContent = `The map could not load: ${e.message}`; return; }
    if (state.city !== city) return;
    const d = state.maps[city];
    mapC.width = d.w; mapC.height = d.h;
    const ctx = mapC.getContext('2d'), img = ctx.createImageData(d.w, d.h);
    for (let i = 0; i < d.pred.length; i++) {
      const o = ((d.h - 1 - d.gy[i]) * d.w + d.gx[i]) * 4, c = CLASS_RGB[d.pred[i]];
      img.data[o] = c[0]; img.data[o + 1] = c[1]; img.data[o + 2] = c[2]; img.data[o + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
    $('plateMsg').hidden = true; mapC.hidden = ovC.hidden = false;
    sizeCanvases(); drawOverlay();
  }

  function sizeCanvases() {
    const d = state.maps[state.city]; if (!d || mapC.hidden) return;
    for (const c of [mapC, ovC]) c.style.width = c.style.height = '1px';   // measure the plate without the canvas stretching it
    const plate = $('plate'), maxW = plate.clientWidth - 28, maxH = Math.max(320, window.innerHeight * 0.7);
    const s = Math.min(maxW / d.w, maxH / d.h), w = Math.round(d.w * s), h = Math.round(d.h * s);
    for (const c of [mapC, ovC]) { c.style.width = w + 'px'; c.style.height = h + 'px'; }
    const dpr = window.devicePixelRatio || 1;
    ovC.width = Math.round(w * dpr); ovC.height = Math.round(h * dpr);
    const r = mapC.getBoundingClientRect(), pr = plate.getBoundingClientRect();
    ovC.style.left = (r.left - pr.left) + 'px'; ovC.style.top = (r.top - pr.top) + 'px';
  }

  function drawOverlay() {
    const d = state.maps[state.city], ctx = ovC.getContext('2d');
    ctx.clearRect(0, 0, ovC.width, ovC.height);
    if (!d || state.selected < 0) return;
    const dpr = window.devicePixelRatio || 1, i = state.selected;
    const cx = (d.gx[i] + 0.5) * ovC.width / d.w, cy = (d.h - 1 - d.gy[i] + 0.5) * ovC.height / d.h;
    ctx.lineWidth = 2.5 * dpr; ctx.strokeStyle = '#FFFFFF';
    ctx.beginPath(); ctx.arc(cx, cy, 9 * dpr, 0, Math.PI * 2); ctx.stroke();
    ctx.lineWidth = 1 * dpr; ctx.strokeStyle = '#0B1218';
    ctx.beginPath(); ctx.arc(cx, cy, 11 * dpr, 0, Math.PI * 2); ctx.stroke();
  }

  function onMapClick(e) {
    const d = state.maps[state.city], r = ovC.getBoundingClientRect();
    const gx = Math.floor((e.clientX - r.left) / r.width * d.w), gy = Math.floor((e.clientY - r.top) / r.height * d.h);
    let best = -1, bd = Infinity;
    for (let dy = -6; dy <= 6; dy++) for (let dx = -6; dx <= 6; dx++) {
      const x = gx + dx, y = gy + dy;
      if (x < 0 || y < 0 || x >= d.w || y >= d.h) continue;
      const i = d.grid[y * d.w + x];
      if (i >= 0 && dx * dx + dy * dy < bd) { bd = dx * dx + dy * dy; best = i; }
    }
    if (best < 0) { $('selected').textContent = 'No building there. Click on a coloured pixel.'; return; }
    state.selected = best; drawOverlay();
    const label = state.meta.cities[state.city].labels[d.pred[best]];
    $('selected').innerHTML = `Selected <strong>pixel ${best.toLocaleString()}</strong>. Predicted period on the map: <strong>${esc(label)}</strong>. Add what you know, then assess it.`;
    $('assessBtn').disabled = false;
  }

  // ── Assessment ─────────────────────────────────────────────
  async function onAssess(e) {
    e.preventDefault();
    $('assessError').hidden = true;
    const btn = $('assessBtn'); btn.disabled = true; btn.textContent = 'Assessing…';
    const body = {
      city: state.city, pixel: state.selected,
      building: {
        material: $('material').value, use: $('use').value,
        hazards: [...document.querySelectorAll('input[name="hazard"]:checked')].map(i => i.value),
        issues: [...document.querySelectorAll('input[name="issue"]:checked')].map(i => i.value),
      },
    };
    try {
      const r = await api('/api/assess', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      renderResults(r, body.building.use);
    } catch (err) {
      $('assessError').textContent = err.message; $('assessError').hidden = false;
    } finally { btn.disabled = state.selected < 0; btn.textContent = 'Assess this building'; }
  }

  function renderResults(r, use) {
    const p = r.prediction, s = r.screening, era = r.era_profile, city = state.meta.cities[r.city];
    const conf = { high: 'high', medium: 'medium', low: 'low' }[p.confidence];
    let sub = `Confidence: ${conf}.`;
    if (p.recorded) sub += ` Recorded period: ${esc(p.recorded.label)} (${p.recorded.match ? 'the prediction matches' : 'the prediction differs'}).`;
    const fairness = p.labelled
      ? '<p class="fine">This pixel was one of the labelled pixels used to adapt the model, so this prediction is not an independent test.</p>'
      : (r.city === 'madrid' ? '<p class="fine">Madrid pixels were used to train the model, so this prediction is not an independent test.</p>' : '');
    const bars = p.probabilities.map(q => `
      <div class="bar-row"><span>${esc(q.label)}</span>
        <div class="bar-track" role="img" aria-label="${esc(q.label)}: ${Math.round(q.p * 100)} percent">
          <div class="bar-fill" style="width:${(q.p * 100).toFixed(1)}%;background:${CLASS_HEX[q.era]}"></div></div>
        <span class="bar-val">${Math.round(q.p * 100)}%</span></div>`).join('');
    const factors = s.factors.map(f => `<li><span class="pts">+${f.points}</span><span>${esc(f.reason)}</span></li>`).join('');
    const notes = s.notes.length ? `<div class="notes">${s.notes.map(n => `<p>${esc(n)}</p>`).join('')}</div>` : '';
    const hazards = s.hazards.length
      ? s.hazards.map(h => `<div class="hazard"><strong>${esc(h.label)}</strong>${h.points ? ` <span class="pts">+${h.points}</span>` : ''}
          <p class="ctx">${esc(h.context)}</p><p>${esc(h.note)}.</p></div>`).join('')
      : '<p class="fine">No hazards selected. Tick the hazards that apply at this location for a fuller screening.</p>';
    const acts = s.activities.map(a => `<tr${a.key === use ? ' aria-current="true" style="font-weight:640"' : ''}>
        <td>${esc(a.label)}${a.key === use ? ' (selected)' : ''}</td>
        <td><span class="status st-${a.status}">${STATUS_TEXT[a.status]}</span></td><td>${esc(a.text)}</td></tr>`).join('');

    const box = $('results');
    box.innerHTML = `
      <div class="res-head"><h2 class="section-title">Assessment</h2>
        <p>${esc(city.name)}, pixel ${state.selected.toLocaleString()}</p></div>
      <div class="res-grid">
        <div class="res-block"><h3>Predicted construction period</h3>
          <div class="period" style="color:${CLASS_HEX[p.era]}">${esc(p.label)}</div>
          <p class="period-sub">${sub}</p><div class="bars">${bars}</div>${fairness}</div>
        <div class="res-block"><h3>Inspection priority</h3>
          <div class="level"><span class="level-name lv-${s.level}">${s.level}</span><span class="level-score">score ${s.score}</span></div>
          <p>${esc(s.meaning)}</p><ul class="factors">${factors}</ul>${notes}</div>
        <div class="res-block"><h3>Typical construction for this period</h3>
          <dl class="profile"><dt>Materials</dt><dd>${esc(era.materials)}</dd><dt>Structure</dt><dd>${esc(era.structure)}</dd>
          <dt>Building rules</dt><dd>${esc(era.codes)}</dd></dl>
          <p style="font-weight:620;margin-bottom:6px">Watch for</p><ul class="watch">${era.watch.map(w => `<li>${esc(w)}</li>`).join('')}</ul></div>
        <div class="res-block"><h3>Local hazards</h3>${hazards}</div>
        <div class="res-block full"><h3>What the building can be used for</h3>
          <div class="table-wrap"><table class="activities"><thead><tr><th>Use</th><th>Status</th><th>Guidance</th></tr></thead>
          <tbody>${acts}</tbody></table></div></div>
      </div>
      <p class="disclaimer">This is a screening estimate from satellite data and rules of thumb. It does not replace a structural
        survey by a qualified engineer and cannot certify that a building is safe. Confirm the construction year and material
        from municipal records or an on-site visit.</p>`;
    box.hidden = false;
    box.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
  }

  // ── File upload ────────────────────────────────────────────
  function updateExampleLink() { $('exampleLink').href = `/api/example-file?city=${$('fileCity').value}`; }

  async function onFile(e) {
    e.preventDefault();
    $('fileError').hidden = true; $('fileResults').innerHTML = '';
    const fd = new FormData($('fileForm'));
    try {
      const r = await api('/api/predict-file', { method: 'POST', body: fd });
      state.fileRows = r;
      const labels = state.meta.cities[r.city].labels;
      const hasIds = r.rows.some(x => x.px_key !== undefined);
      const head = `<tr><th>Row</th>${hasIds ? '<th>px_key</th><th>py_key</th>' : ''}<th>Predicted period</th><th>Confidence</th>${[1, 2, 3, 4].map(k => `<th>${esc(labels[k])}</th>`).join('')}</tr>`;
      const body = r.rows.map(x => `<tr><td>${x.row}</td>${hasIds ? `<td>${esc(x.px_key ?? '')}</td><td>${esc(x.py_key ?? '')}</td>` : ''}
        <td><i class="sw" style="background:${CLASS_HEX[x.era]};margin-right:6px"></i>${esc(x.label)}${x.valid ? '' : ' (check this row: some values were not numbers)'}</td>
        <td>${x.confidence}</td>${x.probabilities.map(v => `<td>${Math.round(v * 100)}%</td>`).join('')}</tr>`).join('');
      $('fileResults').innerHTML = `
        <div class="row-actions" style="margin-top:16px"><p><strong>${r.n.toLocaleString()} pixels predicted</strong> with the ${esc(state.meta.cities[r.city].name)} model.
          ${r.invalid ? `${r.invalid} rows had non-numeric values.` : ''}</p>
          <button type="button" class="btn" id="downloadBtn">Download results (CSV)</button></div>
        <div class="table-wrap"><table><thead>${head}</thead><tbody>${body}</tbody></table></div>`;
      $('downloadBtn').addEventListener('click', downloadResults);
    } catch (err) { $('fileError').textContent = err.message; $('fileError').hidden = false; }
  }

  function downloadResults() {
    const r = state.fileRows, labels = state.meta.cities[r.city].labels;
    const cols = ['row', 'px_key', 'py_key', 'predicted_period', 'confidence', ...[1, 2, 3, 4].map(k => `p_${labels[k]}`)];
    const lines = [cols.join(',')].concat(r.rows.map(x => [x.row, x.px_key ?? '', x.py_key ?? '', `"${x.label}"`, x.confidence, ...x.probabilities].join(',')));
    const url = URL.createObjectURL(new Blob([lines.join('\n')], { type: 'text/csv' }));
    const a = document.createElement('a'); a.href = url; a.download = `predictions_${r.city}.csv`; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  init().catch(e => { $('plateMsg').textContent = `The app could not start: ${e.message}`; });
})();

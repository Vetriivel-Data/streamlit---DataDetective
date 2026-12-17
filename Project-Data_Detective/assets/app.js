(() => {
"use strict";
const $ = (s, r = document) => r.querySelector(s);
const esc = v => String(v).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const icons = () => window.lucide && lucide.createIcons();
const fmt = n => Number(n).toLocaleString();
const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;

/* ---------- Background: faint connected nodes ---------- */
(function bg() {
  const cv = $("#bg"), ctx = cv.getContext("2d");
  let w, h, pts = [], raf, dpr = Math.min(devicePixelRatio || 1, 2);
  const size = () => {
    w = innerWidth; h = innerHeight;
    cv.width = w * dpr; cv.height = h * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const n = Math.min(60, Math.floor(w * h / 26000));
    pts = Array.from({length: n}, () => ({x: Math.random() * w, y: Math.random() * h, vx: (Math.random() - .5) * .25, vy: (Math.random() - .5) * .25}));
  };
  const draw = () => {
    ctx.clearRect(0, 0, w, h);
    ctx.strokeStyle = "rgba(20,33,61,.045)"; ctx.lineWidth = 1;
    for (let x = 0; x < w; x += 64) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke(); }
    for (let y = 0; y < h; y += 64) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke(); }
    for (const p of pts) {
      if (!reduce) { p.x += p.vx; p.y += p.vy; if (p.x < 0 || p.x > w) p.vx *= -1; if (p.y < 0 || p.y > h) p.vy *= -1; }
    }
    for (let i = 0; i < pts.length; i++) {
      for (let j = i + 1; j < pts.length; j++) {
        const d = Math.hypot(pts[i].x - pts[j].x, pts[i].y - pts[j].y);
        if (d < 130) { ctx.strokeStyle = `rgba(15,118,110,${.16 * (1 - d / 130)})`; ctx.beginPath(); ctx.moveTo(pts[i].x, pts[i].y); ctx.lineTo(pts[j].x, pts[j].y); ctx.stroke(); }
      }
      ctx.fillStyle = "rgba(15,118,110,.28)"; ctx.beginPath(); ctx.arc(pts[i].x, pts[i].y, 2, 0, 6.283); ctx.fill();
    }
    if (!reduce) raf = requestAnimationFrame(draw);
  };
  size(); draw();
  addEventListener("resize", () => { cancelAnimationFrame(raf); size(); draw(); });
  document.addEventListener("visibilitychange", () => {
    if (reduce) return;
    document.hidden ? cancelAnimationFrame(raf) : draw();
  });
})();

/* ---------- Scroll reveal ---------- */
const io = new IntersectionObserver(es => es.forEach(e => {
  if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); }
}), {threshold: .12});
document.querySelectorAll(".reveal").forEach((el, i) => { el.style.transitionDelay = (i % 3) * 70 + "ms"; io.observe(el); });

/* ---------- CSV parsing and analysis ---------- */
function parseCSV(text) {
  text = text.replace(/^\uFEFF/, "");
  const rows = []; let row = [], f = "", q = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) { if (c === '"') { if (text[i + 1] === '"') { f += '"'; i++; } else q = false; } else f += c; }
    else if (c === '"') q = true;
    else if (c === ",") { row.push(f); f = ""; }
    else if (c === "\n" || c === "\r") { if (c === "\r" && text[i + 1] === "\n") i++; row.push(f); rows.push(row); row = []; f = ""; }
    else f += c;
  }
  if (f !== "" || row.length) { row.push(f); rows.push(row); }
  return rows.filter(r => r.some(v => v.trim() !== ""));
}
const missing = v => v == null || String(v).trim() === "";
const quantile = (s, p) => { const i = (s.length - 1) * p, lo = Math.floor(i); return s[lo] + (s[Math.ceil(i)] - s[lo]) * (i - lo); };

function analyse(header, data) {
  const cols = header.map((name, c) => {
    const vals = data.map(r => r[c]).filter(v => !missing(v));
    const numeric = vals.length > 0 && vals.every(v => Number.isFinite(Number(v)));
    const o = {name: name || `Column ${c + 1}`, idx: c, numeric, miss: data.length - vals.length, nums: [], out: 0, lo: 0, hi: 0};
    if (numeric) {
      o.nums = vals.map(Number).sort((a, b) => a - b);
      const q1 = quantile(o.nums, .25), q3 = quantile(o.nums, .75), iqr = q3 - q1;
      o.lo = q1 - 1.5 * iqr; o.hi = q3 + 1.5 * iqr;
      o.out = iqr === 0 ? 0 : o.nums.filter(x => x < o.lo || x > o.hi).length;
    }
    return o;
  });
  const seen = new Set(); let dup = 0;
  data.forEach(r => { const k = JSON.stringify(r); seen.has(k) ? dup++ : seen.add(k); });
  const cells = data.length * header.length, miss = cols.reduce((s, c) => s + c.miss, 0);
  const score = Math.max(0, 100 - (cells ? miss / cells * 100 : 0) * .7 - (data.length ? dup / data.length * 100 : 0) * .3);
  return {cols, dup, miss, cells, score: Math.round(score * 100) / 100};
}
const grade = s => s >= 90 ? ["tag-ok", "Excellent"] : s >= 75 ? ["tag-ok", "Good"] : s >= 50 ? ["tag-warn", "Needs attention"] : ["tag-bad", "Poor"];

const toCSV = (h, d) => [h, ...d].map(r => r.map(v => /[",\n\r]/.test(v) ? `"${String(v).replace(/"/g, '""')}"` : v).join(",")).join("\r\n");

function clean(header, data, a, o) {
  let out = data.map(r => header.map((_, i) => r[i] ?? ""));
  if (o.dedupe) { const s = new Set(); out = out.filter(r => { const k = JSON.stringify(r); return s.has(k) ? false : (s.add(k), true); }); }
  a.cols.forEach(c => {
    if (c.numeric && o.median) {
      const m = quantile(c.nums, .5);
      out.forEach(r => { if (missing(r[c.idx])) r[c.idx] = String(m); });
    } else if (!c.numeric && o.mode) {
      const n = {}; out.forEach(r => { if (!missing(r[c.idx])) n[r[c.idx]] = (n[r[c.idx]] || 0) + 1; });
      const best = Object.keys(n).sort((x, y) => n[y] - n[x])[0];
      if (best !== undefined) out.forEach(r => { if (missing(r[c.idx])) r[c.idx] = best; });
    }
  });
  return out;
}

/* ---------- UI ---------- */
let state = null, tab = "overview", opts = {dedupe: true, median: false, mode: false}, histCol = 0;

const bars = items => `<div class="bars">${items.map(([n, v, p]) =>
  `<div class="bar"><span title="${esc(n)}">${esc(n)}</span><div class="t"><i style="width:${p}%"></i></div><em>${v}</em></div>`).join("")}</div>`;
const table = (h, rows) => `<div class="tbl"><table><thead><tr>${h.map(x => `<th>${esc(x)}</th>`).join("")}</tr></thead><tbody>${
  rows.map(r => `<tr>${h.map((_, i) => `<td title="${esc(r[i] ?? "")}">${missing(r[i]) ? "—" : esc(r[i])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;

function render() {
  const {header, data, a} = state, p = $("#panel");
  if (tab === "overview") {
    p.innerHTML = `<h4>Preview (first 10 rows)</h4>${table(header, data.slice(0, 10))}<h4>Columns</h4>` +
      table(["Column", "Type", "Missing", "Outliers"], a.cols.map(c => [c.name, c.numeric ? "Number" : "Text", c.miss, c.numeric ? c.out : "—"]));
  } else if (tab === "quality") {
    const m = a.cols.filter(c => c.miss);
    p.innerHTML = `<h4>Missing values by column</h4>` + (m.length ? bars(m.map(c => [c.name, `${fmt(c.miss)} (${(c.miss / data.length * 100).toFixed(1)}%)`, c.miss / data.length * 100])) : `<p class="note">No missing values found.</p>`) +
      `<h4>Duplicate rows</h4><p>${a.dup ? `${fmt(a.dup)} rows repeat an earlier row exactly.` : "No duplicate rows found."}</p>`;
  } else if (tab === "anomalies") {
    const nc = a.cols.filter(c => c.numeric);
    if (!nc.length) { p.innerHTML = `<p class="note">This file has no numeric columns to check.</p>`; return; }
    histCol = Math.min(histCol, nc.length - 1);
    const c = nc[histCol], mn = c.nums[0], mx = c.nums[c.nums.length - 1], B = 14, bins = Array(B).fill(0);
    c.nums.forEach(x => bins[mx === mn ? 0 : Math.min(B - 1, Math.floor((x - mn) / (mx - mn) * B))]++);
    const top = Math.max(...bins);
    p.innerHTML = `<h4>Outliers by column</h4>${bars(nc.map(x => [x.name, fmt(x.out), x.out / Math.max(1, ...nc.map(y => y.out)) * 100]))}
      <h4>Distribution</h4><label>Column <select id="hc">${nc.map((x, i) => `<option value="${i}"${i === histCol ? " selected" : ""}>${esc(x.name)}</option>`).join("")}</select></label>
      <div class="hist" role="img" aria-label="Histogram of ${esc(c.name)}">${bins.map(b => `<i style="height:${b / top * 100}%" title="${b} values"></i>`).join("")}</div>
      <p class="note">Range ${+mn.toPrecision(5)} to ${+mx.toPrecision(5)}. Values outside ${+c.lo.toPrecision(5)} to ${+c.hi.toPrecision(5)} count as outliers. They are unusual, not necessarily wrong.</p>`;
    $("#hc").onchange = e => { histCol = +e.target.value; render(); };
  } else {
    const out = clean(header, data, a, opts), left = out.reduce((s, r) => s + r.filter(missing).length, 0);
    p.innerHTML = `<div class="opts">
      <label><input type="checkbox" id="o1"${opts.dedupe ? " checked" : ""}>Remove duplicate rows</label>
      <label><input type="checkbox" id="o2"${opts.median ? " checked" : ""}>Fill numbers with the median</label>
      <label><input type="checkbox" id="o3"${opts.mode ? " checked" : ""}>Fill text with the most common value</label></div>
      <div class="stats"><div class="stat"><b>${fmt(data.length)}</b><span>Original rows</span></div><div class="stat"><b>${fmt(out.length)}</b><span>Cleaned rows</span></div><div class="stat"><b>${fmt(left)}</b><span>Missing cells left</span></div></div>
      <button class="btn" id="dl"><i data-lucide="download"></i>Download cleaned CSV</button><p class="note">Your original file is not changed.</p>`;
    ["o1:dedupe", "o2:median", "o3:mode"].forEach(s => { const [id, k] = s.split(":"); $("#" + id).onchange = e => { opts[k] = e.target.checked; render(); }; });
    $("#dl").onclick = () => {
      const url = URL.createObjectURL(new Blob(["\uFEFF" + toCSV(header, out)], {type: "text/csv"}));
      const l = Object.assign(document.createElement("a"), {href: url, download: "cleaned_dataset.csv"});
      document.body.append(l); l.click(); l.remove(); URL.revokeObjectURL(url);
    };
  }
  icons();
}

function load(file) {
  const hint = $("#drop-hint"), res = $("#result");
  document.querySelectorAll(".err").forEach(e => e.remove());
  const fail = m => { res.hidden = true; $("#drop").insertAdjacentHTML("afterend", `<div class="err" role="alert">${esc(m)}</div>`); };
  if (!file) return;
  if (file.size > 25e6) return fail("This file is over 25 MB. Try a smaller sample of it.");
  const r = new FileReader();
  r.onerror = () => fail("The file could not be read. Check that it is a valid CSV and try again.");
  r.onload = () => {
    const rows = parseCSV(String(r.result));
    if (rows.length < 2) return fail("No data found. The CSV needs a header row and at least one data row.");
    const header = rows[0].map((h, i) => h.trim() || `Column ${i + 1}`), data = rows.slice(1);
    const a = analyse(header, data), [cls, label] = grade(a.score);
    state = {header, data, a}; tab = "overview"; histCol = 0;
    $("#drop-title").textContent = file.name;
    hint.textContent = "Drop another file to replace it.";
    $("#stats").innerHTML = [["rows", "Rows", fmt(data.length)], ["columns", "Columns", fmt(header.length)], ["circle-dashed", "Missing cells", fmt(a.miss)], ["copy", "Duplicate rows", fmt(a.dup)]]
      .map(([i, l, v]) => `<div class="stat"><b>${v}</b><span><i data-lucide="${i}"></i>${l}</span></div>`).join("") +
      `<div class="stat"><b>${a.score}</b><span><i data-lucide="shield-check"></i>Quality <em class="tag ${cls}" style="margin-left:.3rem;font-style:normal">${label}</em></span></div>`;
    document.querySelectorAll(".tabs button").forEach(b => b.setAttribute("aria-selected", b.dataset.tab === "overview"));
    res.hidden = false; render();
  };
  r.readAsText(file);
}

document.querySelectorAll(".tabs button").forEach(b => b.onclick = () => {
  tab = b.dataset.tab;
  document.querySelectorAll(".tabs button").forEach(x => x.setAttribute("aria-selected", x === b));
  render();
});
const drop = $("#drop");
$("#file").onchange = e => load(e.target.files[0]);
["dragenter", "dragover"].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave", "drop"].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.remove("over"); }));
drop.addEventListener("drop", e => load(e.dataTransfer.files[0]));
icons();
})();

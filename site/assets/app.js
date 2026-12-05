// Utilitários compartilhados: tema, navegação, ponte com o worker Python, gráficos.
(function () {
  const root = document.documentElement;
  try { const t = localStorage.getItem("maestro-theme"); if (t) root.dataset.theme = t; } catch (e) {}
  document.addEventListener("click", (e) => {
    const b = e.target.closest(".theme-btn"); if (!b) return;
    const dark = root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
    root.dataset.theme = dark ? "light" : "dark";
    try { localStorage.setItem("maestro-theme", root.dataset.theme); } catch (e) {}
  });
  const page = location.pathname.split("/").pop() || "index.html";
  document.querySelectorAll("nav.main a").forEach(a => { if (a.getAttribute("href") === page) a.setAttribute("aria-current", "page"); });
})();

const Maestro = (() => {
  let worker = null, seq = 0; const pending = new Map();
  function ensure() {
    if (worker) return;
    worker = new Worker("assets/worker.js");
    worker.onmessage = (e) => { const p = pending.get(e.data.id); if (!p) return; pending.delete(e.data.id); e.data.ok ? p.res(e.data) : p.rej(new Error(e.data.error)); };
    worker.onerror = (e) => { for (const p of pending.values()) p.rej(new Error(e.message || "falha no worker")); pending.clear(); };
  }
  function send(fn, args) { ensure(); const id = ++seq; return new Promise((res, rej) => { pending.set(id, { res, rej }); worker.postMessage({ id, fn, args }); }); }
  return { boot: () => send("__boot__"), call: async (fn, args) => { const r = await send(fn, args); return Object.assign(r.result, { _ms: r.ms }); } };
})();

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (x, d = 3) => (x === null || x === undefined || Number.isNaN(x)) ? "—" : Number(x).toFixed(d);
const COLORS = ["var(--s1)", "var(--s2)", "var(--s3)", "var(--s4)", "var(--s5)", "var(--s6)"];

function lineChart(series, { height = 220, yMin = 0, yMax = 1, xLabel = "", marks = [] } = {}) {
  const W = 720, H = height, L = 40, R = 10, T = 10, B = 28;
  const n = Math.max(...series.map(s => s.values.length), 1);
  const x = i => L + (W - L - R) * i / Math.max(1, n - 1), y = v => T + (H - T - B) * (1 - (v - yMin) / (yMax - yMin));
  let g = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img">`;
  for (let k = 0; k <= 4; k++) { const v = yMin + (yMax - yMin) * k / 4; g += `<line class="axis" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${v.toFixed(2)}</text>`; }
  for (const m of marks) g += `<line x1="${x(m.at)}" x2="${x(m.at)}" y1="${T}" y2="${H - B}" stroke="var(--bad)" stroke-dasharray="4 3"/><text x="${x(m.at) + 4}" y="${T + 10}">${esc(m.label)}</text>`;
  series.forEach((s, i) => { const pts = s.values.map((v, j) => `${x(j).toFixed(1)},${y(v).toFixed(1)}`).join(" "); g += `<polyline fill="none" stroke="${s.color || COLORS[i % 6]}" stroke-width="2" points="${pts}"/>`; });
  g += `<text x="${(L + W) / 2}" y="${H - 6}" text-anchor="middle">${esc(xLabel)}</text></svg>`;
  return g;
}

function barChart(rows, { height = 240, min = null, max = null } = {}) {
  const W = 720, H = height, L = 170, R = 60, T = 6, rowH = (H - T) / rows.length;
  const lo = min ?? Math.min(0, ...rows.map(r => r.value - (r.ci || 0))), hi = max ?? Math.max(...rows.map(r => r.value + (r.ci || 0)));
  const x = v => L + (W - L - R) * (v - lo) / ((hi - lo) || 1);
  let g = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img">`;
  rows.forEach((r, i) => {
    const yy = T + i * rowH, h = rowH * 0.6, x0 = x(Math.max(lo, 0)), x1 = x(r.value);
    g += `<text x="${L - 8}" y="${yy + h * 0.8}" text-anchor="end">${esc(r.label)}</text>`;
    g += `<rect x="${Math.min(x0, x1)}" y="${yy}" width="${Math.abs(x1 - x0)}" height="${h}" rx="3" fill="${r.color || COLORS[i % 6]}"/>`;
    if (r.ci) g += `<line x1="${x(r.value - r.ci)}" x2="${x(r.value + r.ci)}" y1="${yy + h / 2}" y2="${yy + h / 2}" stroke="var(--text)" stroke-width="1.5"/>`;
    g += `<text x="${Math.max(x1, x(r.value + (r.ci || 0))) + 6}" y="${yy + h * 0.8}">${fmt(r.value)}</text>`;
  });
  return g + "</svg>";
}

function table(cols, rows) {
  return `<div class="table-wrap"><table><thead><tr>${cols.map(c => `<th class="${c.num ? "num" : ""}">${esc(c.label)}</th>`).join("")}</tr></thead><tbody>` +
    rows.map(r => `<tr>${cols.map(c => `<td class="${c.num ? "num" : ""}">${c.html ? c.html(r) : esc(c.get ? c.get(r) : r[c.key])}</td>`).join("")}</tr>`).join("") + "</tbody></table></div>";
}

// Renderizador Markdown mínimo (conteúdo próprio do repositório; HTML é escapado).
function markdown(src) {
  const inline = s => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, "$1<em>$2</em>")
    .replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (m, t, u) => { const href = /^(https?:|#|\.|[A-Za-z_\/-])/.test(u) && !/^[a-z][a-z0-9+.-]*:/i.test(u.replace(/^https?:/i, "")) ? u : "#"; /* só http(s) ou relativo: bloqueia javascript:, data:, vbscript: */ return `<a href="${href}">${t}</a>`; });
  const lines = src.replace(/\r/g, "").split("\n"); let out = "", i = 0;
  while (i < lines.length) {
    let l = lines[i];
    if (/^```/.test(l)) { const buf = []; i++; while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++]); i++; out += `<pre><code>${esc(buf.join("\n"))}</code></pre>`; continue; }
    const h = l.match(/^(#{1,4})\s+(.*)/); if (h) { const lv = h[1].length; out += `<h${lv}>${inline(h[2])}</h${lv}>`; i++; continue; }
    if (/^\|/.test(l)) { const rows = []; while (i < lines.length && /^\|/.test(lines[i])) rows.push(lines[i++]); const cells = r => r.replace(/^\||\|$/g, "").split("|").map(c => c.trim());
      const body = rows.filter((r, k) => !(k === 1 && /^\|?\s*:?-/.test(r))); out += "<table><thead><tr>" + cells(body[0]).map(c => `<th>${inline(c)}</th>`).join("") + "</tr></thead><tbody>" + body.slice(1).map(r => "<tr>" + cells(r).map(c => `<td>${inline(c)}</td>`).join("") + "</tr>").join("") + "</tbody></table>"; continue; }
    if (/^\s*([-*]|\d+\.)\s+/.test(l)) { const ord = /^\s*\d+\./.test(l); const items = []; while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) { let it = lines[i++].replace(/^\s*([-*]|\d+\.)\s+/, ""); while (i < lines.length && /^\s{2,}\S/.test(lines[i]) && !/^\s*([-*]|\d+\.)\s+/.test(lines[i])) it += " " + lines[i++].trim(); items.push(it.replace(/^\[( |x)\]\s*/, (m, c) => c === "x" ? "☑ " : "☐ ")); }
      out += (ord ? "<ol>" : "<ul>") + items.map(t => `<li>${inline(t)}</li>`).join("") + (ord ? "</ol>" : "</ul>"); continue; }
    if (/^>\s?/.test(l)) { const buf = []; while (i < lines.length && /^>\s?/.test(lines[i])) buf.push(lines[i++].replace(/^>\s?/, "")); out += `<blockquote>${inline(buf.join(" "))}</blockquote>`; continue; }
    if (/^---+\s*$/.test(l)) { out += "<hr>"; i++; continue; }
    if (!l.trim()) { i++; continue; }
    const buf = []; while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|```|\||>|\s*([-*]|\d+\.)\s)/.test(lines[i])) buf.push(lines[i++]);
    if (!buf.length) buf.push(lines[i++]);
    out += `<p>${inline(buf.join(" "))}</p>`;
  }
  return out;
}

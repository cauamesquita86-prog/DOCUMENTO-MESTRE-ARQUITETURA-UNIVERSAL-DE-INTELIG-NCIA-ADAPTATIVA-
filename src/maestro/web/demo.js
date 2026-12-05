"use strict";
// Página do potencial cliente. Não decide nada: o servidor controla tempo, rotas e teto de operações.
const $ = (s) => document.querySelector(s);
const el = (t, p = {}, ...k) => { const n = Object.assign(document.createElement(t), p); n.append(...k.filter((x) => x != null)); return n; };
const LABEL = { fato: "FATO", "declaração": "DECLARAÇÃO", "inferência": "INFERÊNCIA", "hipótese": "HIPÓTESE",
  simulado: "SIMULADO", estimado: "ESTIMADO", medido: "MEDIDO", desconhecido: "DESCONHECIDO" };
let ends = 0, project = null, timer = null;

async function api(path, body) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json", "X-Maestro-Request": "1" },
    body: JSON.stringify(body) };
  const r = await fetch(path, { credentials: "same-origin", ...opt });
  const d = await r.json().catch(() => ({ ok: false, error: "resposta inválida" }));
  if (d.trial_ended) showEnd(d.conversion);
  return d;
}
const item = (i) => el("li", {}, el("b", { textContent: `[${LABEL[i.status] || i.status}] ` }), `${i.kind}: ${i.text}`,
  i.source ? el("span", { className: "muted", textContent: ` — fonte: ${i.source}` }) : null);

function showDemo(d) {
  $("#dredeem").hidden = true; $("#dbody").hidden = false;
  $("#dtitle").textContent = d.title; $("#dorg").textContent = d.organization;
  $("#dsummary").textContent = d.summary; $("#dnotice").textContent = d.notice;
  $("#ditems").replaceChildren(el("ul", {}, ...d.items.map(item)));
  ends = Date.now() + d.remaining_s * 1000;
  clearInterval(timer); timer = setInterval(tick, 1000); tick();
}
function tick() {
  const s = Math.max(0, Math.round((ends - Date.now()) / 1000));
  $("#dclock").textContent = `Tempo restante: ${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  if (s === 0) { clearInterval(timer); api("/api/trial/demo"); }
}
function showEnd(c) {
  clearInterval(timer); $("#dbody").hidden = true; $("#dredeem").hidden = true; $("#dend").hidden = false;
  $("#dclock").textContent = "";
  if (!c) { $("#dconv").textContent = "Demonstração encerrada."; return; }
  $("#dconv").replaceChildren(
    el("p", { textContent: `${c.title} — ${c.organization}` }),
    el("h3", { textContent: "O que foi demonstrado" }), el("ul", {}, ...c.demonstrated.map(item)),
    el("h3", { textContent: "Benefícios medidos" }),
    c.benefits_measured.length ? el("ul", {}, ...c.benefits_measured.map(item)) : el("p", { textContent: "Nenhum benefício medido ainda." }),
    c.benefits_not_yet_measured.length ? el("div", {}, el("h3", { textContent: "Benefícios esperados (ainda não medidos)" }),
      el("ul", {}, ...c.benefits_not_yet_measured.map(item))) : null,
    el("h3", { textContent: "Versão completa" }), el("p", { textContent: c.offer.text || "" }),
    el("ul", {}, ...c.offer.expansions.map((x) => el("li", { textContent: x }))),
    c.offer.contact ? el("p", { textContent: `Contato: ${c.offer.contact}` }) : null);
}
async function loadNotes() {
  if (!project) {
    const ps = await api("/api/projects"); if (!ps.ok) return;
    project = ps.projects[0] ? ps.projects[0].id : null;
  }
  if (!project) return;
  const m = await api(`/api/projects/${project}/memories`);
  if (m.ok) $("#dnotes").replaceChildren(...m.memories.map((x) => el("li", { textContent: x.text })));
}
$("#dnote").addEventListener("submit", async (ev) => {
  ev.preventDefault(); const f = ev.target, out = f.querySelector(".msg");
  if (!project) { const p = await api("/api/projects", { name: "demonstração" }); if (!p.ok) { out.textContent = p.error; return; } project = p.project.id; }
  const r = await api(`/api/projects/${project}/memories`, { text: f.text.value });
  out.textContent = r.ok ? "Salvo." : r.error; if (r.ok) { f.text.value = ""; loadNotes(); }
});
async function redeem(token) {
  const d = await api("/api/trial/redeem", { token });
  history.replaceState(null, "", "/demo"); // o convite sai da barra de endereço
  if (d.ok) { showDemo(d.demo); loadNotes(); } else if (!d.trial_ended) { $("#dredeem").hidden = false; $("#dredeem .msg").textContent = d.error; }
}
$("#dredeem").addEventListener("submit", (ev) => { ev.preventDefault(); redeem(ev.target.token.value.trim()); });
(async () => {
  const tok = location.hash.slice(1);
  if (tok) return redeem(tok);
  const d = await api("/api/trial/demo");
  if (d.ok) { showDemo(d.demo); loadNotes(); } else if (!d.trial_ended) $("#dredeem").hidden = false;
})();

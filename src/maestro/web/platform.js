"use strict";
// Interface da plataforma. Dados do servidor e dos modelos são inseridos SEMPRE como texto (textContent).
const $ = (s) => document.querySelector(s);
const el = (tag, props = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) (k === "class" ? (e.className = v) : (e[k] = v));
  for (const k of kids) if (k !== null && k !== undefined) e.append(k);
  return e;
};
const fmt = (v) => (v === null || v === undefined ? "—" : typeof v === "string" ? v : JSON.stringify(v));
let META = {}, MODELS = [], TEAMS = [];

async function api(path, body) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json", "X-Maestro-Request": "1" }, body: JSON.stringify(body) };
  let r;
  try { r = await fetch(path, { credentials: "same-origin", ...opt }); } catch { return { ok: false, error: "sem conexão com o servidor" }; }
  let d; try { d = await r.json(); } catch { d = { ok: false, error: `HTTP ${r.status}` }; }
  d.status = r.status;
  return d;
}
const msg = (node, d, okText) => {
  node.className = "msg " + (d.ok ? "okmsg" : "err");
  node.textContent = d.ok ? okText : "Erro: " + d.error + (d.request_id ? ` (código ${d.request_id})` : "");
};
function table(rows, cols) {
  if (!rows.length) return el("p", { class: "muted", textContent: "Nada ainda." });
  const t = el("table");
  t.append(el("thead", {}, el("tr", {}, ...cols.map(([, h]) => el("th", { scope: "col", textContent: h })))));
  const tb = el("tbody");
  for (const r of rows) tb.append(el("tr", {}, ...cols.map(([k]) => { const v = typeof k === "function" ? k(r) : r[k]; return el("td", {}, v instanceof Node ? v : fmt(v)); })));
  t.append(tb);
  return t;
}
const form = (f) => Object.fromEntries(new FormData(f).entries());

async function boot() {
  META = await api("/api/meta");
  $("#ver").textContent = "v" + (META.version || "?");
  $("#simbanner").hidden = !META.simulator;
  $("#simwrap").hidden = !META.simulator;
  $("#prov").replaceChildren(...(META.providers || []).map((p) => el("option", { value: p.id, textContent: `${p.name} — ${p.key_hint}` })));
  const me = await api("/api/me");
  show(me.ok ? me.user : null);
}
function show(user) {
  $("#auth").hidden = !!user; $("#app").hidden = !user; $("#nav").hidden = !user; $("#logout").hidden = !user;
  $("#who").textContent = user ? user.email : "";
  if (user) refreshAll();
}
for (const id of ["login", "register"]) {
  $("#" + id).addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const d = await api(`/api/auth/${id}`, form(ev.target));
    msg(ev.target.querySelector(".msg"), d, "ok");
    if (d.ok) show(d.user);
  });
}
$("#logout").addEventListener("click", async () => { await api("/api/auth/logout", {}); show(null); });

async function refreshAll() { await Promise.all([loadCreds(), loadModels(), loadTeams(), loadUsage(), loadRuns()]); kpis(); }

let CREDS = [], USAGE = null, RUNS = [];
async function loadCreds() {
  const d = await api("/api/credentials"); CREDS = d.ok ? d.credentials : [];
  $("#creds").replaceChildren(table(CREDS, [["label", "nome"], ["provider_name", "provedor"], ["hint", "chave"],
    [(c) => el("span", { class: "pill " + (c.status === "conectada" ? "ok" : "bad"), textContent: c.status }), "estado"],
    ["status_detail", "detalhe"], [(c) => c.models.length, "modelos"],
    [(c) => el("span", {}, btn("Testar", async () => { await api(`/api/credentials/${c.id}/test`, {}); refreshAll(); }), " ",
      btn("Remover", async () => { if (confirm(`Remover a conexão "${c.label}"? A chave cifrada será apagada.`)) { await api(`/api/credentials/${c.id}/delete`, {}); refreshAll(); } })), "ações"]]));
}
const btn = (t, fn) => { const b = el("button", { type: "button", class: "ghost", textContent: t }); b.addEventListener("click", fn); return b; };

$("#connect").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const f = form(ev.target); f.use_simulator = !!ev.target.use_simulator?.checked;
  $("#connmsg").textContent = "Testando a conexão com o provedor…";
  const d = await api("/api/credentials", f);
  if (d.ok) ev.target.api_key.value = "";
  msg($("#connmsg"), d, d.ok ? `Conexão salva: ${d.credential.status} — ${d.credential.status_detail || ""}` : "");
  refreshAll();
});

async function loadModels() {
  // preserva a seleção e os papéis já digitados ao redesenhar (antes: perdidos após cada execução)
  const keep = new Map([...document.querySelectorAll(".pickrow")].map((r) => {
    const m = MODELS[+r.querySelector(".pk").value];
    return [m ? `${m.credential_id}|${m.model}` : "", { on: r.querySelector(".pk").checked, role: r.querySelector(".role").value }];
  }));
  const d = await api("/api/models"); MODELS = d.ok ? d.models : [];
  $("#models").replaceChildren(table(MODELS, [["credential", "conexão"], ["provider_name", "provedor"], ["model", "modelo"],
    ["context_tokens", "contexto (tokens)"], ["max_output_tokens", "saída máx."],
    [(m) => (m.price ? `${m.price.in_per_1m} / ${m.price.out_per_1m}` : "desconhecido"), "US$/1M entrada/saída"],
    [(m) => (m.observed ? `${m.observed.ok}/${m.observed.calls} ok · ${m.observed.mean_latency_s}s` : "sem uso"), "observado"]]));
  const opts = MODELS.map((m, i) => el("option", { value: String(i), textContent: `${m.credential} · ${m.model}` }));
  $("#pricemodel").replaceChildren(...opts.map((o) => o.cloneNode(true)));
  $("#cons").replaceChildren(el("option", { value: "", textContent: "nenhum" }), ...opts.map((o) => o.cloneNode(true)));
  $("#pick").replaceChildren(...(MODELS.length ? MODELS.map((m, i) => el("div", { class: "pickrow" },
    el("label", {}, el("input", { type: "checkbox", value: String(i), className: "pk" }), ` ${m.credential} · ${m.model}`),
    el("input", { type: "text", maxLength: 200, placeholder: "papel (opcional)", className: "role", ariaLabel: `papel de ${m.model}` })))
    : [el("p", { class: "muted", textContent: "Conecte um provedor para ver os modelos." })]));
  document.querySelectorAll(".pickrow").forEach((r) => {
    const m = MODELS[+r.querySelector(".pk").value]; const k = keep.get(`${m.credential_id}|${m.model}`);
    if (k) { r.querySelector(".pk").checked = k.on; r.querySelector(".role").value = k.role; }
  });
}
$("#price").addEventListener("submit", async (ev) => {
  ev.preventDefault(); const f = form(ev.target); const m = MODELS[+f.key];
  if (!m) return;
  const d = await api("/api/prices", { provider: m.provider, model: m.model, in_per_1m: f.in_per_1m, out_per_1m: f.out_per_1m });
  msg($("#pricemsg"), d, "Preço salvo."); loadModels();
});

function picked() {
  return [...document.querySelectorAll(".pickrow")].filter((r) => r.querySelector(".pk").checked).map((r) => {
    const m = MODELS[+r.querySelector(".pk").value]; const role = r.querySelector(".role").value.trim();
    return { credential_id: m.credential_id, model: m.model, ...(role ? { role } : {}) };
  });
}
$("#mode").addEventListener("change", () => { const t = $("#mode").value === "team"; $("#teamwrap").hidden = !t; $("#picker").hidden = t; });

$("#runform").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const f = form(ev.target); const out = $("#runout"); out.hidden = false;
  const body = { mode: f.mode, prompt: f.prompt, max_tokens: +f.max_tokens || 512, confirm_unknown_cost: !!ev.target.confirm_unknown_cost.checked };
  if (f.mode === "team") body.team_id = f.team_id; else body.targets = picked();
  if (f.consolidator !== "" && f.consolidator !== undefined && MODELS[+f.consolidator]) { const m = MODELS[+f.consolidator]; body.consolidator = { credential_id: m.credential_id, model: m.model, role: "consolidador" }; }
  $("#runbtn").disabled = true; out.replaceChildren(el("p", { class: "muted", textContent: "Executando chamadas aos provedores…" }));
  const d = await api("/api/run", body); $("#runbtn").disabled = false;
  if (!d.ok) {
    out.replaceChildren(el("p", { class: "err", role: "alert", textContent: "Erro: " + d.error + (d.request_id ? ` (código ${d.request_id})` : "") }),
      d.needs_confirmation ? el("p", { textContent: "Modelos sem preço: " + d.detail.unknown_price.join(", ") + ". Cadastre o preço ou marque a caixa de aceite." }) : null);
    return;
  }
  renderRun(out, d.run); refreshAll();
});

function renderRun(out, r) {
  const parts = [el("h3", { textContent: `Execução #${r.run_id} · ${r.mode}${r.team ? " · " + r.team : ""} · ${r.status || ""} · ${r.elapsed_s}s` })];
  const card = (s) => el("div", { class: "panel" },
    el("h4", { textContent: `${s.step} — ${s.label}${s.role ? " (" + s.role + ")" : ""}` }),
    el("p", { class: "note", textContent: `estado: ${s.status} · ${s.latency_s}s · tokens ${fmt(s.tokens_in)}/${fmt(s.tokens_out)} · custo ${s.cost_usd == null ? "desconhecido" : "US$ " + s.cost_usd.toFixed(6)}` }),
    el("pre", { className: "answer", textContent: s.status === "ok" ? s.text : s.error }));
  parts.push(...r.steps.map(card));
  if (r.comparison) parts.push(el("h3", { textContent: "Comparação automática (sem IA)" }), el("p", { textContent: r.comparison.verdict }),
    table(r.comparison.pairs, [["a", "A"], ["b", "B"], ["similarity", "similaridade"], [(p) => p.numbers_only_in_a.join(" "), "números só em A"], [(p) => p.numbers_only_in_b.join(" "), "números só em B"]]),
    el("p", { class: "note", textContent: r.comparison.method }));
  if (r.reviews && r.reviews.length) parts.push(el("h3", { textContent: "Revisão cruzada" }), ...r.reviews.map(card));
  if (r.consolidated) parts.push(el("h3", { textContent: "Consolidação" }), card(r.consolidated));
  parts.push(el("p", { class: "note", textContent: `Custo conhecido: US$ ${r.cost.known_usd} · chamadas sem custo calculável: ${r.cost.calls_without_cost}. ${r.cost.note}` }));
  out.replaceChildren(...parts);
}

async function loadTeams() {
  const d = await api("/api/teams"); TEAMS = d.ok ? d.teams : [];
  $("#teams").replaceChildren(table(TEAMS, [["name", "equipe"], [(t) => t.spec.flow, "fluxo"],
    [(t) => t.spec.steps.map((s) => `${s.role || "—"}: ${s.model}`).join(" → "), "etapas"],
    [(t) => btn("Remover", async () => { if (confirm(`Remover a equipe "${t.name}"?`)) { await api(`/api/teams/${t.id}/delete`, {}); refreshAll(); } }), "ações"]]));
  $("#teamsel").replaceChildren(...TEAMS.map((t) => el("option", { value: String(t.id), textContent: t.name })));
}
$("#teamform").addEventListener("submit", async (ev) => {
  ev.preventDefault(); const f = form(ev.target);
  const d = await api("/api/teams", { name: f.name, spec: { flow: f.flow, steps: picked() } });
  msg($("#teammsg"), d, "Equipe salva."); loadTeams();
});

async function loadUsage() {
  const d = await api("/api/usage"); USAGE = d.ok ? d.usage : null; if (!USAGE) return;
  $("#usage").replaceChildren(el("p", { textContent: `Últimas 24 h: US$ ${USAGE.spent_24h_usd} · 30 dias: US$ ${USAGE.spent_30d_usd}. ${USAGE.note}` }),
    table(USAGE.by_model, [["provider", "provedor"], ["model", "modelo"], ["calls", "chamadas"], ["ok", "ok"], ["failed", "falhas"],
      ["tokens_in", "tokens entrada"], ["tokens_out", "tokens saída"], [(r) => r.cost_usd.toFixed(6), "US$"], [(r) => (r.mean_latency_s || 0).toFixed(2) + "s", "latência média"]]));
  const b = USAGE.budget, f = $("#budget");
  f.per_run.value = b.per_run ?? ""; f.daily.value = b.daily ?? ""; f.monthly.value = b.monthly ?? ""; f.confirm_unknown_cost.checked = !!b.confirm_unknown_cost;
}
$("#budget").addEventListener("submit", async (ev) => {
  ev.preventDefault(); const f = form(ev.target);
  const d = await api("/api/budget", { per_run: f.per_run || null, daily: f.daily || null, monthly: f.monthly || null, confirm_unknown_cost: !!ev.target.confirm_unknown_cost.checked });
  msg($("#budgetmsg"), d, "Limites salvos."); loadUsage();
});

async function loadRuns() {
  const d = await api("/api/runs"); RUNS = d.ok ? d.runs : [];
  $("#runs").replaceChildren(table(RUNS, [["id", "#"], ["mode", "modo"], ["prompt", "tarefa"], ["status", "estado"],
    [(r) => new Date(r.created * 1000).toLocaleString(), "quando"], [(r) => (r.cost_known ? "US$ " + r.cost_est.toFixed(6) : "parcialmente desconhecido"), "custo"],
    [(r) => btn("Abrir", async () => { const x = await api(`/api/runs/${r.id}`); if (x.ok && x.run.result) { const o = $("#runout"); o.hidden = false; renderRun(o, { ...x.run.result, status: x.run.status }); location.hash = "orquestrador"; } }), "detalhe"]]));
}
function kpis() {
  const ok = CREDS.filter((c) => c.status === "conectada").length;
  const k = [["Conexões ativas", `${ok} de ${CREDS.length}`], ["Modelos acessíveis", String(MODELS.length)], ["Equipes", String(TEAMS.length)],
    ["Execuções", String(RUNS.length)], ["Gasto 24 h (calculado)", USAGE ? "US$ " + USAGE.spent_24h_usd : "—"]];
  $("#kpis").replaceChildren(...k.map(([a, b]) => el("div", { class: "card" }, el("b", { textContent: a }), b)));
}
boot();

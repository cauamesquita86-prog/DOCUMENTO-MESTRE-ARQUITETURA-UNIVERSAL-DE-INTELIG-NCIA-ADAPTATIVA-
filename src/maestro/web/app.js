"use strict";
// Interface da vitrine. Todo texto vindo do servidor é inserido com textContent (sem innerHTML de dados).
const $ = (s) => document.querySelector(s);
const el = (tag, props = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) (k === "class" ? (e.className = v) : (e[k] = v));
  for (const k of kids) e.append(k);
  return e;
};
const fmt = (v) => (typeof v === "string" ? v : JSON.stringify(v));

async function api(path, body) {
  const opt = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json", "X-Maestro-Request": "1" }, body: JSON.stringify(body),
  };
  let r;
  try {
    r = await fetch(path, { credentials: "same-origin", ...opt });
  } catch {
    return { ok: false, error: "sem conexão com o servidor do Maestro. Ele está rodando? (python -m maestro serve)" };
  }
  let data;
  try { data = await r.json(); } catch { data = { ok: false, error: `resposta inválida (HTTP ${r.status})` }; }
  if (!r.ok && data.ok !== false) data = { ok: false, error: `HTTP ${r.status}` };
  return data;
}

function table(rows, cols) {
  const t = el("table");
  t.append(el("thead", {}, el("tr", {}, ...cols.map(([, h]) => el("th", { scope: "col", textContent: h })))));
  const tb = el("tbody");
  for (const r of rows) tb.append(el("tr", {}, ...cols.map(([k]) => el("td", { textContent: fmt(typeof k === "function" ? k(r) : r[k]) }))));
  t.append(tb);
  return t;
}

function errorBox(target, msg, rid) {
  target.replaceChildren(el("p", { class: "err", role: "alert", textContent: "Erro: " + msg + (rid ? ` (código da requisição: ${rid})` : "") }));
}

async function init() {
  const info = await api("/api/info");
  if (!info.ok) return errorBox($("#scen-out"), info.error, info.request_id);
  $("#ver").textContent = "v" + info.version;
  const labels = { core: "Núcleo", scenario_specialists: "Especialistas dos cenários", task_specialists: "Especialistas das tarefas", llm: "Modelos de linguagem" };
  $("#nature").replaceChildren(...Object.entries(info.nature).map(([k, v]) => el("div", { class: "card" }, el("b", { textContent: labels[k] || k }), v)));
  $("#scenarios").replaceChildren(...info.scenarios.map((s, i) => {
    const b = el("button", { type: "button", textContent: `${i + 1} · ${s.label}` });
    b.addEventListener("click", () => runScenario(s.name, b));
    return b;
  }));
  const EX = { "math.arith": "6 * 7 - 2", "math.sort": "[5, -1, 3, 0]", "text.reverse": "maestro", "text.upper": "orquestra",
    "text.vowels": "coordenacao", "logic.bool": "(True and (not False))" };
  $("#cat").addEventListener("change", () => { $("#payload").value = EX[$("#cat").value] || ""; $("#task-out").replaceChildren(); });
  $("#cat").replaceChildren(...info.categories.map((c) => el("option", { value: c.name, textContent: `${c.name} — ${c.label}` })));
  refresh();
}

async function runScenario(name, btn) {
  const out = $("#scen-out");
  document.querySelectorAll("#scenarios button").forEach((b) => (b.disabled = true));
  out.replaceChildren(el("p", { class: "muted", textContent: "Executando processos reais no servidor…" }));
  try {
    const r = await api("/api/scenario", { name });
    if (!r.ok) return errorBox(out, r.error, r.request_id);
    const tl = el("ol", { class: "tl" }, ...r.steps.map((s) => el("li", {},
      el("span", { class: "t", textContent: s.t_ms.toFixed(1) + " ms" }),
      el("span", { class: "kind k-" + s.kind, textContent: s.kind }),
      el("span", { class: "k-" + s.kind, textContent: s.text }))));
    const parts = [el("h3", { textContent: `${r.title} — ${r.elapsed_ms.toFixed(0)} ms` }),
      el("p", { textContent: r.explanation }), el("p", { class: "note", textContent: "Natureza: " + r.nature }), tl,
      el("h3", { textContent: "Métricas medidas" }), el("pre", { textContent: JSON.stringify(r.metrics, null, 2) })];
    if (r.workers.length) parts.push(el("h3", { textContent: "Processos (estado ao final)" }), el("div", { class: "scroll" }, table(r.workers,
      [["name", "nome"], ["behavior", "comportamento"], ["pid", "PID"], [(w) => (w.alive ? "vivo" : "encerrado"), "processo"],
       ["calls", "chamadas"], ["ok", "ok"], ["timeouts", "timeouts"], ["crashes", "quedas"], ["restarts", "reinícios"], ["kills", "SIGKILL"]])));
    const circ = Object.entries(r.circuits).filter(([, c]) => c);
    if (circ.length) parts.push(el("h3", { textContent: "Circuitos" }), table(circ.map(([n, c]) => ({ n, ...c })),
      [["n", "especialista"], ["state", "estado"], ["failures", "falhas"], ["trips", "aberturas"]]));
    out.replaceChildren(...parts);
    refresh();
  } catch (e) { errorBox(out, String(e)); }
  finally { document.querySelectorAll("#scenarios button").forEach((b) => (b.disabled = false)); }
}

$("#task-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const out = $("#task-out");
  const btn = ev.submitter || $("#task-form button");
  const payload = $("#payload").value;
  if (!payload.trim()) return errorBox(out, "informe uma entrada");
  btn.disabled = true;
  out.replaceChildren(el("p", { class: "muted", textContent: "Executando…" }));
  let r;
  try { r = await api("/api/task", { category: $("#cat").value, payload }); } finally { btn.disabled = false; }
  if (!r.ok) return errorBox(out, r.error, r.request_id);
  const good = r.value !== null && JSON.stringify(r.value) === JSON.stringify(r.expected);
  out.replaceChildren(
    el("p", {}, "Escolhido: ", el("b", { textContent: r.specialist ?? "nenhum" }), ` · tentativas: ${r.attempts} · resultado: `,
      el("code", { textContent: fmt(r.value) }), " · esperado: ", el("code", { textContent: fmt(r.expected) }), " ",
      el("span", { class: "pill " + (good ? "ok" : "bad"), textContent: good ? "correto" : "incorreto" })),
    el("p", { class: "note", textContent: r.notice }),
    el("h3", { textContent: "Análise do roteador antes da decisão" }),
    el("div", { class: "scroll" }, table(r.explain, [["specialist", "especialista"], ["mean_quality", "qualidade média"],
      ["uncertainty", "incerteza"], ["est_cost", "custo est."], ["est_latency", "latência est. (s)"], ["expected_utility", "utilidade"]])),
    el("h3", { textContent: "Decisões registradas" }), el("pre", { textContent: JSON.stringify(r.decisions, null, 2) }));
  refresh();
});

async function refresh() {
  const m = await api("/api/metrics");
  if (!m.ok) return errorBox($("#counters"), m.error, m.request_id);
  $("#counters").replaceChildren(table(Object.entries(m.counters).map(([k, v]) => ({ k, v })), [["k", "contador"], ["v", "valor"]]));
  const integ = m.memory.integrity;
  if (!integ) {
    $("#mem").replaceChildren(el("p", { class: "muted", textContent: "Sua sessão começa no primeiro envio de tarefa ou cenário." }));
  } else $("#mem").replaceChildren(el("p", {}, `${m.memory.episodes} episódios · SQLite `,
    el("span", { class: "pill " + (integ.sqlite ? "ok" : "bad"), textContent: integ.sqlite ? "ok" : "falha" }), " · cadeia de hash ",
    el("span", { class: "pill " + (integ.chain ? "ok" : "bad"), textContent: integ.chain ? "íntegra" : "violada" })));
  $("#specs").replaceChildren(table(m.specialists, [["id", "especialista"], ["kind", "tipo"], [(s) => s.capabilities.join(", "), "domínios"],
    [(s) => (s.circuit ? s.circuit.state : "—"), "circuito"], ["estimated_cost", "custo nominal"], ["observed_cost", "custo observado"]]));
  const tasks = m.history.filter((h) => h.task_id);
  const hist = $("#hist");
  hist.replaceChildren();
  if (!m.history.length) hist.append(el("p", { class: "muted", textContent: "Nada executado ainda nesta sessão." }));
  else {
    if (tasks.length) {
      const max = Math.max(...tasks.map((t) => t.latency_s), 1e-9);
      hist.append(el("p", { class: "note", textContent: "Latência nominal (simulada) das suas tarefas, da mais recente para a mais antiga:" }),
        el("div", { class: "bars", role: "img", ariaLabel: "latência por tarefa" }, ...tasks.map((t) => {
          const s = el("span", { title: `${t.task_id}: ${t.latency_s}s` }); s.style.height = `${Math.max(4, (t.latency_s / max) * 80)}px`; return s; })));
    }
    hist.append(table(m.history, [[(h) => h.task_id || "cenário " + h.scenario, "item"], [(h) => h.specialist ?? "—", "especialista"],
      [(h) => (h.success ?? h.ok) ? "sim" : "não", "sucesso"], [(h) => h.latency_s ?? (h.elapsed_ms + " ms"), "latência / duração"]]));
  }
}

$("#refresh").addEventListener("click", refresh);
$("#reset").addEventListener("click", async () => {
  const r = await api("/api/reset", {});
  if (!r.ok) return errorBox($("#hist"), r.error, r.request_id);
  refresh();
});
init();

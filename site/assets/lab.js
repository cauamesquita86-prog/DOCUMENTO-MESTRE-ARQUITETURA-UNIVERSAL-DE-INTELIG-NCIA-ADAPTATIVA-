const $ = (id) => document.getElementById(id);
const SPEC_COLORS = { math_expert: "var(--s1)", text_expert: "var(--s2)", logic_expert: "var(--s3)", generalist: "var(--s4)", null: "var(--s6)" };
let catalog = null;

document.querySelectorAll(".tabs button").forEach(b => b.addEventListener("click", () => {
  document.querySelectorAll(".tabs button").forEach(x => x.setAttribute("aria-selected", x === b));
  ["exp", "task", "pol"].forEach(t => $("tab-" + t).hidden = t !== b.dataset.tab);
}));

async function boot() {
  $("bootBtn").disabled = true;
  $("boot").className = "status"; $("boot").textContent = "Carregando Python (WebAssembly) e o código do Maestro…";
  try {
    const t0 = performance.now();
    const info = await Maestro.boot();
    catalog = await Maestro.call("catalog", {});
    $("boot").className = "status ready";
    $("boot").textContent = `Pronto: Maestro ${info.result.version} em Python ${info.result.python}, ${info.result.files} arquivos-fonte verificados por SHA-256 (${((performance.now() - t0) / 1000).toFixed(1)} s).`;
    $("bootBtn").hidden = true;
    fillForms();
  } catch (e) {
    $("boot").className = "status error"; $("boot").textContent = "Falha ao carregar: " + e.message; $("bootBtn").disabled = false;
  }
}
$("bootBtn").addEventListener("click", boot);

function fillForms() {
  $("scenario").innerHTML = catalog.scenarios.map(s => `<option value="${esc(s.name)}">${esc(s.name)}</option>`).join("");
  const desc = () => { const s = catalog.scenarios.find(x => x.name === $("scenario").value); $("scDesc").textContent = s.description; $("ntasks").value = s.n_tasks; $("ntasks").max = s.n_tasks; };
  $("scenario").value = "drift"; $("scenario").onchange = desc; desc();
  const def = new Set(["rule_based", "adaptive", "adaptive_cd", "oracle"]);
  $("strats").innerHTML = "<legend>Estratégias</legend>" + catalog.strategies.map(s => `<label><input type="checkbox" value="${s.name}" ${def.has(s.name) ? "checked" : ""}> ${esc(s.label)}</label>`).join("");
  $("cat").innerHTML = catalog.categories.map(c => `<option value="${c.name}">${esc(c.label)}</option>`).join("");
  const examples = { "math.arith": "12 * (3 - 5) + 7", "math.sort": "[5, -2, 9, 0, 3]", "text.reverse": "maestro", "text.upper": "coordenação", "text.vowels": "inteligencia adaptativa", "logic.bool": "(True and not False) or False" };
  $("cat").onchange = () => $("payload").value = examples[$("cat").value];
  ["runExp", "runTask", "runPol"].forEach(id => $(id).disabled = false);
}

const rolling = (xs, w) => { const out = []; let s = 0; xs.forEach((v, i) => { s += v; if (i >= w) s -= xs[i - w]; out.push(s / Math.min(i + 1, w)); }); return out; };

$("expForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const strategies = [...$("strats").querySelectorAll("input:checked")].map(x => x.value);
  if (!strategies.length) { $("expOut").innerHTML = `<div class="status error">Escolha ao menos uma estratégia.</div>`; return; }
  $("runExp").disabled = true; $("expOut").innerHTML = `<div class="status">Executando ${strategies.length} estratégia(s) no seu navegador…</div>`;
  try {
    const r = await Maestro.call("run_experiment", { scenario: $("scenario").value, strategies, seed: +$("seed").value, n_tasks: +$("ntasks").value });
    if (!r.ok) throw new Error(r.error);
    renderExp(r);
  } catch (err) { $("expOut").innerHTML = `<div class="status error">${esc(err.message)}</div>`; }
  $("runExp").disabled = false;
});

function renderExp(r) {
  const names = Object.keys(r.runs);
  const marks = r.scenario.events.filter(e => e.step < r.scenario.n_tasks).map(e => ({ at: e.step, label: `${e.specialist}: ${e.action}→${e.value}` }));
  let h = `<p class="small muted">Execução real em ${(r._ms / 1000).toFixed(2)} s · semente ${r.seed} · ${r.scenario.n_tasks} tarefas · ${esc(r.notice)}</p>`;
  h += "<h3>Resumo</h3>" + table([
    { label: "Estratégia", get: x => x.label }, { label: "Acurácia", num: 1, get: x => fmt(x.summary.accuracy) },
    { label: "Custo/tarefa", num: 1, get: x => fmt(x.summary.cost_per_task) }, { label: "Latência média (s)", num: 1, get: x => fmt(x.summary.mean_latency) },
    { label: "Utilidade", num: 1, get: x => fmt(x.summary.utility) }, { label: "Falhas técnicas", num: 1, get: x => fmt(x.summary.error_rate) },
    { label: "Não atendidas", num: 1, get: x => fmt(x.summary.unserved_rate) }, { label: "Eventos", num: 1, get: x => x.events.length },
    { label: "Memória íntegra", html: x => x.memory.integrity.chain && x.memory.integrity.sqlite ? '<span class="ok">sim</span>' : '<span class="bad">não</span>' },
  ], names.map(n => r.runs[n]));
  h += `<h3>Acurácia móvel (janela de 50 tarefas)</h3><div class="legend">${names.map((n, i) => `<span style="--c:${COLORS[i % 6]}">${esc(r.runs[n].label)}</span>`).join("")}</div>`;
  h += lineChart(names.map((n, i) => ({ values: rolling(r.runs[n].timeline.map(t => t[3]), 50), color: COLORS[i % 6] })), { xLabel: "passo", marks });
  h += `<h3>Especialista escolhido a cada passo</h3><div class="legend">${Object.entries(SPEC_COLORS).filter(([k]) => k !== "null").map(([k, c]) => `<span style="--c:${c}">${k}</span>`).join("")}</div>`;
  for (const n of names) {
    const tl = r.runs[n].timeline, step = Math.max(1, Math.ceil(tl.length / 300));
    h += `<p class="small" style="margin:8px 0 2px">${esc(r.runs[n].label)}</p><div class="strip" title="cada faixa = ${step} passo(s)">${tl.filter((_, i) => i % step === 0).map(t => `<i style="background:${SPEC_COLORS[t[2]] || SPEC_COLORS.null}"></i>`).join("")}</div>`;
  }
  const evs = names.flatMap(n => r.runs[n].events.map(e => ({ s: r.runs[n].label, ...e })));
  h += "<h3>Eventos registrados</h3>" + (evs.length ? table([{ label: "Estratégia", key: "s" }, { label: "Tipo", key: "type" }, { label: "Especialista", key: "specialist" }, { label: "Categoria", get: e => e.category || "—" }, { label: "Direção", get: e => e.direction || "—" }, { label: "Tarefa/atualização", get: e => e.task_id || e.update }], evs.slice(0, 100)) : `<p class="muted">Nenhum evento (mudança de regime ou circuito aberto) nesta execução.</p>`);
  h += `<h3>Auditoria de decisões</h3><label style="max-width:320px">Estratégia<select id="auditSel">${names.map(n => `<option value="${n}">${esc(r.runs[n].label)}</option>`).join("")}</select></label><div id="auditOut"></div>`;
  $("expOut").innerHTML = h;
  const showAudit = () => {
    const a = r.runs[$("auditSel").value].audit;
    $("auditOut").innerHTML = `<p class="small muted">Primeiras ${a.length} decisões, com a pontuação de todos os candidatos (motivo da seleção).</p>` + table([
      { label: "Passo", key: "step", num: 1 }, { label: "Categoria", key: "category" }, { label: "Entrada", key: "payload" },
      { label: "Escolhido", key: "chosen" }, { label: "Resposta", key: "value" }, { label: "Esperado", key: "expected" },
      { label: "OK", html: x => x.success ? '<span class="ok">✓</span>' : '<span class="bad">✗</span>' }, { label: "Erro", get: x => x.error || "" },
      { label: "Pontuações", html: x => x.scores.map(s => Object.entries(s).map(([k, v]) => `${esc(k)}=${fmt(v)}`).join(", ")).join("<br>") }], a);
  };
  $("auditSel").onchange = showAudit; showAudit();
}

$("taskForm").addEventListener("submit", async (e) => {
  e.preventDefault(); $("runTask").disabled = true; $("taskOut").innerHTML = `<div class="status">Roteando…</div>`;
  try {
    const r = await Maestro.call("run_single", { category: $("cat").value, payload_text: $("payload").value, seed: 0, warmup: +$("warm").value });
    if (!r.ok) throw new Error(r.error);
    let h = `<p>Resposta de referência (solucionador exato): <code>${esc(JSON.stringify(r.expected))}</code></p><p class="small muted">${esc(r.notice)}</p>`;
    h += table([{ label: "Estratégia", key: "label" }, { label: "Especialista", get: x => x.chosen || "—" }, { label: "Resposta", get: x => JSON.stringify(x.value) },
      { label: "Correta", html: x => x.success ? '<span class="ok">sim</span>' : '<span class="bad">não</span>' }, { label: "Custo", num: 1, get: x => fmt(x.cost) },
      { label: "Latência (s)", num: 1, get: x => fmt(x.latency) }, { label: "Tentativas", num: 1, key: "attempts" }], r.results);
    const ad = r.results.find(x => x.strategy === "adaptive");
    if (ad && ad.explain) h += `<h3>Por que o maestro adaptativo escolheu ${esc(ad.chosen)}</h3><p class="small muted">Posterior Beta(α, β) da qualidade, incerteza (desvio-padrão), custo e latência estimados e utilidade esperada. A escolha real usa uma amostra da posterior (Thompson sampling), por isso pode explorar.</p>` +
      table([{ label: "Especialista", key: "specialist" }, { label: "α", num: 1, get: x => fmt(x.alpha, 1) }, { label: "β", num: 1, get: x => fmt(x.beta, 1) }, { label: "Qualidade média", num: 1, get: x => fmt(x.mean_quality) },
        { label: "Incerteza", num: 1, get: x => fmt(x.uncertainty) }, { label: "Custo est.", num: 1, get: x => fmt(x.est_cost) }, { label: "Latência est.", num: 1, get: x => fmt(x.est_latency) }, { label: "Utilidade esperada", num: 1, get: x => fmt(x.expected_utility) }], ad.explain);
    $("taskOut").innerHTML = h;
  } catch (err) { $("taskOut").innerHTML = `<div class="status error">${esc(err.message)}</div>`; }
  $("runTask").disabled = false;
});

$("runPol").addEventListener("click", async () => {
  $("runPol").disabled = true; $("polOut").innerHTML = `<div class="status">Executando…</div>`;
  try {
    const r = await Maestro.call("policy_demo", { seed: 0 });
    if (!r.ok) throw new Error(r.error);
    let h = "<h3>Etapas</h3>" + table([{ label: "Etapa", key: "step" }, { label: "Decisão", get: x => x.action || "—" }, { label: "Motivo", get: x => x.reason || x.detail || "" },
      { label: "Utilidade candidata", num: 1, get: x => x.candidate_utility !== undefined ? fmt(x.candidate_utility) : "" }, { label: "Utilidade estável", num: 1, get: x => x.stable_utility !== undefined ? fmt(x.stable_utility) : "" }, { label: "Versão", num: 1, get: x => x.version ?? "" }], r.steps);
    h += "<h3>Trilha de auditoria de políticas</h3>" + table([{ label: "Ação", key: "action" }, { label: "Versão", key: "version", num: 1 }], r.audit);
    h += "<h3>Snapshots</h3>" + table([{ label: "Versão", key: "version", num: 1 }, { label: "Nota", key: "note" }, { label: "Validado", get: x => x.validated ? "sim" : "não" }], r.snapshots);
    h += `<h3>Integridade da memória</h3><p>SQLite: <b>${r.integrity.sqlite ? "ok" : "falha"}</b> · cadeia de hash: <b>${r.integrity.chain ? "íntegra" : "violada"}</b> · schema v${r.integrity.schema_version}</p>`;
    h += "<h3>Base de conhecimento</h3>" + (r.knowledge.length ? table([{ label: "Sujeito", key: "subject" }, { label: "Predicado", key: "predicate" }, { label: "Objeto", key: "object" }, { label: "Estado", key: "status" }, { label: "Nota", key: "note" }], r.knowledge) : `<p class="muted">Nenhuma hipótese registrada: o detector não disparou alarmes neste treino estável.</p>`);
    $("polOut").innerHTML = h;
  } catch (err) { $("polOut").innerHTML = `<div class="status error">${esc(err.message)}</div>`; }
  $("runPol").disabled = false;
});

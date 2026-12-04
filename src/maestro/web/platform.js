"use strict";
// Interface da plataforma. Dados do servidor e dos modelos são inseridos SEMPRE como texto (textContent).
const $ = (s) => document.querySelector(s);
const el = (tag, props = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) (k === "class" ? (e.className = v) : (e[k] = v));
  for (const k of kids) if (k !== null && k !== undefined) e.append(k);
  if (tag === "pre" && !("tabIndex" in props)) {  // texto longo com rolagem: precisa receber foco para rolar pelo teclado
    e.tabIndex = 0; e.setAttribute("role", "region"); e.setAttribute("aria-label", props["aria-label"] || "saída detalhada");
  }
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
  $("#strategy").replaceChildren(...(META.strategies || []).map((x) => el("option", { value: x, textContent: { balanced: "equilibrada", cheapest: "menor custo", fastest: "menor latência", quality: "maior qualidade (suas notas)", reliable: "maior confiabilidade" }[x] || x })));
  $("#strategy").value = "balanced";
  const me = await api("/api/me");
  show(me.ok ? me.user : null);
}
function show(user) {
  $("#auth").hidden = !!user; $("#app").hidden = !user; $("#nav").hidden = !user; $("#logout").hidden = !user;
  $("#who").textContent = user ? user.email : "";
  window.scrollTo(0, 0);  // depois de entrar/sair, começa do topo (antes: ficava no meio da página no celular)
  if (user) refreshAll();
}
for (const id of ["login", "register"]) {
  $("#" + id).addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const f = form(ev.target); if (!f.totp) delete f.totp;
    const d = await api(`/api/auth/${id}`, f);
    msg(ev.target.querySelector(".msg"), d, "Entrando…");
    if (d.ok) show(d.user);
  });
}
$("#logout").addEventListener("click", async () => { await api("/api/auth/logout", {}); show(null); });

async function refreshAll() { await Promise.all([loadCreds(), loadModels(), loadTeams(), loadUsage(), loadRuns(), loadProjects(), loadWorkflows(), loadAccount(), loadOps(), loadAzure(), loadMave(), loadMaveDash(), loadAutonomy(), loadTrials()]); kpis(); }

async function loadOps() {
  const d = await api("/api/ops"); if (!d.ok) return;
  const o = d.ops, when = (t) => (t ? new Date(t * 1000).toLocaleString() : "—");
  $("#opscards").replaceChildren(...[["Versão", o.version], ["Ambiente", { codespaces: "nuvem (Codespaces)", "github-actions": "nuvem (Actions)", local: "local" }[o.cloud] || o.cloud],
    ["Banco de dados", o.database_ok ? "íntegro" : "PROBLEMA"], ["Chaves ilegíveis", String(o.credentials_unreadable)],
    ["Em andamento", String(o.jobs_running.length)], ["Falhas 24 h", String(o.failed_calls_24h)], ["Sessões ativas", String(o.sessions_active)],
    ["Última execução", o.last_run ? `#${o.last_run.id} ${o.last_run.mode} · ${o.last_run.status} · ${when(o.last_run.created)}` : "nenhuma"]]
    .map(([a, b]) => el("div", { class: "card" }, el("b", { textContent: a }), b)));
  $("#opsalerts").replaceChildren(...(o.alerts.length ? o.alerts.map((x) => el("p", { class: "err", role: "alert", textContent: "⚠ " + x }))
    : [el("p", { class: "okmsg", textContent: "Sem alertas." })]));
  $("#opsjobs").replaceChildren(table(o.jobs_running, [["kind", "tipo"], ["status", "estado"], [(j) => when(j.created), "início"],
    [(j) => btn("Cancelar", async () => { await api(`/api/jobs/${j.id}/cancel`, {}); loadOps(); }), "ações"]]));
  $("#opsaudit").replaceChildren(table(o.audit, [[(a) => when(a.created), "quando"], ["action", "evento"], [(a) => a.detail || "", "detalhe"]]));
}
$("#opsrefresh").addEventListener("click", loadOps);

// -- MAVE: validação autônoma --------------------------------------------------------------------------
let MV = { projects: [], secrets: [], runs: [] };
const MVOK = ["APROVADO COM EVIDÊNCIA REAL", "APROVADO EM SIMULAÇÃO", "APROVADO EM TESTE LOCAL"];
async function loadMave() {
  const d = await api("/api/mave"); if (!d.ok) return; MV = d.mave;
  const pname = (id) => (MV.projects.find((p) => p.id === id) || {}).name || (id == null ? "todos os projetos" : "#" + id);
  $("#mvprojects").replaceChildren(table(MV.projects, [["name", "projeto"], ["source", "origem"], [(p) => "US$ " + p.budget_usd, "orçamento"],
    [(p) => [p.allow_exec ? "executar" : "", p.allow_fix ? `corrigir (até ${p.max_fix_files} arq.)` : "", p.allow_net ? "internet" : "",
      p.allow_install ? "instalar dependências" : ""].filter(Boolean).join(", ") || "só análise", "autorizações"],
    [(p) => { const r = MV.runs.find((x) => x.project_id === p.id); return r ? `#${r.id} ${r.status}` : "nunca validado"; }, "última validação"],
    [(p) => btn("Remover", async () => { if (confirm(`Remover o projeto "${p.name}", suas credenciais e execuções?`)) { await api(`/api/mave/projects/${p.id}/delete`, {}); loadMave(); } }), "ações"]]));
  const opts = (all) => [...(all ? [el("option", { value: "", textContent: "todos os projetos" })] : []), ...MV.projects.map((p) => el("option", { value: String(p.id), textContent: p.name }))];
  $("#mvsecproj").replaceChildren(...opts(true)); $("#mvrunproj").replaceChildren(...opts(false)); $("#mvkproj").replaceChildren(...opts(false));
  $("#mvsecrets").replaceChildren(table(MV.secrets, [["name", "credencial"], [(x) => pname(x.project_id), "uso"],
    [(x) => (x.last_used ? new Date(x.last_used * 1000).toLocaleString() : "nunca"), "último uso"],
    [(x) => btn("Revogar", async () => { await api(`/api/mave/secrets/${x.id}/delete`, {}); loadMave(); }), "ações"]]));
  $("#mvruns").replaceChildren(table(MV.runs, [["id", "#"], [(r) => pname(r.project_id), "projeto"], [(r) => r.objective.slice(0, 80), "objetivo"],
    ["status", "estado"], [(r) => r.progress || "", "andamento"],
    [(r) => el("span", {}, btn("Relatório", () => showMave(r.id)), " ",
      ["na fila", "executando"].includes(r.status) ? btn("Cancelar", async () => { await api(`/api/mave/runs/${r.id}/cancel`, {}); loadMave(); }) : ""), "ações"]]));
}
async function decideFix(run, index, decision) {
  const txt = decision === "aprovar"
    ? "Aprovar esta correção? Ela será aplicada SOMENTE aos arquivos da proposta, numa nova execução, com reverificação, regressão e reversão automática se algo piorar."
    : "Rejeitar esta proposta? Nada será alterado e a rejeição fica registrada na memória do projeto.";
  if (!confirm(txt)) return;
  const d = await api(`/api/mave/runs/${run}/fixes/${index}/decide`, { decision });
  if (!d.ok) return msg($("#mvmsg"), d, "");
  msg($("#mvmsg"), { ok: true }, decision === "aprovar" ? `Aprovada: execução #${d.result.run_id} iniciada só com os arquivos da proposta.` : "Proposta rejeitada e registrada.");
  await Promise.all([loadMave(), loadMaveDash()]);
  if (decision === "aprovar") await followRun(d.result.run_id); else showMave(run);
}
async function loadMaveDash() {  // aria-busy enquanto carrega: leitores de tela e testes sabem quando o painel está estável
  const box = $("#mvdash"); box.setAttribute("aria-busy", "true");
  try { await renderMaveDash(); } finally { box.removeAttribute("aria-busy"); }
}
async function renderMaveDash() {
  const d = await api("/api/mave/overview"); if (!d.ok) return;
  const o = d.overview, t = o.totals, fmt = (m) => Object.entries(m).map(([k, v]) => `${k}: ${v}`).join(" · ") || "nenhuma";
  $("#mvdashcards").replaceChildren(...[["Projetos", String(o.projects.length)], ["Execuções", String(t["execuções"])],
    ["Em andamento", String(t["em andamento"])], ["Hipóteses (últimas execuções)", String(t["hipóteses"])],
    ["Propostas pendentes", String(o.pending_proposals.length)], ["Alertas", String(o.alerts.length)]]
    .map(([a, b]) => el("div", { class: "card" }, el("b", { textContent: a }), b)),
    el("p", { class: "note", textContent: `Verificações (última execução de cada projeto): ${fmt(t["verificações"])}. Correções: ${fmt(t["correções"])}.` }));
  $("#mvdashalerts").replaceChildren(...(o.alerts.length ? o.alerts.map((a) => el("p", { class: "err", role: "alert" },
    `⚠ [${a.level}] ${a.text} `, ...(a.run ? [btn("Ver relatório", () => showMave(a.run))] : [])))
    : [el("p", { class: "okmsg", textContent: "Sem alertas." })]));
  $("#mvdashprojects").replaceChildren(table(o.projects, [["name", "projeto"], [(p) => p.run ? `#${p.run} ${p.status}` : p.status, "última execução"],
    [(p) => p.version || "—", "versão"], [(p) => p.counts ? fmt(p.counts) : "—", "resultados"],
    [(p) => p.run ? btn("Relatório", () => showMave(p.run)) : "—", "ações"]]));
  $("#mvdashpending").replaceChildren(o.pending_proposals.length ? table(o.pending_proposals, [["project", "projeto"], [(x) => "#" + x.run, "execução"],
    ["check", "verificação"], ["files", "arquivos"], ["reason", "motivo"],
    [(x) => el("span", {}, btn("Ver diff e impacto", () => showMave(x.run)), " ", btn("Aprovar", () => decideFix(x.run, x.index, "aprovar")), " ",
      btn("Rejeitar", () => decideFix(x.run, x.index, "rejeitar"))), "decisão"]]) : el("p", { class: "note", textContent: "Nenhuma proposta pendente." }));
  $("#mvdashdecided").replaceChildren(o.decisions.length ? table(o.decisions, [["project", "projeto"], [(x) => "#" + x.run, "execução"], ["check", "verificação"],
    ["files", "arquivos"], ["decision", "decisão"], [(x) => x.new_run ? btn(`Execução #${x.new_run}`, () => showMave(x.new_run)) : "—", "resultado"]])
    : el("p", { class: "note", textContent: "Nenhuma decisão registrada." }));
  $("#mvdashint").replaceChildren(o.integrations.length ? table(o.integrations, [["provider", "provedor"], ["label", "conexão"], ["status", "estado"],
    [(c) => c.real ? "endereço oficial" : "endereço próprio (não conta como real)", "tipo"]]) : el("p", { class: "note", textContent: "Nenhuma conexão de provedor cadastrada." }));
}
$("#mvdashload").addEventListener("click", loadMaveDash);
async function showMave(id) {
  const d = await api(`/api/mave/runs/${id}`); if (!d.ok) return msg($("#mvmsg"), d, "");
  const r = d.run, rep = r.report, box = $("#mvreport"); box.hidden = false;
  if (!rep) return box.replaceChildren(el("p", { textContent: `Execução #${r.id}: ${r.status} — ${r.progress || ""}` }));
  const counts = Object.entries(rep.counts_by_status).map(([k, v]) => `${k}: ${v}`).join(" · ");
  box.replaceChildren(el("h3", { textContent: `Relatório #${r.id} — ${rep.project} (versão ${rep.version || "sem git"})` }),
    el("p", { class: "note", textContent: `Objetivo: ${rep.objective} · ${counts} · gasto US$ ${rep.spent_usd} · conferência independente: ${rep.independent_report_check === "ok" ? "ok" : rep.independent_report_check.join("; ")}` }),
    table(rep.results, [["title", "verificação"], ["level", "nível de prova"],
      [(x) => el("b", { class: MVOK.includes(x.status) ? "okmsg" : x.status === "REPROVADO" ? "err" : "", textContent: x.status }), "estado"],
      ["detail", "detalhe"], [(x) => (x.evidence ? `${x.evidence.command.slice(0, 60)} · saída sha256 ${x.evidence.output_sha256.slice(0, 10)}` : "—"), "evidência"]]),
    el("p", { class: "note", textContent: `MAVE ${rep.mave_version || "1"} · versão examinada: ${rep.version} · permissões: ${Object.entries(rep.permissions || {}).map(([k, v]) => `${k}=${v}`).join(", ")}` }),
    ...(rep.plan_detail && rep.plan_detail.uncertainty ? [el("p", { class: "err", textContent: "Incerteza: " + rep.plan_detail.uncertainty })] : []),
    ...(rep.architecture ? [el("h4", { textContent: "Arquitetura (do código, com origem rastreável)" }),
      el("p", { class: "note", textContent: `${rep.architecture.modules} módulos · ${rep.architecture.test_modules} de teste · ${rep.architecture.edges} dependências internas · ciclos na carga: ${rep.architecture.cycles.length} · módulos sem teste que os exercite: ${rep.architecture.untested_modules} · mais dependidos: ${rep.architecture.most_depended.slice(0, 5).map(([m, n]) => `${m} (${n})`).join(", ")} · ${rep.architecture.limitations}` })] : []),
    ...(rep.architecture_other_languages ? [el("h4", { textContent: "Outras linguagens (leitura textual, não AST)" }),
      el("p", { class: "note", textContent: `${rep.architecture_other_languages.files} arquivos · ${Object.entries(rep.architecture_other_languages.languages).map(([l, n]) => `${l}: ${n}`).join(", ")} · ${rep.architecture_other_languages.edges} dependências internas (${rep.architecture_other_languages.dynamic_edges} dinâmicas) · importações com caminho calculado, não resolvidas: ${rep.architecture_other_languages.unresolved_dynamic} · ciclos: ${rep.architecture_other_languages.cycles.length} · ${rep.architecture_other_languages.limitations}` })] : []),
    ...(rep.ecosystems && Object.keys(rep.ecosystems.ecosystems || {}).length ? [el("h4", { textContent: "Ecossistemas de dependências" }),
      el("p", { class: "note", textContent: `${Object.entries(rep.ecosystems.ecosystems).map(([k, v]) => `${k} (${[...v.manifests, ...v.locks].join(", ")})`).join(" · ")} · instalação reproduzível: ${rep.ecosystems.reproducible_install ? "sim" : "não"} · não verificado: ${rep.ecosystems.not_verified.join("; ")}` }),
      ...(rep.ecosystems.findings.length ? [table(rep.ecosystems.findings, [["severity", "gravidade"], ["finding", "achado"], ["evidence", "evidência"], ["fix", "como resolver"]])] : [])] : []),
    ...((rep.issues || []).length ? [el("h4", { textContent: "Diagnóstico (hipóteses com evidência — não são fatos confirmados)" }),
      table(rep.issues, [["status", "estado"], ["description", "problema"], ["probable_cause", "causa provável"], ["confidence", "confiança"],
        [(i) => i.location ? `${i.location}${i.component ? " (" + i.component + ")" : ""}` : "—", "local"], [(i) => i.affected_count, "testes afetados"],
        [(i) => (i.proof_needed || []).join("; "), "como comprovar"], [(i) => i.memory || "", "memória"]])] : []),
    ...(rep.fixes.length ? [el("h4", { textContent: "Correções" }), ...rep.fixes.map((f, fi) => el("div", {},
      el("p", { textContent: `${f.check}: ${f.state}${f.reason ? " — " + f.reason : ""}` }),
      ...(f.decision ? [el("p", { class: "note", textContent: `Decisão: ${f.decision.decision}${f.decision.run ? ` → execução #${f.decision.run}` : ""} (${new Date(f.decision.at * 1000).toLocaleString()})` })]
        : f.state === "AGUARDANDO AUTORIZAÇÃO" && f.proposal_files ? [el("p", {}, btn("Aprovar só estes arquivos", () => decideFix(r.id, fi, "aprovar")), " ",
          btn("Rejeitar", () => decideFix(r.id, fi, "rejeitar")))] : []),
      ...(f.approved_scope ? [el("p", { class: "note", textContent: `Escopo aprovado na execução #${f.approved_scope.from_run}: ${f.approved_scope.files.length} arquivo(s); fora do escopo, não tocados: ${f.approved_scope.outside_scope_skipped.length}` })] : []),
      el("pre", { className: "answer", textContent: `${f.command}\napontados: ${f.flagged_files ?? "?"} · aplicados: ${(f.files || []).join(", ") || "nenhum"}\n` +
        Object.entries(f.excluded || {}).map(([k, v]) => `excluídos — ${k}: ${v.length ? v.slice(0, 10).join(", ") + (v.length > 10 ? ` … (+${v.length - 10})` : "") : "nenhum"}`).join("\n") +
        (f.proposal_files ? `\nPROPOSTA (não aplicada): ${f.proposal_files.length} arquivos — ${f.proposal_files.slice(0, 10).join(", ")}` : "") +
        (f.impact && f.impact.length ? `\nimpacto: ${f.impact.map((x) => `${x.module}: risco ${x.risk} (${x.risk_reason})`).join("; ")}` : "") +
        (f.diff ? `\n\n${f.diff.slice(0, 4000)}` : "") })))] : []),
    ...(rep.pending.length ? [el("h4", { textContent: "Pendências" }), el("ul", {}, ...rep.pending.map((p) => el("li", { textContent: p })))] : []),
    btn("Baixar relatório (JSON)", () => { const a = el("a", { href: URL.createObjectURL(new Blob([JSON.stringify(rep, null, 2)], { type: "application/json" })), download: `mave-${r.id}.json` }); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000); }));
  box.scrollIntoView();
}
$("#mvkload").addEventListener("click", async () => {
  const pid = $("#mvkproj").value; if (!pid) return;
  const d = await api(`/api/mave/projects/${pid}/knowledge`); if (!d.ok) return msg($("#mvmsg"), d, "");
  $("#mvknow").replaceChildren(table(d.knowledge, [["kind", "tipo"], ["summary", "registro"], ["confidence", "confiança"], ["seen", "vezes"],
    [(k) => "#" + (k.evidence_run || "?"), "evidência"], ["status", "estado"],
    [(k) => k.status === "ativo" ? btn("Invalidar", async () => { if (!confirm("Marcar este registro da memória como obsoleto? Ele deixa de ser mostrado como contexto.")) return; const r = await api(`/api/mave/knowledge/${k.id}/invalidate`, {}); if (!r.ok) return msg($("#mvmsg"), r, ""); $("#mvkload").click(); }) : "—", "ações"]]));
});
$("#mvproj").addEventListener("submit", async (ev) => { ev.preventDefault(); const f = form(ev.target);
  f.allow_exec = ev.target.allow_exec.checked; f.allow_fix = ev.target.allow_fix.checked; f.allow_net = ev.target.allow_net.checked;
  f.allow_install = ev.target.allow_install.checked; f.max_fix_files = +f.max_fix_files || 20;
  const d = await api("/api/mave/projects", f); msg($("#mvmsg"), d, d.ok ? `Projeto "${d.project.name}" cadastrado.` : ""); loadMave(); });
$("#mvsecret").addEventListener("submit", async (ev) => { ev.preventDefault(); const f = form(ev.target);
  const d = await api("/api/mave/secrets", { name: f.name, value: f.value, project_id: f.project_id || null });
  if (d.ok) ev.target.value.value = ""; msg($("#mvmsg"), d, d.ok ? `Credencial ${d.secret.name} guardada cifrada.` : ""); loadMave(); });
$("#mvrun").addEventListener("submit", async (ev) => { ev.preventDefault(); const f = form(ev.target);
  const d = await api("/api/mave/runs", { project_id: +f.project_id, objective: f.objective });
  if (!d.ok) return msg($("#mvmsg"), d, "");
  msg($("#mvmsg"), d, `Validação #${d.run.run_id} iniciada. Acompanhe abaixo.`); $("#mvrunbtn").disabled = true;
  await followRun(d.run.run_id); $("#mvrunbtn").disabled = false; });
async function followRun(id) {  // acompanha até terminar (lista e painel atualizados) e abre o relatório
  $("#mvreport").setAttribute("aria-busy", "true");
  for (let i = 0; i < 1800; i++) { await new Promise((r) => setTimeout(r, 2000)); await loadMave();
    const r = MV.runs.find((x) => x.id === id); if (!r || !["na fila", "executando"].includes(r.status)) break; }
  $("#mvreport").removeAttribute("aria-busy");
  await loadMaveDash(); showMave(id);
}

let CREDS = [], USAGE = null, RUNS = [];
async function loadCreds() {
  const d = await api("/api/credentials"); CREDS = d.ok ? d.credentials : [];
  $("#creds").replaceChildren(table(CREDS, [["label", "nome"], ["provider_name", "provedor"], ["hint", "chave"],
    [(c) => el("span", { class: "pill " + (c.status === "conectada" ? "ok" : "bad"), textContent: c.status }), "estado"],
    ["status_detail", "detalhe"], [(c) => c.models.length, "modelos"],
    [(c) => el("span", {}, btn("Testar", async (e) => { e.target.disabled = true; e.target.textContent = "Testando…"; const d = await api(`/api/credentials/${c.id}/test`, {});
        $("#connmsg").className = "msg " + (d.ok && d.credential && d.credential.status === "conectada" ? "okmsg" : "err");
        $("#connmsg").textContent = d.ok ? `Teste de "${c.label}": ${d.credential.status} — ${d.credential.status_detail || ""}` : "Erro: " + d.error; refreshAll(); }), " ",
      btn("Trocar chave", async () => { const k = prompt(`Nova chave para "${c.label}" (a antiga só é substituída se a nova funcionar):`); if (k) { const d = await api(`/api/credentials/${c.id}/rotate`, { api_key: k }); alert(d.ok ? "Chave trocada." : "Erro: " + d.error); refreshAll(); } }), " ",
      btn("Remover", async () => { if (confirm(`Remover a conexão "${c.label}"? A chave cifrada será apagada.`)) { await api(`/api/credentials/${c.id}/delete`, {}); refreshAll(); } })), "ações"]]));
}
const btn = (t, fn) => { const b = el("button", { type: "button", class: "ghost", textContent: t }); b.addEventListener("click", fn); return b; };

const isAzure = () => String($("#prov").value || "").startsWith("azure");
$("#prov").addEventListener("change", () => { $("#azendpoint").hidden = !isAzure(); $("#azdeps").hidden = !isAzure(); });
function azMode(manual) {
  $("#azauto").hidden = manual; $("#azmanual").hidden = !manual;
  $("#azmodeauto").className = manual ? "ghost" : ""; $("#azmodemanual").className = manual ? "" : "ghost";
}
$("#azmodeauto").addEventListener("click", () => azMode(false));
$("#azmodemanual").addEventListener("click", () => azMode(true));
$("#azmanual").addEventListener("submit", async (ev) => {
  ev.preventDefault(); const f = form(ev.target);
  f.verify = !!ev.target.verify.checked; f.use_simulator = !!ev.target.use_simulator.checked;
  if (f.provider === "azure-foundry" && !f.deployments.trim()) return msg($("#azmsg"), { ok: false, error: "no Foundry, informe o nome da implantação" }, "");
  $("#azmsg").className = "msg"; $("#azmsg").textContent = "Validando endereço, chave e implantações…";
  const d = await api("/api/credentials", f);
  if (d.ok) ev.target.api_key.value = "";
  msg($("#azmsg"), { ok: d.ok && d.credential.status === "conectada", error: d.ok ? `${d.credential.status} — ${d.credential.status_detail}` : d.error },
    d.ok ? `Conectado: ${d.credential.status_detail}` : "");
  refreshAll();
});
async function loadAzure() {
  $("#azmansim").hidden = !META.simulator;
  const d = await api("/api/azure"); if (!d.ok) return;
  const a = d.azure;
  $("#azstate").textContent = !a.login_available ? "Login Microsoft não configurado neste servidor (veja docs/AZURE_INTEGRATION.md). Use a opção 2."
    : a.linked ? `Conta Microsoft conectada (última atualização ${new Date(a.linked_at * 1000).toLocaleString()}).` : "Conta Microsoft não conectada.";
  $("#azlogin").disabled = !a.login_available; $("#azdiscover").disabled = !a.linked; $("#azunlink").disabled = !a.linked;
}
$("#azlogin").addEventListener("click", async () => {
  const d = await api("/api/azure/login", {});
  if (!d.ok) return msg($("#azmsg"), d, "");
  const link = el("a", { href: d.login.verification_uri, target: "_blank", rel: "noopener", textContent: d.login.verification_uri });
  $("#azmsg").className = "msg"; $("#azmsg").replaceChildren("1) Abra ", link, " 2) digite o código ", el("b", { textContent: d.login.user_code }),
    " 3) entre e autorize. Esperando…");
  for (let i = 0; i < 180; i++) {
    await new Promise((r) => setTimeout(r, Math.max(5, d.login.interval || 5) * 1000));
    const p = await api("/api/azure/poll", {});
    if (!p.ok) return msg($("#azmsg"), p, "");
    if (p.result.state === "conectado") { msg($("#azmsg"), { ok: true }, "Conta Microsoft conectada. Toque em Descobrir recursos."); return loadAzure(); }
  }
});
$("#azdiscover").addEventListener("click", async () => {
  $("#azmsg").className = "msg"; $("#azmsg").textContent = "Consultando sua conta Azure…";
  const d = await api("/api/azure/discover", {});
  if (!d.ok) return msg($("#azmsg"), d, "");
  msg($("#azmsg"), { ok: true }, `${d.resources.length} recurso(s) de IA encontrado(s).`);
  $("#azres").replaceChildren(table(d.resources, [["name", "recurso"], ["kind", "tipo"], ["location", "região"],
    [(r) => r.deployments.map((x) => x.error ? "erro: " + x.error : `${x.name} (${x.model || "?"} ${x.version || ""}, ${x.state || "?"})`).join("; ") || "nenhuma implantação", "implantações"],
    [(r) => (r.connected.length ? "conectado (catálogo atualizado)" : "não conectado"), "estado"],
    [(r) => el("span", {}, ...Object.keys(r.endpoints).map((prov) => btn(prov === "azure-openai" ? "Conectar (Azure OpenAI)" : "Conectar (AI Foundry)", async (e) => {
      e.target.disabled = true; const c = await api("/api/azure/connect", { resource_id: r.id, provider: prov });
      msg($("#azmsg"), c, c.ok ? `Conectado: ${c.credential.label} — ${c.credential.status_detail}` : ""); refreshAll(); }))), "ações"]]));
});
$("#azunlink").addEventListener("click", async () => {
  if (!confirm("Desconectar a conta Microsoft? As conexões já cadastradas continuam; para cortar o acesso de vez, revogue também em myapplications.microsoft.com.")) return;
  const d = await api("/api/azure/unlink", {}); msg($("#azmsg"), d, "Conta Microsoft desconectada."); loadAzure(); $("#azres").replaceChildren();
});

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
  if (!m) return msg($("#pricemsg"), { ok: false, error: "nenhum modelo: conecte um provedor primeiro" }, "");
  const d = await api("/api/prices", { provider: m.provider, model: m.model, in_per_1m: f.in_per_1m, out_per_1m: f.out_per_1m });
  msg($("#pricemsg"), d, "Preço salvo."); loadModels();
});

function picked() {
  return [...document.querySelectorAll(".pickrow")].filter((r) => r.querySelector(".pk").checked).map((r) => {
    const m = MODELS[+r.querySelector(".pk").value]; const role = r.querySelector(".role").value.trim();
    return { credential_id: m.credential_id, model: m.model, ...(role ? { role } : {}) };
  });
}
$("#mode").addEventListener("change", () => {
  const v = $("#mode").value, t = v === "team", a = v === "auto";
  $("#teamwrap").hidden = !t; $("#picker").hidden = t || a; $("#autowrap").hidden = !a; $("#conswrap").hidden = a;
});

$("#runform").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const f = form(ev.target); const out = $("#runout"); out.hidden = false;
  const body = { mode: f.mode, prompt: f.prompt, max_tokens: +f.max_tokens || 512, confirm_unknown_cost: !!ev.target.confirm_unknown_cost.checked };
  if (f.mode === "team") body.team_id = f.team_id;
  else if (f.mode === "auto") body.auto = { strategy: f.strategy, n: +f.n || 2, then: f.then, ...(+f.explore > 0 ? { explore: +f.explore } : {}), ...(ev.target.ucb.checked ? { ucb: 0.2 } : {}), ...(f.tag ? { tag: f.tag.trim().toLowerCase() } : {}) };
  else body.targets = picked();
  // validação antes de enviar, com o que fazer (antes: "escolha de 1 a 6 modelos" vindo do servidor)
  const hint = !MODELS.length ? "Nenhum modelo disponível: conecte um provedor em Conexões primeiro."
    : (body.targets && !body.targets.length) ? "Marque pelo menos um modelo na lista “Modelos” acima."
    : (f.mode === "single" && body.targets.length > 1) ? "O modo Individual usa um modelo só: desmarque os outros ou escolha Paralelo."
    : (["parallel", "review", "consolidate"].includes(f.mode) && body.targets.length < 2) ? "Este modo compara modelos: marque pelo menos 2 (podem ser do mesmo provedor) ou escolha Individual."
    : (f.mode === "team" && !f.team_id) ? "Nenhuma equipe salva: crie uma em Equipes." : "";
  if (hint) { out.replaceChildren(el("p", { class: "err", role: "alert", textContent: hint })); return; }
  if (f.project_id) { body.project_id = +f.project_id; body.use_memory = !!ev.target.use_memory.checked; body.remember = !!ev.target.remember.checked; }
  if (f.consolidator !== "" && f.consolidator !== undefined && MODELS[+f.consolidator]) { const m = MODELS[+f.consolidator]; body.consolidator = { credential_id: m.credential_id, model: m.model, role: "consolidador" }; }
  $("#runbtn").disabled = true; out.replaceChildren(el("p", { class: "muted", textContent: "Enviando…" }));
  const d = await runJob("/api/jobs", body, out); $("#runbtn").disabled = false;
  if (!d.ok) {
    const parts = [el("p", { class: "err", role: "alert", textContent: "Erro: " + d.error + (d.request_id ? ` (código ${d.request_id})` : "") })];
    if (d.needs_confirmation && d.detail && d.detail.unknown_price) {
      parts.push(el("p", { textContent: "Modelos sem preço cadastrado: " + d.detail.unknown_price.join(", ") +
        ". O MAESTRO não inventa preços: cadastre o preço do seu contrato em Modelos, ou execute aceitando que o custo destes fique desconhecido." }),
        btn("Executar mesmo assim (custo desconhecido)", () => { ev.target.confirm_unknown_cost.checked = true; ev.target.requestSubmit(); }));
    }
    out.replaceChildren(...parts);
    return;
  }
  renderRun(out, d.run); refreshAll();
});

// Execução em segundo plano: mostra o texto chegando (streaming) e permite cancelar.
async function runJob(path, body, out) {
  const start = await api(path, body);
  if (!start.ok) return start;
  const jid = start.job.id;
  const cancel = btn("Cancelar execução", async () => { cancel.disabled = true; cancel.textContent = "Cancelando…"; await api(`/api/jobs/${jid}/cancel`, {}); });
  const live = el("div", { class: "live", ariaLive: "polite" });
  out.replaceChildren(el("p", { class: "note", textContent: "Respostas chegando ao vivo. Cancelar interrompe o recebimento; o provedor pode ainda cobrar o que já processou." }), cancel, live);
  for (;;) {
    await new Promise((r) => setTimeout(r, 400));
    const j = await api(`/api/jobs/${jid}`);
    if (!j.ok) return j;
    live.replaceChildren(...j.job.streams.map((s) => el("div", { class: "panel" }, el("h4", { textContent: `${s.step} — ${s.label}` }), el("pre", { className: "answer", textContent: s.text || "…" }))));
    if (j.job.finished) {
      if (j.job.result) return { ok: true, run: j.job.result };
      return { ok: false, error: j.job.error || j.job.status, ...(j.job.error_detail || {}) };
    }
  }
}

function renderRun(out, r) {
  const parts = [el("h3", { textContent: `Execução #${r.run_id} · ${r.mode}${r.team ? " · " + r.team : ""} · ${r.status || ""} · ${r.elapsed_s}s` })];
  if (r.routing) parts.push(el("h3", { textContent: `Roteamento automático (${r.routing.strategy})` }),
    table(r.routing.chosen, [["credential", "conexão"], ["model", "modelo"], ["score", "pontuação"],
      [(c) => Object.entries(c.sources).map(([k, v]) => `${k}: ${v}`).join(" · "), "de onde vêm os dados"]]),
    r.routing.excluded.length ? el("p", { class: "note", textContent: "Excluídos: " + r.routing.excluded.map((e) => `${e.model} (${e.reason})`).join("; ") }) : null,
    el("p", { class: "note", textContent: r.routing.note }));
  if (r.memory_used && r.memory_used.length) parts.push(el("p", { class: "note", textContent: "Memória usada: " + r.memory_used.map((m) => `#${m.id} (${m.source})`).join(", ") }));
  if (r.failed_subtasks && r.failed_subtasks.length) parts.push(el("p", { class: "err", textContent: "Subtarefas com falha: " + r.failed_subtasks.join(", ") }));
  const card = (s) => el("div", { class: "panel" },
    el("h4", { textContent: `${s.step} — ${s.label}${s.role ? " (" + s.role + ")" : ""}` }),
    el("p", { class: "note", textContent: `estado: ${s.status} · ${s.latency_s}s · tokens ${fmt(s.tokens_in)}/${fmt(s.tokens_out)} · custo ${s.cost_usd == null ? "desconhecido" : "US$ " + s.cost_usd.toFixed(6)}` }),
    el("pre", { className: "answer", textContent: s.status === "ok" ? s.text : s.error }),
    s.status === "ok" && s.call_id ? el("span", { class: "row" }, el("span", { class: "note", textContent: "Esta resposta foi boa? (alimenta o roteador) " }),
      btn("👍", async (e) => { const d = await api("/api/ratings", { call_id: s.call_id, score: 1 }); e.target.textContent = d.ok ? "👍 registrado" : "erro"; }),
      btn("👎", async (e) => { const d = await api("/api/ratings", { call_id: s.call_id, score: 0 }); e.target.textContent = d.ok ? "👎 registrado" : "erro"; })) : null);
  parts.push(...r.steps.map(card));
  if (r.comparison) parts.push(el("h3", { textContent: "Comparação automática (sem IA)" }), el("p", { textContent: r.comparison.verdict }),
    table(r.comparison.pairs, [["a", "A"], ["b", "B"], ["similarity", "similaridade"], [(p) => p.numbers_only_in_a.join(" "), "números só em A"], [(p) => p.numbers_only_in_b.join(" "), "números só em B"]]),
    el("p", { class: "note", textContent: r.comparison.method }));
  if (r.reviews && r.reviews.length) parts.push(el("h3", { textContent: "Revisão cruzada" }), ...r.reviews.map(card));
  if (r.consolidated) parts.push(el("h3", { textContent: "Consolidação" }), card(r.consolidated));
  parts.push(btn("Baixar resultado (.md)", () => {
    const L = [`# Execução #${r.run_id} — ${r.mode} — ${r.status || ""}`, "", `Tempo: ${r.elapsed_s}s · custo conhecido: US$ ${r.cost.known_usd}`
      + ` · chamadas sem custo calculável: ${r.cost.calls_without_cost}`, ""];
    const sec = (title, s) => L.push(`## ${title}: ${s.label}${s.role ? " (" + s.role + ")" : ""}`, "",
      `estado ${s.status} · ${s.latency_s}s · tokens ${fmt(s.tokens_in)}/${fmt(s.tokens_out)} · custo ${s.cost_usd == null ? "desconhecido" : "US$ " + s.cost_usd.toFixed(6)}`,
      "", s.status === "ok" ? s.text : "Erro: " + s.error, "");
    r.steps.forEach((s) => sec(s.step, s));
    if (r.comparison) L.push("## Comparação automática (sem IA)", "", r.comparison.verdict, "", r.comparison.method, "");
    (r.reviews || []).forEach((s) => sec("revisão", s));
    if (r.consolidated) sec("consolidação", r.consolidated);
    L.push("---", "Exportado do MAESTRO (local). Sem chaves de API. Respostas de modelos: confira antes de usar.");
    const a = el("a", { href: URL.createObjectURL(new Blob([L.join("\n")], { type: "text/markdown" })), download: `maestro-execucao-${r.run_id}.md` });
    a.click();
  }));
  parts.push(el("p", { class: "note", textContent: `Custo conhecido: US$ ${r.cost.known_usd} · chamadas sem custo calculável: ${r.cost.calls_without_cost}. ${r.cost.note}` }));
  out.replaceChildren(...parts.filter((x) => x !== null && x !== undefined));  // antes: nulos viravam o texto “null”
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
  $("#firstrun").hidden = ok >= 2;
  const k = [["Conexões ativas", `${ok} de ${CREDS.length}`], ["Modelos acessíveis", String(MODELS.length)], ["Equipes", String(TEAMS.length)],
    ["Execuções", String(RUNS.length)], ["Gasto 24 h (calculado)", USAGE ? "US$ " + USAGE.spent_24h_usd : "—"]];
  $("#kpis").replaceChildren(...k.map(([a, b]) => el("div", { class: "card" }, el("b", { textContent: a }), b)));
}
// -- planos ---------------------------------------------------------------------------------------
$("#planform").addEventListener("submit", async (ev) => {
  ev.preventDefault(); const f = form(ev.target); const out = $("#planout"); out.hidden = false;
  out.replaceChildren(el("p", { class: "muted", textContent: "Pedindo um plano ao modelo de maior qualidade observada…" }));
  const d = await api("/api/plans", { prompt: f.prompt, confirm_unknown_cost: !!ev.target.confirm_unknown_cost.checked });
  if (!d.ok) return out.replaceChildren(el("p", { class: "err", textContent: "Erro: " + d.error }));
  const ta = el("textarea", { rows: 12, value: JSON.stringify(d.proposal.plan, null, 2), spellcheck: false, ariaLabel: "plano editável" });
  const go = btn("Aprovar e executar", async () => {
    let plan; try { plan = JSON.parse(ta.value); } catch { return alert("JSON inválido"); }
    go.disabled = true; const o0 = $("#runout"); o0.hidden = false; location.hash = "orquestrador";
    const r = await runJob(`/api/plans/${d.proposal.plan_id}/execute`, { plan, background: true, confirm_unknown_cost: !!ev.target.confirm_unknown_cost.checked }, o0);
    go.disabled = false;
    if (!r.ok) return out.append(el("p", { class: "err", textContent: "Erro: " + r.error }));
    const o = $("#runout"); o.hidden = false; renderRun(o, r.run); location.hash = "orquestrador"; refreshAll();
  });
  out.replaceChildren(el("h3", { textContent: `Plano #${d.proposal.plan_id} — ordem: ` + d.proposal.levels.map((l) => l.join(" + ")).join(" → ") }),
    el("p", { class: "note", textContent: "Revise ou edite (as edições passam pela mesma validação) e aprove." }), ta, go);
});

// -- workflows ------------------------------------------------------------------------------------
let WFS = [];
const WF_EXAMPLE = () => ({ max_steps: 12, steps: [
  { id: "rascunho", type: "model", target: "auto", role: "redator", prompt: "Escreva uma resposta para: {input}" },
  { id: "revisao", type: "model", target: "auto", role: "revisor", prompt: "Revise criticamente. Se estiver bom, escreva APROVADO.\n{steps.rascunho}" },
  { id: "checa", type: "condition", check: { step: "revisao", op: "contains", value: "APROVADO" }, then: "humano", else: "rascunho" },
  { id: "humano", type: "approval", message: "O texto pode ser entregue?" },
  { id: "fim", type: "end" }] });
$("#wftpl").addEventListener("click", () => { $("#wfspec").value = JSON.stringify(WF_EXAMPLE(), null, 2); });
$("#wfform").addEventListener("submit", async (ev) => {
  ev.preventDefault(); const f = form(ev.target); let spec;
  try { spec = JSON.parse(f.spec); } catch { return msg($("#wfmsg"), { ok: false, error: "JSON inválido" }, ""); }
  const d = await api("/api/workflows", { name: f.name, spec }); msg($("#wfmsg"), d, "Workflow salvo."); loadWorkflows();
});
async function loadWorkflows() {
  const d = await api("/api/workflows"); WFS = d.ok ? d.workflows : [];
  $("#wflist").replaceChildren(table(WFS, [["name", "workflow"], [(w) => w.spec.steps.map((s) => `${s.id}(${s.type})`).join(" → "), "etapas"],
    [(w) => el("span", {}, btn("Executar", async () => { const inp = prompt("Entrada do workflow:"); if (!inp) return;
      const r = await api(`/api/workflows/${w.id}/run`, { input: inp, background: true,
        confirm_unknown_cost: confirm("Algum modelo pode não ter preço cadastrado (custo desconhecido).\nOK = executar mesmo assim · Cancelar = só executar se todos tiverem preço") });
      msg($("#wfmsg"), r, r.ok ? `Execução #${r.run.id} em andamento… (acompanhe em “Execuções de workflows” abaixo)` : "");
      if (r.ok && r.run.job_id) {
        let j = null;
        for (let i = 0; i < 600; i++) { await new Promise((x) => setTimeout(x, 500)); j = await api(`/api/jobs/${r.run.job_id}`); if (!j.ok || j.job.finished) break; loadWorkflows(); }
        const rr = await api("/api/workflow-runs"); const run = rr.ok ? rr.runs.find((x) => x.id === r.run.id) : null;
        if (run) msg($("#wfmsg"), { ok: !/falh|erro/.test(run.status) , error: `execução #${run.id}: ${run.status}` }, `Execução #${run.id}: ${run.status}`);
      }
      loadWorkflows(); }), " ",
      btn("Editar", () => { $("#wfform").name.value = w.name; $("#wfspec").value = JSON.stringify(w.spec, null, 2); location.hash = "workflows"; }), " ",
      btn("Duplicar", async () => { await api(`/api/workflows/${w.id}/duplicate`, {}); loadWorkflows(); }), " ",
      btn("Remover", async () => { if (confirm(`Remover "${w.name}"?`)) { await api(`/api/workflows/${w.id}/delete`, {}); loadWorkflows(); } })), "ações"]]));
  const rr = await api("/api/workflow-runs");
  $("#wfruns").replaceChildren(el("h3", { textContent: "Execuções de workflows" }), table(rr.ok ? rr.runs : [], [["id", "#"], ["workflow_id", "workflow"], ["status", "estado"],
    [(r) => r.log.map((l) => `${l.step || "-"}: ${l.result}`).join(" | "), "rastro"],
    [(r) => r.status === "aguardando aprovação" ? el("span", {}, btn("Aprovar", async () => { await api(`/api/workflow-runs/${r.id}/approve`, {}); loadWorkflows(); }), " ",
      btn("Rejeitar", async () => { await api(`/api/workflow-runs/${r.id}/reject`, {}); loadWorkflows(); }))
      : r.status === "interrompida" ? btn("Retomar", async () => { const x = await api(`/api/workflow-runs/${r.id}/resume`, {}); msg($("#wfmsg"), x, x.ok ? `Retomada: ${x.run.status}` : ""); loadWorkflows(); }) : "—", "decisão"]]));
}

// -- projetos e memória ------------------------------------------------------------------------------
let PROJS = [];
async function loadProjects() {
  const d = await api("/api/projects"); PROJS = d.ok ? d.projects : [];
  const opts = PROJS.map((p) => el("option", { value: String(p.id), textContent: p.name }));
  $("#projsel").replaceChildren(el("option", { value: "", textContent: "nenhum" }), ...opts.map((o) => o.cloneNode(true)));
  $("#memproj").replaceChildren(...opts);
  $("#projlist").replaceChildren(table(PROJS, [["name", "projeto"], ["memories", "itens"], [(p) => p.retention_days ? p.retention_days + " dias" : "sem expiração", "retenção"],
    [(p) => el("span", {}, btn("Ver memória", () => showMem(p.id)), " ", btn("Remover", async () => { if (confirm(`Remover o projeto "${p.name}" e toda a sua memória?`)) { await api(`/api/projects/${p.id}/delete`, {}); loadProjects(); } })), "ações"]]));
}
async function showMem(pid) {
  const d = await api(`/api/projects/${pid}/memories`);
  $("#memlist").replaceChildren(table(d.ok ? d.memories : [], [["id", "#"], ["source", "origem"], [(m) => new Date(m.created * 1000).toLocaleString(), "quando"],
    [(m) => m.text.slice(0, 300), "texto"], [(m) => btn("Apagar", async () => { await api(`/api/memories/${m.id}/delete`, {}); showMem(pid); loadProjects(); }), "ações"]]));
}
$("#projform").addEventListener("submit", async (ev) => { ev.preventDefault(); const f = form(ev.target);
  const d = await api("/api/projects", { name: f.name, retention_days: f.retention_days || null }); msg($("#memmsg"), d, "Projeto criado."); loadProjects(); });
$("#memform").addEventListener("submit", async (ev) => { ev.preventDefault(); const f = form(ev.target);
  const d = await api(`/api/projects/${f.project}/memories`, { text: f.text }); msg($("#memmsg"), d, "Nota guardada."); if (d.ok) ev.target.text.value = ""; showMem(f.project); loadProjects(); });

// -- conta -------------------------------------------------------------------------------------------
async function loadAccount() {
  const me = await api("/api/me"); if (!me.ok) return;
  $("#totpstate").textContent = me.user.totp_enabled ? "2FA ATIVO nesta conta." : "2FA desativado.";
}
$("#pwform").addEventListener("submit", async (ev) => { ev.preventDefault(); const d = await api("/api/account/password", form(ev.target));
  msg(ev.target.querySelector(".msg"), d, "Senha trocada. Entre de novo."); if (d.ok) show(null); });
$("#totpbegin").addEventListener("click", async () => { const d = await api("/api/account/totp/begin", {});
  $("#totpsecret").textContent = d.ok ? `Cadastre no aplicativo autenticador. Segredo: ${d.totp.secret}  ·  URI: ${d.totp.uri}` : "Erro: " + d.error; });
$("#totpform").addEventListener("submit", async (ev) => { ev.preventDefault(); const d = await api("/api/account/totp/enable", form(ev.target));
  msg($("#totpmsg"), d, "2FA ativado."); $("#totpsecret").textContent = ""; loadAccount(); });
$("#logoutall").addEventListener("click", async () => { await api("/api/account/logout-all", {}); show(null); });
$("#export").addEventListener("click", async () => { const d = await api("/api/account/export");
  if (!d.ok) return alert("Erro: " + d.error);
  const a = el("a", { href: URL.createObjectURL(new Blob([JSON.stringify(d.export, null, 2)], { type: "application/json" })), download: "maestro-export.json" }); a.click(); });
$("#delform").addEventListener("submit", async (ev) => { ev.preventDefault();
  if (!confirm("Excluir a conta e TODOS os dados? Não há como desfazer.")) return;
  const d = await api("/api/account/delete", form(ev.target)); msg(ev.target.querySelector(".msg"), d, "Conta excluída."); if (d.ok) show(null); });
boot();

// -- Centro de Autonomia (MACS) ------------------------------------------------------------------------------------
// Cada botão chama uma rota real de /api/autonomy; nada aqui decide permissões: o servidor decide e audita.
const AC_STATUS = { pendente: "pendente", aprovada: "aprovada", negada: "negada", usada: "usada", revogada: "revogada", expirada: "expirada" };
async function loadAutonomy() {
  const d = await api("/api/autonomy"); if (!d.ok) return;
  const a = d.autonomy, p = a.profile;
  $("#acstate").className = "msg " + (a.halted ? "err" : "okmsg");
  $("#acstate").textContent = a.halted ? `Interrupção de emergência ATIVA: ${a.halted.reason}` : `Nível ${p.level} — ${a.levels[p.level]}`;
  $("#acresume").hidden = !a.halted;
  $("#aclevelsel").replaceChildren(...Object.entries(a.levels).map(([k, v]) => el("option", { value: k, textContent: `${k} — ${v}`, selected: Number(k) === p.level })));
  const cats = Object.entries(a.categories).map(([c, v]) => ({ c, ...v, forbidden: p.forbid.includes(c), rule: p.approval[c] || "" }));
  $("#acprofile").replaceChildren(table(cats, [["c", "categoria"], ["min_level", "nível mínimo"],
    [(r) => r.forbidden ? "PROIBIDA" : r.mandatory ? "aprovação obrigatória" : r.rule === "always" ? "sempre pedir aprovação" : r.rule === "auto" ? "sem aprovação" : r.approval ? "aprovação (padrão)" : "conforme o nível", "regra"]]));
  $("#actools").replaceChildren(table(Object.entries(a.tools).map(([n, t]) => ({ n, ...t, scopes: p.tools[n] })), [["n", "ferramenta"], ["category", "categoria"], ["description", "o que faz"],
    [(t) => t.real ? t.integration : `${t.integration} (sem conector)`, "integração"],
    [(t) => t.always_allowed ? "interna" : t.scopes ? t.scopes.join(", ") : "não autorizada", "escopo"],
    [(t) => t.always_allowed ? "" : t.scopes ? btn("Revogar", async () => { const q = structuredClone(p); delete q.tools[t.n]; await api("/api/autonomy/profile", { profile: q }); loadAutonomy(); })
      : (t.real ? btn("Autorizar", async () => { const q = structuredClone(p); q.tools[t.n] = ["*"]; const r = await api("/api/autonomy/profile", { profile: q }); if (!r.ok) alert(r.error); loadAutonomy(); }) : ""), "ações"]]));
  $("#acapprovals").replaceChildren(table(a.approvals, [["tool", "ferramenta"], ["resource", "recurso"], [(x) => JSON.stringify(x.args).slice(0, 200), "argumentos"],
    [(x) => new Date(x.expires * 1000).toLocaleString(), "vale até"],
    [(x) => el("span", {}, btn("Aprovar", () => acDecide(x.id, "approve")), " ", btn("Negar", () => acDecide(x.id, "deny"))), "ações"]]));
  $("#actasks").replaceChildren(table(a.tasks, [["id", "#"], ["objective", "objetivo"], ["status", "estado"],
    [(t) => el("span", {}, btn("Ver", () => acTask(t.id)), " ", btn("Executar", async () => { const r = await api(`/api/autonomy/tasks/${t.id}/run`, {}); if (!r.ok) alert(r.error); setTimeout(() => acTask(t.id), 800); }),
      " ", btn("Cancelar", async () => { await api(`/api/autonomy/tasks/${t.id}/cancel`, {}); loadAutonomy(); })), "ações"]]));
  $("#actaskproj").replaceChildren(el("option", { value: "", textContent: "nenhum" }), ...PROJS.map((x) => el("option", { value: String(x.id), textContent: x.name })));
  $("#acintegrity").textContent = a.audit.ok ? `Registro íntegro (${a.audit.entries} eventos encadeados).` : `REGISTRO ADULTERADO a partir do evento ${a.audit.broken_at}.`;
  const h = await api("/api/autonomy/history");
  $("#achistory").replaceChildren(table(h.ok ? h.history.slice(0, 50) : [], [[(x) => new Date(x.created * 1000).toLocaleString(), "quando"], ["action", "evento"],
    [(x) => JSON.stringify(x.detail).slice(0, 240), "detalhe"]]));
}
async function acDecide(id, how) { const r = await api(`/api/autonomy/approvals/${id}/${how}`, {}); if (!r.ok) alert(r.error); loadAutonomy(); }
async function acTask(id) {
  const d = await api(`/api/autonomy/tasks/${id}`); if (!d.ok) return;
  $("#actaskdetail").replaceChildren(el("h4", { textContent: `Tarefa #${id}: ${d.task.status}` }),
    table(d.task.steps, [["id", "etapa"], ["tool", "ferramenta"], ["status", "estado"], ["attempts", "tentativas"], [(s) => s.error || "", "motivo"]]),
    el("pre", { textContent: JSON.stringify(d.task.report || d.task.steps.map((s) => s.result), null, 2).slice(0, 20000) }));
  loadAutonomy();
}
$("#acrefresh").addEventListener("click", loadAutonomy);
$("#achalt").addEventListener("click", async () => { if (!confirm("Parar todas as operações autônomas agora?")) return; const r = await api("/api/autonomy/halt", { reason: "botão de emergência" }); if (!r.ok) alert(r.error); loadAutonomy(); });
$("#accmd").addEventListener("submit", async (ev) => { ev.preventDefault(); const f = form(ev.target);
  const d = await api("/api/autonomy/command", { text: f.text }); msg(ev.target.querySelector(".msg"), d, "Comando interpretado.");
  if (!d.ok) return;
  const i = d.interpretation, box = $("#acinterp");
  box.replaceChildren(
    el("p", {}, `Aplicado agora (restrições): ${i.restrict.length ? i.restrict.map((c) => JSON.stringify(c)).join("; ") : "nenhuma"}`),
    el("p", {}, `Dúvidas: ${i.ambiguities.length ? i.ambiguities.join(" | ") : "nenhuma"}`),
    d.proposal ? el("div", {}, el("p", {}, `Ampliação proposta (precisa da sua confirmação): ${d.proposal.changes.map((c) => c.note || JSON.stringify(c)).join("; ")}`),
      btn("Confirmar ampliação", async () => { const r = await api(`/api/autonomy/proposals/${d.proposal.id}/confirm`, {}); msg(box.querySelector(".msg") || box.appendChild(el("p", { class: "msg" })), r, "Ampliação aplicada."); loadAutonomy(); })) : null);
  loadAutonomy(); });
$("#aclevel").addEventListener("submit", async (ev) => { ev.preventDefault(); const f = form(ev.target);
  const cur = await api("/api/autonomy"); const q = structuredClone(cur.autonomy.profile); q.level = Number(f.level);
  const d = await api("/api/autonomy/profile", { profile: q }); msg(ev.target.querySelector(".msg"), d, "Nível salvo."); loadAutonomy(); });
$("#actask").addEventListener("submit", async (ev) => { ev.preventDefault(); const f = form(ev.target);
  const d = await api("/api/autonomy/tasks", { objective: f.objective, project_id: f.project_id || null }); msg(ev.target.querySelector(".msg"), d, "Plano criado: revise e execute.");
  if (d.ok) acTask(d.task.id); loadAutonomy(); });
$("#acresume").addEventListener("submit", async (ev) => { ev.preventDefault(); const f = form(ev.target);
  const d = await api("/api/autonomy/resume", { password: f.password }); msg(ev.target.querySelector(".msg"), d, "Operação retomada."); ev.target.password.value = ""; loadAutonomy(); });


// -- Demonstrações gratuitas -----------------------------------------------------------------------------------------
const TR_EXAMPLE = { title: "Título da demonstração", summary: "O que a organização vai experimentar.",
  items: [{ kind: "problema", status: "declaração", text: "Problema relatado", source: "quem relatou e quando" },
    { kind: "funcionalidade", status: "simulado", text: "O que a demonstração mostra" },
    { kind: "benefício", status: "estimado", text: "Benefício esperado (a medir)" }],
  offer: { text: "O que a versão completa inclui", expansions: ["integração", "relatórios"], contact: "" } };
async function loadTrials() {
  const f = $("#trform"); if (!f.package.value) f.package.value = JSON.stringify(TR_EXAMPLE, null, 2);
  const d = await api("/api/trials"); if (!d.ok) return;
  $("#trlist").replaceChildren(table(d.trials, [["id", "#"], ["organization", "organização"], ["title", "título"], ["status", "estado"],
    ["minutes", "minutos"], [(t) => `${t.ops_used}/${t.max_ops}`, "operações"],
    [(t) => t.ends ? new Date(t.ends * 1000).toLocaleString() : "", "termina"],
    [(t) => ["convite", "ativa"].includes(t.status) ? btn("Revogar", async () => { await api(`/api/trials/${t.id}/revoke`, {}); loadTrials(); }) : "", "ações"]]));
}
$("#trform").addEventListener("submit", async (ev) => { ev.preventDefault(); const f = form(ev.target); let pkg;
  try { pkg = JSON.parse(f.package); } catch { msg(ev.target.querySelector(".msg"), { ok: false, error: "JSON inválido" }); return; }
  const d = await api("/api/trials", { organization: f.organization, minutes: Number(f.minutes), max_ops: Number(f.max_ops), package: pkg });
  msg(ev.target.querySelector(".msg"), d, "Demonstração criada.");
  $("#trinvite").textContent = d.ok ? `Link de convite (uso único, mostrado só agora): ${location.origin}/demo#${d.invite}` : "";
  loadTrials(); });

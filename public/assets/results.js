const $ = (id) => document.getElementById(id);
const LABEL = { single_model: "A · Modelo único", rule_based: "B · Regras", adaptive: "C · Adaptativo", adaptive_cd: "C+ · Adaptativo + detecção", cascade: "Cascata", oracle: "Oráculo" };
(async () => {
  let d;
  try { d = await (await fetch("data/summary.json")).json(); } catch (e) { $("meta").textContent = "Falha ao carregar resultados."; return; }
  const m = d.meta;
  $("meta").textContent = `Maestro ${m.maestro_version} · Python ${m.python} · sementes ${m.seeds[0]}–${m.seeds[m.seeds.length - 1]} · γ=${m.adaptive_params.discount} · regras B (melhor mapeamento verdadeiro em t=0): ${Object.entries(m.rules).filter(([k]) => k.includes(".")).map(([k, v]) => k + " → " + v).join(", ")}`;
  const fams = Object.keys(d.tests);
  const showFam = (f) => {
    $("famTabs").querySelectorAll("button").forEach(b => b.setAttribute("aria-selected", b.dataset.f === f));
    $("famOut").innerHTML = `<p class="small muted">Diferença de utilidade pareada por semente. p: teste de permutação exato; p (Holm): ajustado para ${Object.keys(d.tests[f]).length} cenários.</p>` +
      table([{ label: "Cenário", get: x => x[0] }, { label: "Diferença", num: 1, get: x => (x[1].mean_diff_utility >= 0 ? "+" : "") + fmt(x[1].mean_diff_utility, 4) }, { label: "IC 95%", num: 1, get: x => "±" + fmt(x[1].ci95, 4) },
        { label: "p", num: 1, get: x => fmt(x[1].p_value, 4) }, { label: "p (Holm)", num: 1, get: x => fmt(x[1].p_holm, 4) },
        { label: "Significativo", html: x => x[1]["significant_0.05"] ? (x[1].mean_diff_utility > 0 ? '<span class="ok">sim, a favor</span>' : '<span class="bad">sim, contra</span>') : '<span class="muted">não</span>' }], Object.entries(d.tests[f]));
  };
  $("famTabs").innerHTML = fams.map(f => `<button type="button" data-f="${f}">${esc(f.replaceAll("_", " "))}</button>`).join("");
  $("famTabs").onclick = (e) => e.target.dataset.f && showFam(e.target.dataset.f); showFam(fams[0]);
  const scs = Object.keys(d.results);
  const showSc = (s) => {
    $("scTabs").querySelectorAll("button").forEach(b => b.setAttribute("aria-selected", b.dataset.s === s));
    const res = d.results[s], st = Object.keys(res);
    let h = `<p>${esc(m.scenarios[s].description)}</p><h3>Utilidade geral</h3>` + barChart(st.map(k => ({ label: LABEL[k] || k, value: res[k].overall.utility.mean, ci: res[k].overall.utility.ci95 })));
    for (const sec of Object.keys(res[st[0]]).filter(x => x !== "events")) {
      h += `<h3>${esc(sec)}</h3>` + table([{ label: "Estratégia", get: k => LABEL[k] || k }, ...["accuracy", "cost_per_task", "mean_latency", "utility", "error_rate", "unserved_rate"].map(c => ({ label: c, num: 1, get: k => `${fmt(res[k][sec][c].mean)} ± ${fmt(res[k][sec][c].ci95)}` }))], st);
    }
    $("scOut").innerHTML = h;
  };
  $("scTabs").innerHTML = scs.map(s => `<button type="button" data-s="${s}">${esc(s)}</button>`).join("");
  $("scTabs").onclick = (e) => e.target.dataset.s && showSc(e.target.dataset.s); showSc(scs.includes("drift") ? "drift" : scs[0]);
  let ex = "";
  if (d.warm_start) { const w = d.warm_start; ex += `<div class="card"><h3>H9 · Reaquecimento pela memória</h3><p>Após ${w.history} tarefas registradas, um roteador novo resolve as ${w.horizon} seguintes.</p><p>Frio: <b>${fmt(w.cold_utility.mean)}</b> · Reaquecido: <b>${fmt(w.warm_utility.mean)}</b><br>Diferença: ${fmt(w.mean_diff, 4)} ± ${fmt(w.ci95, 4)} (p = ${fmt(w.p_value, 4)})</p></div>`; }
  if (d.diagnosis) { const g = d.diagnosis; ex += `<div class="card"><h3>Diagnóstico intervencional</h3><p class="small">${esc(g.note)}</p>` + table([{ label: "Cenário", get: x => x }, { label: "Alarmes", num: 1, get: x => g[x].decrease_alarms }, { label: "Confirmados", num: 1, get: x => g[x].confirmed }, { label: "Refutados", num: 1, get: x => g[x].refuted }, { label: "Indecisos", num: 1, get: x => g[x].undecided }], ["drift", "stationary"]) + "</div>"; }
  if (d.ablation_discount) { ex += `<div class="card"><h3>Sensibilidade ao desconto γ</h3><p class="small muted">Descritiva; não usada para ajuste.</p>` + Object.entries(d.ablation_discount).map(([s, rows]) => `<p><b>${esc(s)}</b></p>` + table([{ label: "γ", get: x => x[0] }, { label: "Utilidade", num: 1, get: x => `${fmt(x[1].utility.mean)} ± ${fmt(x[1].utility.ci95)}` }], Object.entries(rows))).join("") + "</div>"; }
  $("extras").innerHTML = ex;
})();

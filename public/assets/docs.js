const TITLES = { README: "Visão geral", DOCUMENTO_MESTRE: "Documento-mestre", ARQUITETURA: "Arquitetura", API: "API e instalação", MODELOS_MATEMATICOS: "Modelos matemáticos", BENCHMARK: "Metodologia do benchmark", RESULTADOS: "Resultados (tabelas)", HIPOTESES: "Hipóteses", AUDITORIA: "Auditoria", TRABALHOS_RELACIONADOS: "Trabalhos relacionados", SEGURANCA: "Segurança", AUDITORIA_SEGURANCA: "Auditoria de credenciais", IMPLANTACAO: "Implantação", ROADMAP: "Roadmap", CHANGELOG: "Histórico de versões", CONTRIBUINDO: "Contribuindo", LICENCA: "Licença", PRIVACIDADE: "Privacidade" };
(async () => {
  const build = await (await fetch("data/build.json")).json();
  const docs = build.docs.filter(d => TITLES[d]);
  const nav = document.getElementById("docNav"), art = document.getElementById("doc");
  const want = new URLSearchParams(location.search).get("doc");
  const cur = docs.includes(want) ? want : "README";
  nav.innerHTML = docs.map(d => `<a href="?doc=${d}" ${d === cur ? 'aria-current="true"' : ""}>${esc(TITLES[d])}</a>`).join("");
  const md = await (await fetch(`docs/${cur}.md`)).text();
  art.innerHTML = markdown(md);
  document.title = `Maestro — ${TITLES[cur]}`;
  art.querySelectorAll("a[href]").forEach(a => {
    const h = a.getAttribute("href"), m = h.match(/(?:^|\/)([A-Z_]+)\.md$/);
    if (m) { const key = { SECURITY: "SEGURANCA", CONTRIBUTING: "CONTRIBUINDO", RESULTS: "RESULTADOS" }[m[1]] || m[1]; if (docs.includes(key)) a.href = `?doc=${key}`; }
  });
})();

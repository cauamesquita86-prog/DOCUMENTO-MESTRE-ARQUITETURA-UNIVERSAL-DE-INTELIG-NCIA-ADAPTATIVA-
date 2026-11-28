// Web Worker: executa o código Python real do Maestro (Pyodide/WebAssembly)
// fora da thread da interface. Nada é enviado a servidores.
const PYODIDE_BASE = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/";
let ready = null;

async function boot() {
  importScripts(PYODIDE_BASE + "pyodide.js");
  const py = await loadPyodide({ indexURL: PYODIDE_BASE });
  await py.loadPackage("sqlite3");
  const build = await (await fetch("../data/build.json")).json();
  py.FS.mkdirTree("/home/pyodide/maestro");
  for (const f of build.python_files) {
    const src = await (await fetch("../py/" + f.path)).text();
    const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(src));
    const hex = [...new Uint8Array(digest)].map(b => b.toString(16).padStart(2, "0")).join("");
    if (hex !== f.sha256) throw new Error("hash divergente em " + f.path);
    py.FS.writeFile("/home/pyodide/" + f.path, src);
  }
  py.runPython("import sys; sys.path.insert(0, '/home/pyodide'); import maestro.demo as _d; call = _d.call");
  return { py, call: py.globals.get("call"), build };
}

self.onmessage = async (e) => {
  const { id, fn, args } = e.data;
  try {
    if (!ready) ready = boot();
    const r = await ready;
    if (fn === "__boot__") {
      self.postMessage({ id, ok: true, result: { version: r.build.version, files: r.build.python_files.length, python: r.py.runPython("import sys; sys.version.split()[0]") } });
      return;
    }
    const t0 = performance.now();
    const out = JSON.parse(r.call(fn, JSON.stringify(args || {})));
    self.postMessage({ id, ok: true, result: out, ms: performance.now() - t0 });
  } catch (err) {
    ready = ready && fn !== "__boot__" ? ready : null;
    self.postMessage({ id, ok: false, error: String(err && err.message || err) });
  }
};

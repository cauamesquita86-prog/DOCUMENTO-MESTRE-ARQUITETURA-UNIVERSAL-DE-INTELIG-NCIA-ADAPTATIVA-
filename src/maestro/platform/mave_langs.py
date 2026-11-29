"""MAVE — analisadores de dependências para linguagens além de Python (extensível por registro).

Cada analisador lê o texto do arquivo e devolve importações com ``arquivo:linha``. Diferente do Python (AST real),
aqui a leitura é **textual** (padrões por linguagem): cada aresta leva ``basis = "textual"`` e uma importação com
caminho calculado em tempo de execução (``import(variavel)``, ``require(expr)``) é registrada como **não resolvida**,
nunca como dependência confirmada.

Resolução para módulos do próprio projeto:
* JavaScript/TypeScript: especificadores relativos (``./x``, ``../y``) → arquivo com extensão/``index``; pacotes
  (``react``, ``@org/pkg``) → externos.
* Go: caminho de importação que começa com o ``module`` do ``go.mod`` → pacote (diretório) do projeto.
* Rust: ``mod x;`` → ``x.rs`` ou ``x/mod.rs`` ao lado; ``use crate::a::b`` → módulo ``a`` da crate.
* Java: ``import a.b.C`` → ``a/b/C.java`` sob qualquer raiz de fontes encontrada no projeto.
* C#: ``using A.B`` → namespace declarado (``namespace A.B``) em algum arquivo do projeto.

Limitações declaradas no resultado (``limitations``): sem análise semântica, reflexão, injeção de dependência,
importações geradas por macro/build e caminhos configurados (``paths`` do tsconfig, aliases de bundler) não são vistos.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

SKIP = {".git", "node_modules", ".venv", "venv", "__pycache__", "build", "dist", "target", "bin", "obj", "out",
        "vendor", ".next", ".gradle", ".idea", "coverage", "public"}
MAX_BYTES = 1_000_000

# -- extração por linguagem: (linha, alvo, tipo) onde tipo ∈ {"estático", "dinâmico", "não resolvido"} -------------
_JS_STATIC = re.compile(r"""(?:^|[;\s])(?:import|export)\s+(?:type\s+)?(?:[\w*{}\s,$]+?\s+from\s+)?["']([^"']+)["']""")
_JS_REQUIRE = re.compile(r"""\brequire\s*\(\s*(["'`])([^"'`]+)\1\s*\)""")
_JS_DYN = re.compile(r"""\bimport\s*\(\s*(["'`])([^"'`$]+)\1\s*\)""")
_JS_DYN_EXPR = re.compile(r"""\b(?:import|require)\s*\(\s*(?!["'`])([^)]{1,80})\)""")


def _strip_line_comment(line: str, marker: str = "//") -> str:
    i = line.find(marker)
    return line if i < 0 else line[:i]


def _js(text: str) -> list[tuple[int, str, str]]:
    out, in_block = [], False
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw
        if in_block:
            if "*/" not in line:
                continue
            line, in_block = line.split("*/", 1)[1], False
        if "/*" in line and "*/" not in line.split("/*", 1)[1]:
            line, in_block = line.split("/*", 1)[0], True
        line = _strip_line_comment(line)
        out += [(n, m.group(1), "estático") for m in _JS_STATIC.finditer(line)]
        out += [(n, m.group(2), "estático") for m in _JS_REQUIRE.finditer(line)]
        out += [(n, m.group(2), "dinâmico") for m in _JS_DYN.finditer(line)]
        out += [(n, m.group(1).strip(), "não resolvido") for m in _JS_DYN_EXPR.finditer(line)]
    return out


_GO_SINGLE = re.compile(r'^\s*import\s+(?:[\w.]+\s+)?"([^"]+)"')
_GO_ITEM = re.compile(r'^\s*(?:[\w.]+\s+)?"([^"]+)"')


def _go(text: str) -> list[tuple[int, str, str]]:
    out, block = [], False
    for n, raw in enumerate(text.splitlines(), 1):
        line = _strip_line_comment(raw)
        if block:
            if line.strip().startswith(")"):
                block = False
                continue
            m = _GO_ITEM.match(line)
            if m:
                out.append((n, m.group(1), "estático"))
        elif re.match(r"^\s*import\s*\(", line):
            block = True
        else:
            m = _GO_SINGLE.match(line)
            if m:
                out.append((n, m.group(1), "estático"))
    return out


def _rust(text: str) -> list[tuple[int, str, str]]:
    out = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = _strip_line_comment(raw)
        m = re.match(r"^\s*(?:pub(?:\([\w:]+\))?\s+)?mod\s+(\w+)\s*;", line)
        if m:
            out.append((n, "mod:" + m.group(1), "estático"))
        m = re.match(r"^\s*(?:pub(?:\([\w:]+\))?\s+)?use\s+([\w:]+)", line)
        if m:
            out.append((n, m.group(1), "estático"))
        m = re.match(r"^\s*extern\s+crate\s+(\w+)", line)
        if m:
            out.append((n, m.group(1), "estático"))
    return out


def _java(text: str) -> list[tuple[int, str, str]]:
    out = []
    for n, raw in enumerate(text.splitlines(), 1):
        m = re.match(r"^\s*import\s+(?:static\s+)?([\w.]+?)(?:\.\*)?\s*;", _strip_line_comment(raw))
        if m:
            out.append((n, m.group(1), "estático"))
        if re.search(r"\bClass\.forName\s*\(", raw):
            out.append((n, "Class.forName(...)", "não resolvido"))
    return out


def _csharp(text: str) -> list[tuple[int, str, str]]:
    out = []
    for n, raw in enumerate(text.splitlines(), 1):
        m = re.match(r"^\s*(?:global\s+)?using\s+(?:static\s+)?([\w.]+)\s*;", _strip_line_comment(raw))
        if m:
            out.append((n, m.group(1), "estático"))
    return out


# extensão → (linguagem, extrator)
ANALYZERS: dict[str, tuple[str, Callable[[str], list[tuple[int, str, str]]]]] = {
    ".js": ("JavaScript", _js), ".mjs": ("JavaScript", _js), ".cjs": ("JavaScript", _js), ".jsx": ("JavaScript", _js),
    ".ts": ("TypeScript", _js), ".tsx": ("TypeScript", _js), ".mts": ("TypeScript", _js), ".cts": ("TypeScript", _js),
    ".go": ("Go", _go), ".rs": ("Rust", _rust), ".java": ("Java", _java), ".cs": ("C#", _csharp),
}
JS_EXT = (".ts", ".tsx", ".mts", ".cts", ".js", ".mjs", ".cjs", ".jsx")


class PolyglotModel:
    """Grafo de módulos (arquivos ou pacotes) para as linguagens registradas em ``ANALYZERS``."""

    def __init__(self, root: str | Path, max_files: int = 8000):
        self.root = Path(root)
        self.files: dict[str, str] = {}                     # caminho posix → linguagem
        self.edges: dict[str, dict[str, dict]] = {}          # origem → {destino: {"at", "kind", "basis"}}
        self.external: dict[str, set[str]] = {}
        self.unresolved: list[dict[str, str]] = []
        self.truncated = False
        self._scan(max_files)

    # -- leitura ---------------------------------------------------------------------------------------------------
    def _scan(self, max_files: int) -> None:
        texts: dict[str, str] = {}
        for dp, dns, fns in os.walk(self.root):
            dns[:] = [d for d in dns if d not in SKIP and not d.startswith(".")]
            for f in fns:
                ext = os.path.splitext(f)[1]
                if ext not in ANALYZERS or f.endswith(".d.ts"):
                    continue
                p = Path(dp) / f
                if len(self.files) >= max_files:
                    self.truncated = True
                    break
                try:
                    if p.stat().st_size > MAX_BYTES:
                        continue
                    texts[p.relative_to(self.root).as_posix()] = p.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                self.files[p.relative_to(self.root).as_posix()] = ANALYZERS[ext][0]
        go_mod = self._read("go.mod")
        self.go_module = (re.search(r"^module\s+(\S+)", go_mod, re.M) or [None, None])[1]
        self.cs_namespaces: dict[str, list[str]] = {}
        for rel, txt in texts.items():
            if self.files[rel] == "C#":
                for ns in re.findall(r"^\s*namespace\s+([\w.]+)", txt, re.M):
                    self.cs_namespaces.setdefault(ns, []).append(rel)
        for rel, txt in texts.items():
            lang = self.files[rel]
            self.edges[rel], self.external[rel] = {}, set()
            for line, target, kind in ANALYZERS[os.path.splitext(rel)[1]][1](txt):
                at = f"{rel}:{line}"
                if kind == "não resolvido":
                    self.unresolved.append({"at": at, "expression": target[:80], "language": lang})
                    continue
                hits = self._resolve(lang, rel, target)
                if hits:
                    for h in hits:
                        if h != rel:
                            self.edges[rel].setdefault(h, {"at": at, "kind": kind, "basis": "textual"})
                elif hits is None:
                    self.external[rel].add(target.split("/")[0] if not target.startswith("@") else "/".join(target.split("/")[:2]))

    def _read(self, rel: str) -> str:
        try:
            return (self.root / rel).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    def _exists(self, rel: str) -> str | None:
        rel = os.path.normpath(rel).replace("\\", "/")
        return rel if rel in self.files else None

    def _resolve(self, lang: str, src: str, target: str) -> list[str] | None:
        """Lista de arquivos do projeto; [] = interno mas não encontrado; None = externo/biblioteca."""
        base = os.path.dirname(src)
        if lang in ("JavaScript", "TypeScript"):
            if not target.startswith("."):
                return None
            stem = os.path.join(base, target)
            cands = [stem] + [stem + e for e in JS_EXT] + [os.path.join(stem, "index" + e) for e in JS_EXT]
            if stem.endswith(".js"):  # TS compila .js → importação "./x.js" aponta para x.ts
                cands += [stem[:-3] + e for e in (".ts", ".tsx")]
            for c in cands:
                hit = self._exists(c)
                if hit:
                    return [hit]
            return []
        if lang == "Go":
            if not (self.go_module and (target == self.go_module or target.startswith(self.go_module + "/"))):
                return None
            pkg = target[len(self.go_module):].lstrip("/")
            hits = [f for f in self.files if self.files[f] == "Go" and os.path.dirname(f) == pkg
                    and not f.endswith("_test.go")]
            return sorted(hits)
        if lang == "Rust":
            if target.startswith("mod:"):
                name = target[4:]
                d = base if os.path.basename(src) in ("mod.rs", "lib.rs", "main.rs") else os.path.join(base, Path(src).stem)
                for c in (os.path.join(d, name + ".rs"), os.path.join(d, name, "mod.rs")):
                    hit = self._exists(c)
                    if hit:
                        return [hit]
                return []
            parts = target.split("::")
            if parts[0] not in ("crate", "self", "super"):
                return None  # crate externa ou std
            if parts[0] == "crate" and len(parts) > 1:
                roots = [os.path.dirname(f) for f in self.files if os.path.basename(f) in ("lib.rs", "main.rs")]
                for r in roots:
                    for c in (os.path.join(r, parts[1] + ".rs"), os.path.join(r, parts[1], "mod.rs")):
                        hit = self._exists(c)
                        if hit:
                            return [hit]
            return []
        if lang == "Java":
            suffix = target.replace(".", "/") + ".java"
            hits = [f for f in self.files if f.endswith("/" + suffix) or f == suffix]
            if hits:
                return hits
            pkg_dir = target.replace(".", "/")
            hits = [f for f in self.files if self.files[f] == "Java" and os.path.dirname(f).endswith(pkg_dir)]
            return hits or None
        if lang == "C#":
            return sorted(self.cs_namespaces.get(target, [])) or None
        return None

    # -- consultas -------------------------------------------------------------------------------------------------
    def cycles(self, limit: int = 20) -> list[list[str]]:
        """Componentes fortemente conexos (Tarjan) só com arestas estáticas."""
        edges = {a: [b for b, e in ds.items() if e["kind"] == "estático"] for a, ds in self.edges.items()}
        index, low, on, stack, out, counter = {}, {}, set(), [], [], [0]

        def visit(start: str) -> None:
            work = [(start, iter(edges.get(start, ())))]
            index[start] = low[start] = counter[0]
            counter[0] += 1
            stack.append(start)
            on.add(start)
            while work:
                v, it = work[-1]
                for w in it:
                    if w not in index:
                        index[w] = low[w] = counter[0]
                        counter[0] += 1
                        stack.append(w)
                        on.add(w)
                        work.append((w, iter(edges.get(w, ()))))
                        break
                    if w in on:
                        low[v] = min(low[v], index[w])
                else:
                    work.pop()
                    if work:
                        low[work[-1][0]] = min(low[work[-1][0]], low[v])
                    if low[v] == index[v]:
                        comp = []
                        while True:
                            w = stack.pop()
                            on.discard(w)
                            comp.append(w)
                            if w == v:
                                break
                        if len(comp) > 1:
                            out.append(sorted(comp))

        for s in self.edges:
            if s not in index:
                visit(s)
        return out[:limit]

    def summary(self, top: int = 10) -> dict[str, Any]:
        by_lang: dict[str, int] = {}
        for lang in self.files.values():
            by_lang[lang] = by_lang.get(lang, 0) + 1
        fan_in: dict[str, int] = {}
        for ds in self.edges.values():
            for b in ds:
                fan_in[b] = fan_in.get(b, 0) + 1
        ext: dict[str, int] = {}
        for es in self.external.values():
            for e in es:
                ext[e] = ext.get(e, 0) + 1
        return {"files": len(self.files), "languages": by_lang, "truncated": self.truncated,
                "edges": sum(len(v) for v in self.edges.values()),
                "dynamic_edges": sum(1 for ds in self.edges.values() for e in ds.values() if e["kind"] == "dinâmico"),
                "unresolved_dynamic": len(self.unresolved), "unresolved_sample": self.unresolved[:top],
                "cycles": self.cycles(), "most_depended": sorted(fan_in.items(), key=lambda kv: -kv[1])[:top],
                "external_dependencies": dict(sorted(ext.items(), key=lambda kv: -kv[1])[:top * 2]),
                "basis": "textual (padrões por linguagem, não AST)",
                "limitations": ("leitura textual: reflexão, injeção de dependência, aliases (tsconfig paths, bundler), "
                                "código gerado e importações com caminho calculado não viram dependência confirmada")}

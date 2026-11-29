"""MAVE 2.0 — modelo arquitetural (Python) construído SÓ a partir do código, com origem rastreável de cada fato.

O modelo responde: o que um módulo importa, quem depende dele (direta e transitivamente), quais testes o exercitam,
quais dependências externas usa, se participa de ciclos, quais são os pontos de entrada, e o risco de alterá-lo.
Cada aresta registra arquivo:linha do ``import`` que a originou — nenhuma dependência é inferida sem essa evidência.
Limitação declarada: importações dinâmicas (``importlib``, ``__import__``) e chamadas entre módulos não são vistas.
"""

from __future__ import annotations

import ast
import os
import sys
from pathlib import Path
from typing import Any

SKIP = {".git", "node_modules", ".venv", "venv", "__pycache__", "build", "dist", ".mypy_cache", ".ruff_cache",
        ".pytest_cache", "site-packages", ".tox", "public"}
STDLIB = set(getattr(sys, "stdlib_module_names", ())) | {"__future__"}


def _is_test(rel: str) -> bool:
    from .mave import TEST_FILE
    return bool(TEST_FILE.search(rel))


def _module_name(rel: Path) -> str:
    parts = list(rel.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    if parts and parts[0] == "src":  # layout src/
        parts = parts[1:]
    return ".".join(parts)


def _import_nodes(tree: ast.AST) -> list[tuple[ast.stmt, bool]]:
    """Comandos import/from-import com a indicação "dentro de função" (carga tardia), em ordem de linha.

    Percorre só comandos (imports são comandos), sem descer em expressões — uma única passada por arquivo."""
    out: list[tuple[ast.stmt, bool]] = []
    stack: list[tuple[ast.AST, bool]] = [(tree, False)]
    while stack:
        node, inside = stack.pop()
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            out.append((node, inside))
            continue
        inner = inside or isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        for field in ("body", "orelse", "finalbody", "handlers", "cases"):
            for c in getattr(node, field, None) or ():
                if isinstance(c, (ast.stmt, ast.excepthandler, ast.match_case)):
                    stack.append((c, inner))
    out.sort(key=lambda t: (t[0].lineno, t[0].col_offset))
    return out


class ArchModel:
    def __init__(self, root: str | Path, max_files: int = 6000):
        self.root = Path(root)
        self.modules: dict[str, dict[str, Any]] = {}   # nome → {file, is_test, lines, entry, parse_error}
        self.edges: dict[str, dict[str, str]] = {}     # origem → {destino: "arquivo:linha"}
        self.external: dict[str, set[str]] = {}         # módulo → pacotes de terceiros
        self.lazy: set[tuple[str, str]] = set()          # arestas criadas por import dentro de função (carga tardia)
        self.truncated = False
        self._rev: dict[str, set[str]] | None = None
        self._scan(max_files)

    # -- construção ----------------------------------------------------------------------------------------------
    def _scan(self, max_files: int) -> None:
        files = []
        for dp, dns, fns in os.walk(self.root):
            dns[:] = [d for d in dns if d not in SKIP and not d.startswith(".")]
            files += [Path(dp) / f for f in fns if f.endswith(".py")]
            if len(files) > max_files:
                self.truncated = True
                files = files[:max_files]
                break
        for f in files:
            rel = f.relative_to(self.root)
            name = _module_name(rel)
            if not name:
                continue
            try:
                src = f.read_text(encoding="utf-8", errors="replace")
                tree = ast.parse(src, filename=rel.as_posix())
                err = None
            except (SyntaxError, ValueError) as exc:
                tree, err, src = None, f"{type(exc).__name__}: {exc}", ""
            entry = bool(tree) and any(isinstance(n, ast.If) and "__main__" in ast.unparse(n.test) for n in tree.body)
            self.modules[name] = {"file": rel.as_posix(), "is_test": _is_test(rel.as_posix()), "lines": src.count("\n") + 1,
                                  "entry": entry or rel.name == "__main__.py", "parse_error": err,
                                  # só os comandos de import (a árvore inteira é liberada aqui: memória ~ O(imports))
                                  "_imports": _import_nodes(tree) if tree is not None else None}
            del tree
        names = set(self.modules)
        tops = {n.split(".")[0] for n in names}
        for name, info in self.modules.items():
            imports = info.pop("_imports")
            self.edges[name], self.external[name] = {}, set()
            if imports is None:
                continue
            pkg = name if info["file"].endswith("__init__.py") else name.rpartition(".")[0]
            for node, in_func in imports:
                targets: list[str] = []
                if isinstance(node, ast.Import):
                    targets = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    base = node.module or ""
                    if node.level:  # relativo
                        up = pkg.split(".") if pkg else []
                        up = up[: len(up) - (node.level - 1)] if node.level > 1 else up
                        base = ".".join([*up, base] if base else up)
                    targets = [base] + [f"{base}.{a.name}" for a in node.names if a.name != "*"]
                for t in targets:
                    hit = self._resolve(t, names)
                    if hit and hit != name:
                        first = hit not in self.edges[name]
                        self.edges[name].setdefault(hit, f"{info['file']}:{node.lineno}")
                        if in_func and first:
                            self.lazy.add((name, hit))
                        elif not in_func:
                            self.lazy.discard((name, hit))
                    elif not hit and t:
                        top = t.split(".")[0]
                        if top and top not in STDLIB and top not in tops:
                            self.external[name].add(top)

    @staticmethod
    def _resolve(target: str, names: set[str]) -> str | None:
        parts = target.split(".")
        for i in range(len(parts), 0, -1):  # o prefixo mais longo que existe no projeto
            cand = ".".join(parts[:i])
            if cand in names:
                return cand
        return None

    # -- consultas -----------------------------------------------------------------------------------------------
    def _reverse(self) -> dict[str, set[str]]:
        """Mapa reverso (quem importa cada módulo), calculado uma vez — o grafo não muda depois da leitura."""
        if self._rev is None:
            self._rev = {}
            for a, ds in self.edges.items():
                for b in ds:
                    self._rev.setdefault(b, set()).add(a)
        return self._rev

    def dependents(self, mod: str, transitive: bool = True) -> list[str]:
        rev = self._reverse()
        seen, stack = set(), [mod]
        while stack:
            for d in rev.get(stack.pop(), ()):
                if d not in seen:
                    seen.add(d)
                    if transitive:
                        stack.append(d)
        return sorted(seen)

    def tests_covering(self, mod: str) -> list[str]:
        return [m for m in self.dependents(mod) if self.modules[m]["is_test"]]

    def cycles(self, limit: int = 20) -> list[list[str]]:
        """Ciclos de importação NA CARGA (só imports de nível de módulo; os tardios, dentro de funções, não fecham ciclo).
        Componentes fortemente conexos com mais de um módulo (Tarjan, iterativo)."""
        edges = {a: {b: v for b, v in ds.items() if (a, b) not in self.lazy} for a, ds in self.edges.items()}
        index, low, on, stack, out, counter = {}, {}, set(), [], [], [0]
        for start in self.modules:
            if start in index:
                continue
            work = [(start, iter(edges.get(start, {})))]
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
                        work.append((w, iter(edges.get(w, {}))))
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
        return out[:limit]

    def impact(self, mod: str) -> dict[str, Any]:
        """O que pode ser afetado se ``mod`` mudar — com as evidências (arquivo:linha) das dependências diretas."""
        if mod not in self.modules:
            return {"module": mod, "known": False}
        direct = {a: self.edges[a][mod] for a in self.edges if mod in self.edges[a]}
        trans = self.dependents(mod)
        tests = [t for t in trans if self.modules[t]["is_test"]]
        risk = "alto" if len(trans) > 10 and not tests else "médio" if len(trans) > 3 or not tests else "baixo"
        return {"module": mod, "known": True, "file": self.modules[mod]["file"], "imports": self.edges.get(mod, {}),
                "direct_dependents": direct, "transitive_dependents": len(trans), "tests": tests,
                "external": sorted(self.external.get(mod, ())), "risk": risk,
                "risk_reason": f"{len(trans)} módulo(s) dependem dele; {len(tests)} teste(s) o exercitam"}

    def owner_of(self, file: str) -> str | None:
        f = str(file).replace("\\", "/")
        for name, info in self.modules.items():
            if info["file"] == f or f.endswith("/" + info["file"]):
                return name
        return None

    def summary(self, top: int = 12) -> dict[str, Any]:
        prod = [m for m, i in self.modules.items() if not i["is_test"]]
        fan_in = {m: len(self.dependents(m, transitive=False)) for m in prod}
        untested = [m for m in prod if not self.tests_covering(m) and not self.modules[m]["entry"]]
        ext: dict[str, int] = {}
        for m in prod:
            for e in self.external[m]:
                ext[e] = ext.get(e, 0) + 1
        return {"modules": len(prod), "test_modules": len(self.modules) - len(prod), "truncated": self.truncated,
                "edges": sum(len(v) for v in self.edges.values()),
                "entry_points": sorted(m for m in prod if self.modules[m]["entry"])[:top],
                "most_depended": sorted(fan_in.items(), key=lambda kv: -kv[1])[:top],
                "most_coupled": sorted(((m, len(self.edges[m])) for m in prod), key=lambda kv: -kv[1])[:top],
                "cycles": self.cycles(), "lazy_imports": len(self.lazy),
                "untested_modules": len(untested), "untested_sample": sorted(untested)[:top],
                "external_dependencies": dict(sorted(ext.items(), key=lambda kv: -kv[1])[:top * 2]),
                "parse_errors": {m: i["parse_error"] for m, i in self.modules.items() if i["parse_error"]},
                "limitations": "só importações estáticas; importações dinâmicas e chamadas não são mapeadas"}

"""MAVE — ecossistemas de dependências: detecção de manifestos e travas (lockfiles) e inconsistências verificáveis.

Só lê arquivos (nada é instalado nem executado aqui). Cada achado tem ``severity`` e ``evidence`` (arquivo e o que foi
visto). O que só uma ferramenta do ecossistema confirmaria (resolução de versões, vulnerabilidades) é listado em
``not_verified`` — nunca apresentado como verificado.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

# ecossistema → (manifestos, travas)
ECOSYSTEMS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "npm": (("package.json",), ("package-lock.json", "npm-shrinkwrap.json")),
    "pnpm": (("package.json",), ("pnpm-lock.yaml",)),
    "yarn": (("package.json",), ("yarn.lock",)),
    "pip": (("requirements.txt", "setup.py", "setup.cfg"), ()),
    "poetry": (("pyproject.toml",), ("poetry.lock",)),
    "uv": (("pyproject.toml",), ("uv.lock",)),
    "maven": (("pom.xml",), ()),
    "gradle": (("build.gradle", "build.gradle.kts"), ("gradle.lockfile",)),
    "cargo": (("Cargo.toml",), ("Cargo.lock",)),
    "go": (("go.mod",), ("go.sum",)),
    "nuget": (("*.csproj", "packages.config", "Directory.Packages.props"), ("packages.lock.json",)),
}
JS_LOCKS = {"package-lock.json": "npm", "npm-shrinkwrap.json": "npm", "pnpm-lock.yaml": "pnpm", "yarn.lock": "yarn"}


def _read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _exists(root: Path, name: str) -> list[str]:
    if "*" in name:
        return sorted(p.name for p in root.glob(name))
    return [name] if (root / name).is_file() else []


def analyze(root: str | Path) -> dict[str, Any]:
    """Raiz do projeto apenas (monorepos: cada pacote é analisado como projeto próprio)."""
    root = Path(root)
    found: dict[str, dict[str, list[str]]] = {}
    for eco, (mans, locks) in ECOSYSTEMS.items():
        m = [f for n in mans for f in _exists(root, n)]
        lk = [f for n in locks for f in _exists(root, n)]
        if eco == "poetry" and m and not (lk or "[tool.poetry" in _read(root / "pyproject.toml")):
            continue
        if eco == "uv" and m and not (lk or "[tool.uv" in _read(root / "pyproject.toml")):
            continue
        if eco in ("npm", "pnpm", "yarn") and not lk:
            continue  # gerenciador JS só é identificado pela trava; package.json sozinho é tratado abaixo
        if m or lk:
            found[eco] = {"manifests": m, "locks": lk}
    findings: list[dict[str, str]] = []

    def add(sev: str, what: str, evidence: str, fix: str) -> None:
        findings.append({"severity": sev, "finding": what, "evidence": evidence, "fix": fix})

    pkg_path = root / "package.json"
    if pkg_path.is_file():
        js_locks = [f for f in JS_LOCKS if (root / f).is_file()]
        managers = sorted({JS_LOCKS[f] for f in js_locks})
        try:
            pkg = json.loads(_read(pkg_path) or "{}")
        except ValueError as exc:
            pkg = {}
            add("alta", "package.json inválido", f"package.json: {exc}", "corrigir o JSON")
        declared_pm = str(pkg.get("packageManager", "")).split("@")[0] if isinstance(pkg, dict) else ""
        if not js_locks:
            found.setdefault("npm", {"manifests": ["package.json"], "locks": []})
            if isinstance(pkg, dict) and (pkg.get("dependencies") or pkg.get("devDependencies")):
                add("média", "dependências JavaScript sem trava de versões", "package.json declara dependências e não há "
                    "package-lock.json, pnpm-lock.yaml nem yarn.lock", "gerar e versionar a trava do gerenciador usado")
        if len(managers) > 1:
            add("alta", "travas de gerenciadores JavaScript diferentes ao mesmo tempo", ", ".join(js_locks),
                "manter só a trava do gerenciador oficial do projeto")
        if declared_pm and managers and declared_pm not in managers:
            add("alta", f"packageManager declara {declared_pm}, mas a trava é de {', '.join(managers)}",
                f"package.json packageManager={pkg.get('packageManager')}", "alinhar packageManager e a trava")
        lock = root / "package-lock.json"
        if lock.is_file() and isinstance(pkg, dict):
            try:
                lk = json.loads(_read(lock) or "{}")
                locked = set((lk.get("packages") or {}).get("", {}).get("dependencies", {}) or {}) | \
                    set((lk.get("packages") or {}).get("", {}).get("devDependencies", {}) or {})
                if lk.get("lockfileVersion", 1) >= 2 and (lk.get("packages") or {}).get(""):
                    declared = set(pkg.get("dependencies") or {}) | set(pkg.get("devDependencies") or {})
                    missing = sorted(declared - locked)
                    if missing:
                        add("alta", "dependências declaradas que a trava não contém",
                            f"package.json × package-lock.json: {', '.join(missing[:15])}",
                            "rodar npm install para atualizar a trava")
            except ValueError as exc:
                add("alta", "package-lock.json inválido", f"package-lock.json: {exc}", "regenerar a trava")
    is_bin = "[[bin]]" in _read(root / "Cargo.toml") or (root / "src" / "main.rs").is_file()
    if (root / "Cargo.toml").is_file() and not (root / "Cargo.lock").is_file() and is_bin:
        add("média", "aplicativo Rust sem Cargo.lock", "Cargo.toml com binário e sem Cargo.lock",
            "versionar Cargo.lock (recomendação do Cargo para binários)")
    if (root / "go.mod").is_file() and not (root / "go.sum").is_file() and re.search(r"^\s*require\b", _read(root / "go.mod"), re.M):
        add("média", "go.mod com dependências e sem go.sum", "go.mod: require presente", "rodar go mod tidy e versionar go.sum")
    if "poetry" in found and not found["poetry"]["locks"]:
        add("média", "projeto Poetry sem poetry.lock", "pyproject.toml com [tool.poetry]", "rodar poetry lock e versionar")
    if "poetry" in found and "uv" in found and found["poetry"]["locks"] and found["uv"]["locks"]:
        add("média", "travas de Poetry e uv ao mesmo tempo", "poetry.lock e uv.lock", "manter um só gerenciador")
    req = root / "requirements.txt"
    if req.is_file():
        loose = [ln.strip() for ln in _read(req).splitlines()
                 if ln.strip() and not ln.strip().startswith(("#", "-")) and not re.search(r"[=<>~!]=|@", ln)]
        if loose:
            add("baixa", "dependências Python sem versão fixada", f"requirements.txt: {', '.join(loose[:10])}",
                "fixar versões (==) ou usar um arquivo de trava para instalação reproduzível")
    reproducible = bool(found) and all(v["locks"] or k in ("pip", "maven") for k, v in found.items()) and \
        not any(f["severity"] == "alta" for f in findings)
    return {"ecosystems": found, "findings": findings, "reproducible_install": reproducible if found else None,
            "not_verified": ["resolução real de versões (exige a ferramenta de cada ecossistema)",
                             "vulnerabilidades fora de Python (exige npm audit / cargo audit / dotnet list --vulnerable,"
                             " que consultam a internet)"]}

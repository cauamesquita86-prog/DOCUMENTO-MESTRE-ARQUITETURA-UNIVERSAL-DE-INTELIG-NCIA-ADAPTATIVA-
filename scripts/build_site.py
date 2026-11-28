#!/usr/bin/env python3
"""Gera o site estático em ``public/`` a partir de ``site/``, do código-fonte
real (``src/maestro``), dos resultados do benchmark e da documentação.

Build reproduzível: a saída depende apenas dos arquivos versionados (o
carimbo de tempo é o do último commit, não o relógio). ``--check`` falha se
``public/`` estiver desatualizado (usado na CI).

    python scripts/build_site.py          # gera public/
    python scripts/build_site.py --check  # verifica se public/ está atualizado
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = {
    "README": ROOT / "README.md",
    "DOCUMENTO_MESTRE": ROOT / "docs/DOCUMENTO_MESTRE.md",
    "ARQUITETURA": ROOT / "docs/ARQUITETURA.md",
    "API": ROOT / "docs/API.md",
    "MODELOS_MATEMATICOS": ROOT / "docs/MODELOS_MATEMATICOS.md",
    "BENCHMARK": ROOT / "docs/BENCHMARK.md",
    "RESULTADOS": ROOT / "benchmarks/results/RESULTS.md",
    "HIPOTESES": ROOT / "docs/HIPOTESES.md",
    "AUDITORIA": ROOT / "docs/AUDITORIA.md",
    "TRABALHOS_RELACIONADOS": ROOT / "docs/TRABALHOS_RELACIONADOS.md",
    "SEGURANCA": ROOT / "SECURITY.md",
    "AUDITORIA_SEGURANCA": ROOT / "docs/AUDITORIA_SEGURANCA.md",
    "IMPLANTACAO": ROOT / "docs/IMPLANTACAO.md",
    "ROADMAP": ROOT / "ROADMAP.md",
    "CHANGELOG": ROOT / "CHANGELOG.md",
    "CONTRIBUINDO": ROOT / "CONTRIBUTING.md",
    "LICENCA": ROOT / "docs/LICENCA.md",
    "PRIVACIDADE": ROOT / "docs/PRIVACIDADE.md",
}
SKIP_PY = {"benchmark_cli.py"}


def git(*args: str) -> str:
    try:
        return subprocess.check_output(["git", *args], cwd=ROOT, text=True, stderr=subprocess.DEVNULL).strip()
    except Exception:
        return "unknown"


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def build(out: Path) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(ROOT / "site", out)
    py_out = out / "py" / "maestro"
    py_out.mkdir(parents=True)
    files = []
    for src in sorted((ROOT / "src" / "maestro").glob("*.py")):
        if src.name in SKIP_PY:
            continue
        shutil.copy2(src, py_out / src.name)
        files.append({"path": f"maestro/{src.name}", "sha256": sha256(src), "bytes": src.stat().st_size})
    data = out / "data"
    data.mkdir(exist_ok=True)
    summary = ROOT / "benchmarks" / "results" / "summary.json"
    if summary.exists():
        shutil.copy2(summary, data / "summary.json")
    docs_out = out / "docs"
    docs_out.mkdir(exist_ok=True)
    index = []
    for name, path in DOCS.items():
        if path.exists():
            shutil.copy2(path, docs_out / f"{name}.md")
            index.append(name)
    version = "unknown"
    for line in (ROOT / "src/maestro/__init__.py").read_text(encoding="utf-8").splitlines():
        if line.startswith("__version__"):
            version = line.split("=")[1].strip().strip('"')
    build_info = {
        "version": version,
        "source_commit": git("log", "-1", "--format=%H", "--", "src", "site", "benchmarks", "docs"),
        "source_date": git("log", "-1", "--format=%cI", "--", "src", "site", "benchmarks", "docs"),
        "python_files": files,
        "docs": index,
        "pyodide": "0.26.4",
    }
    (data / "build.json").write_text(json.dumps(build_info, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def tree_digest(d: Path) -> dict[str, str]:
    return {str(p.relative_to(d)): sha256(p) for p in sorted(d.rglob("*")) if p.is_file()}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--out", type=Path, default=ROOT / "public")
    a = ap.parse_args()
    if a.check:
        with tempfile.TemporaryDirectory() as tmp:
            fresh = Path(tmp) / "public"
            build(fresh)
            want, have = tree_digest(fresh), tree_digest(a.out) if a.out.exists() else {}
            # o commit de origem muda a cada commit; compara o restante
            want.pop("data/build.json", None)
            have.pop("data/build.json", None)
            if want != have:
                diff = sorted(set(want.items()) ^ set(have.items()))
                print("public/ desatualizado. Rode: python scripts/build_site.py", file=sys.stderr)
                for k, _ in diff[:20]:
                    print("  -", k, file=sys.stderr)
                return 1
        print("public/ atualizado")
        return 0
    build(a.out)
    print(f"site gerado em {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

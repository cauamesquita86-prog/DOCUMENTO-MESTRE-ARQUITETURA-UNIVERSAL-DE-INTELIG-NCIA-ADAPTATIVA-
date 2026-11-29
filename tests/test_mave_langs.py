"""MAVE — analisadores de outras linguagens e ecossistemas de dependências (leitura de arquivos, nada executado)."""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from maestro.platform import mave  # noqa: E402
from maestro.platform.mave_eco import analyze  # noqa: E402
from maestro.platform.mave_langs import PolyglotModel  # noqa: E402


def write(root, files):
    for rel, txt in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(txt, encoding="utf-8")
    return root


# -- JavaScript / TypeScript -----------------------------------------------------------------------------------
def test_js_ts_static_dynamic_unresolved_external_and_comments(tmp_path):
    write(tmp_path, {
        "src/a.ts": "import { b } from './b'\nimport type { T } from './types.js'\nimport React from 'react'\n"
                    "// import x from './comentado'\n/* import y from './bloco'\n*/\n"
                    "const c = await import('./c')\nconst d = require(caminho)\nexport * from '@org/pkg/sub'\n",
        "src/b.ts": "export const b = 1\n", "src/types.ts": "export type T = 1\n",
        "src/c/index.js": "module.exports = require('../b')\n"})
    pg = PolyglotModel(tmp_path)
    e = pg.edges["src/a.ts"]
    assert e["src/b.ts"] == {"at": "src/a.ts:1", "kind": "estático", "basis": "textual"}
    assert e["src/types.ts"]["at"] == "src/a.ts:2"          # './types.js' resolve para o .ts
    assert e["src/c/index.js"]["kind"] == "dinâmico"          # import('...') literal: dinâmico, mas resolvido
    assert pg.edges["src/c/index.js"]["src/b.ts"]["kind"] == "estático"
    assert pg.external["src/a.ts"] == {"react", "@org/pkg"}
    assert not any("comentado" in k or "bloco" in k for k in e)  # comentários não viram dependência
    assert pg.unresolved == [{"at": "src/a.ts:8", "expression": "caminho", "language": "TypeScript"}]
    s = pg.summary()
    assert s["languages"] == {"TypeScript": 3, "JavaScript": 1} and s["unresolved_dynamic"] == 1
    assert s["basis"].startswith("textual")


def test_js_cycle_only_from_static_edges(tmp_path):
    write(tmp_path, {"a.js": "import './b.js'\n", "b.js": "import './a.js'\n",
                     "c.js": "import './d.js'\n", "d.js": "const m = import('./c.js')\n"})
    assert PolyglotModel(tmp_path).cycles() == [["a.js", "b.js"]]  # c↔d fecha só por import dinâmico


# -- Go, Rust, Java, C# --------------------------------------------------------------------------------------
def test_go_module_packages_and_stdlib(tmp_path):
    write(tmp_path, {"go.mod": "module example.com/app\n\ngo 1.22\n",
                     "main.go": 'package main\n\nimport (\n\t"fmt"\n\tsvc "example.com/app/internal/svc"\n)\n',
                     "internal/svc/svc.go": 'package svc\nimport "net/http"\n',
                     "internal/svc/svc_test.go": "package svc\n"})
    pg = PolyglotModel(tmp_path)
    assert pg.edges["main.go"] == {"internal/svc/svc.go": {"at": "main.go:5", "kind": "estático", "basis": "textual"}}
    assert pg.external["main.go"] == {"fmt"} and pg.external["internal/svc/svc.go"] == {"net"}


def test_rust_mod_and_crate_use(tmp_path):
    write(tmp_path, {"src/main.rs": "mod net;\nuse crate::util::x;\nuse serde::Serialize;\n",
                     "src/net/mod.rs": "pub mod tcp;\n", "src/net/tcp.rs": "", "src/util.rs": ""})
    e = PolyglotModel(tmp_path).edges
    assert set(e["src/main.rs"]) == {"src/net/mod.rs", "src/util.rs"} and set(e["src/net/mod.rs"]) == {"src/net/tcp.rs"}


def test_java_imports_and_reflection_is_unresolved(tmp_path):
    write(tmp_path, {"src/main/java/com/x/App.java": "package com.x;\nimport com.x.svc.Service;\nimport java.util.List;\n"
                     "class App { Object o = Class.forName(nome); }\n",
                     "src/main/java/com/x/svc/Service.java": "package com.x.svc;\n"})
    pg = PolyglotModel(tmp_path)
    assert list(pg.edges["src/main/java/com/x/App.java"]) == ["src/main/java/com/x/svc/Service.java"]
    assert pg.unresolved[0]["expression"] == "Class.forName(...)"


def test_csharp_using_resolves_declared_namespaces(tmp_path):
    write(tmp_path, {"App/Program.cs": "using System;\nusing App.Core;\nnamespace App { }\n",
                     "App/Core/Engine.cs": "namespace App.Core\n{\n}\n"})
    pg = PolyglotModel(tmp_path)
    assert list(pg.edges["App/Program.cs"]) == ["App/Core/Engine.cs"] and pg.external["App/Program.cs"] == {"System"}


def test_skipped_dirs_and_declaration_files(tmp_path):
    write(tmp_path, {"node_modules/x/index.js": "require('./y')\n", "types.d.ts": "export {}\n", "a.js": ""})
    assert set(PolyglotModel(tmp_path).files) == {"a.js"}


# -- ecossistemas --------------------------------------------------------------------------------------------
def _sev(rep):
    return {f["finding"]: f["severity"] for f in rep["findings"]}


def test_js_lock_conflicts_and_package_manager_mismatch(tmp_path):
    write(tmp_path, {"package.json": json.dumps({"packageManager": "pnpm@9.0.0", "dependencies": {"a": "1"}}),
                     "package-lock.json": "{}", "yarn.lock": ""})
    rep = analyze(tmp_path)
    f = _sev(rep)
    assert f["travas de gerenciadores JavaScript diferentes ao mesmo tempo"] == "alta"
    assert any("packageManager declara pnpm" in k for k in f)
    assert set(rep["ecosystems"]) == {"npm", "yarn"} and rep["reproducible_install"] is False


def test_package_lock_missing_declared_dependency(tmp_path):
    write(tmp_path, {"package.json": json.dumps({"dependencies": {"a": "1", "b": "2"}, "devDependencies": {"c": "3"}}),
                     "package-lock.json": json.dumps({"lockfileVersion": 3, "packages": {"": {"dependencies": {"a": "1"},
                                                                                         "devDependencies": {"c": "3"}}}})})
    rep = analyze(tmp_path)
    assert [f["evidence"] for f in rep["findings"]] == ["package.json × package-lock.json: b"]


def test_no_lockfile_go_sum_poetry_and_loose_requirements(tmp_path):
    write(tmp_path, {"package.json": json.dumps({"dependencies": {"a": "1"}}),
                     "go.mod": "module m\nrequire x v1\n", "pyproject.toml": "[tool.poetry]\nname='p'\n",
                     "requirements.txt": "flask\nrequests==2.0\n# comentário\n-r base.txt\n"})
    f = _sev(analyze(tmp_path))
    assert f["dependências JavaScript sem trava de versões"] == "média"
    assert f["go.mod com dependências e sem go.sum"] == "média" and f["projeto Poetry sem poetry.lock"] == "média"
    assert f["dependências Python sem versão fixada"] == "baixa"


def test_clean_reproducible_project_and_project_without_manifests(tmp_path):
    write(tmp_path / "ok", {"Cargo.toml": "[package]\nname='x'\n", "Cargo.lock": "", "src/main.rs": ""})
    rep = analyze(tmp_path / "ok")
    assert rep["findings"] == [] and rep["reproducible_install"] is True and "cargo" in rep["ecosystems"]
    write(tmp_path / "vazio", {"README.md": "x"})
    assert analyze(tmp_path / "vazio")["reproducible_install"] is None
    assert analyze(tmp_path / "ok")["not_verified"]  # o que não foi verificado é declarado


def test_cargo_binary_without_lock(tmp_path):
    write(tmp_path, {"Cargo.toml": "[package]\nname='x'\n", "src/main.rs": ""})
    assert _sev(analyze(tmp_path)) == {"aplicativo Rust sem Cargo.lock": "média"}


# -- integração com o relatório ------------------------------------------------------------------------------
def test_engine_report_includes_other_languages_and_ecosystems(tmp_path):
    write(tmp_path, {"web/app.ts": "import './util'\n", "web/util.ts": "", "package.json": "{}", "yarn.lock": ""})
    eng = mave.Engine(str(tmp_path), {"allow_exec": False}, {})
    rep = mave.report({"name": "p"}, "estrutura", mave.discover(tmp_path), [], {}, [], 0.0, 0.0, engine=eng)
    assert rep["architecture_other_languages"]["edges"] == 1 and "yarn" in rep["ecosystems"]["ecosystems"]

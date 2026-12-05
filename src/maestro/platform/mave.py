"""MAVE — Motor de Validação Autônoma do MAESTRO.

Fluxo: projeto → descoberta da arquitetura → objetivo em linguagem natural → plano (verificações com nível de prova,
credenciais, custo, dependências) → execução isolada → **verificação independente** (recalcula o resultado só a partir
da evidência bruta, sem olhar o que o executor declarou) → correção autorizada → reexecução e regressão → relatório.

Princípios:
* Nenhum resultado sem evidência: comando, código de saída, trecho da saída, hash SHA-256 da saída completa, horário,
  commit examinado e duração.
* Nível de prova explícito (``LEVELS``); simulação nunca vira "real".
* O executor NÃO aprova: o estado final vem do ``Verifier``. Divergência → INCOMPLETO.
* Correção automática só com permissão do projeto, só ferramentas determinísticas, nunca em arquivos de teste, uma
  tentativa por verificação (sem laço), diff registrado; nada é enviado ao repositório remoto.
* Código do projeto só executa com ``allow_exec``; ambiente limpo (sem chaves do MAESTRO), tempo e memória limitados.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

# -- estados e níveis (vocabulário obrigatório dos relatórios) ------------------------------------------
REAL = "APROVADO COM EVIDÊNCIA REAL"
SIM = "APROVADO EM SIMULAÇÃO"
LOCAL = "APROVADO EM TESTE LOCAL"
FAIL = "REPROVADO"
INCOMPLETE = "INCOMPLETO"
NEED_CRED = "AGUARDANDO CREDENCIAL"
NEED_AUTH = "AGUARDANDO AUTORIZAÇÃO"
BLOCKED = "BLOQUEADO POR DEPENDÊNCIA EXTERNA"
NOT_TESTED = "NÃO TESTADO"
LEVELS = {"static": "1. análise estática", "local": "2. teste local", "sim": "3. teste simulado",
          "real": "4. teste de integração real", "ops": "5. validação operacional em ambiente autorizado"}
PASS_BY_LEVEL = {"static": LOCAL, "local": LOCAL, "sim": SIM, "real": REAL, "ops": REAL}

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".mypy_cache", ".ruff_cache",
             ".pytest_cache", ".next", "coverage", "site-packages", "public"}
LANG_EXT = {".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript",
            ".go": "Go", ".rs": "Rust", ".java": "Java", ".rb": "Ruby", ".php": "PHP", ".cs": "C#", ".sql": "SQL",
            ".html": "HTML", ".css": "CSS", ".sh": "Shell", ".kt": "Kotlin", ".swift": "Swift"}
FRAMEWORKS = {"flask": "Flask", "django": "Django", "fastapi": "FastAPI", "starlette": "Starlette", "pytest": "pytest",
              "sqlalchemy": "SQLAlchemy", "pandas": "pandas", "numpy": "NumPy", "react": "React", "next": "Next.js",
              "vue": "Vue", "express": "Express", "@nestjs/core": "NestJS", "vite": "Vite", "jest": "Jest",
              "vitest": "Vitest", "playwright": "Playwright", "@playwright/test": "Playwright", "prisma": "Prisma",
              "typeorm": "TypeORM", "mongoose": "Mongoose", "ccxt": "ccxt", "cryptography": "cryptography",
              "python-binance": "python-binance", "streamlit": "Streamlit"}
DB_HINTS = {"sqlite": "SQLite", "psycopg": "PostgreSQL", "postgres": "PostgreSQL", "mysql": "MySQL", "pymongo": "MongoDB",
            "mongoose": "MongoDB", "redis": "Redis", "prisma": "Prisma", "supabase": "Supabase"}
# chaves e tokens com formato conhecido (análise de segredos expostos no código)
SECRET_PATTERNS = [
    ("chave OpenAI", re.compile(r"sk-(?:proj-)?[A-Za-z0-9_-]{32,}")),
    ("chave Anthropic", re.compile(r"sk-ant-[A-Za-z0-9_-]{32,}")),
    ("chave Google", re.compile(r"AIza[0-9A-Za-z_-]{35}")),
    ("token GitHub", re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}")),
    ("chave AWS", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("chave privada", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("token Slack", re.compile(r"xox[baprs]-[A-Za-z0-9-]{20,}")),
]
AREAS = {  # palavras do objetivo (pt-BR e en: a interface é bilíngue) → áreas de verificação
    "estrutura": ("estrutura", "arquitetura", "integridade", "compila", "sintaxe", "inicializ",
                  "structure", "architecture", "integrity", "compil", "syntax", "startup"),
    "testes": ("teste", "test", "regress", "unit", "integra", "funciona", "fluxo", "works", "flow"),
    "qualidade": ("qualidade", "lint", "estilo", "padr", "quality", "style", "standard"),
    "seguranca": ("segur", "segredo", "vulnerab", "credencia", "secur", "ataque", "secret", "credential", "attack"),
    "dependencias": ("depend", "pacote", "biblioteca", "vulnerab", "package", "librar"),
    "desempenho": ("desempenho", "performance", "lent", "carga", "velocidade", "slow", "load", "speed"),
    "api_web": ("api", "rota", "endpoint", "web", "servidor", "interface", "tela", "painel", "navega",
                "route ", "routes", "server", "screen", "dashboard", "browser"),
    "provedores": ("provedor", "modelo", "ia ", "llm", "openai", "azure", "anthropic", "gemini", "roteador", "rotea",
                   "fallback", "consolida", "provider", "model", " ai ", "router", "routing"),
}
ALL_WORDS = ("tudo", "completo", "completa", "inteiro", "integral", "geral", "todo", "everything", "full", " all ", "entire")


@dataclass
class Check:
    id: str
    title: str
    area: str
    level: str
    cmd: list[str] | None = None
    parser: str = "exit"
    needs: list[str] = field(default_factory=list)  # credenciais (nomes) ou autorizações ("exec", "net", "budget")
    cost_usd: float = 0.0
    timeout: int = 600
    depends: list[str] = field(default_factory=list)
    fix_cmd: list[str] | None = None
    reason_if_skipped: str = ""
    builtin: str | None = None  # verificação feita em Python (sem executar código do projeto)


@dataclass
class Evidence:
    command: str
    exit_code: int | None
    duration_s: float
    started: float
    output_tail: str
    output_sha256: str
    output_bytes: int
    commit: str | None
    extra: dict = field(default_factory=dict)


# -- descoberta -------------------------------------------------------------------------------------------
def _walk(root: Path, limit: int = 20000):
    n = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".") or d == ".github"]
        for f in filenames:
            n += 1
            if n > limit:
                return
            yield Path(dirpath) / f


def _read(p: Path, n: int = 200_000) -> str:
    try:
        with open(p, "rb") as fh:
            return fh.read(n).decode("utf-8", "replace")
    except OSError:
        return ""


def git_commit(root: Path) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(root), "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=10)
        return r.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def git_state(root: Path) -> dict[str, Any]:
    """Commit + alterações não commitadas (antes, só o commit: um relatório podia citar um commit que NÃO era o código
    validado — achado na auditoria do MAVE 2.0)."""
    c = git_commit(root)
    if not c:
        return {"commit": None, "dirty": None, "label": "sem git"}
    try:
        st = subprocess.run(["git", "-C", str(root), "status", "--porcelain"], capture_output=True, text=True, timeout=30).stdout
        diff = subprocess.run(["git", "-C", str(root), "diff", "HEAD"], capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return {"commit": c, "dirty": None, "label": f"{c} (estado da árvore desconhecido)"}
    files = [ln[3:] for ln in st.splitlines() if ln.strip()]
    h = hashlib.sha256((diff + "\n".join(sorted(files))).encode()).hexdigest()[:12] if files else None
    return {"commit": c, "dirty": len(files), "dirty_sha256": h, "dirty_files": files[:50],
            "label": c if not files else f"{c} + {len(files)} alteração(ões) não commitada(s) [{h}]"}


def discover(root: str | Path) -> dict[str, Any]:
    """Descobre a arquitetura lendo arquivos (nada é executado)."""
    root = Path(root)
    langs: dict[str, int] = {}
    deps: set[str] = set()
    tests: list[str] = []
    routes: list[str] = []
    env_names: set[str] = set()
    ci, docker, configs = [], False, []
    route_re = re.compile(r"""@(?:\w+\.)?(?:route|get|post|put|delete|patch)\(\s*["']([^"']+)["']|"""
                          r"""\b(?:app|router)\.(?:get|post|put|delete|patch)\(\s*["'`]([^"'`]+)""")
    env_re = re.compile(r"""os\.(?:environ\.get|getenv)\(\s*["']([A-Z][A-Z0-9_]{2,})|os\.environ\[\s*["']([A-Z][A-Z0-9_]{2,})|"""
                        r"""process\.env\.([A-Z][A-Z0-9_]{2,})""")
    for p in _walk(root):
        rel = str(p.relative_to(root))
        ext = p.suffix.lower()
        if ext in LANG_EXT:
            langs[LANG_EXT[ext]] = langs.get(LANG_EXT[ext], 0) + 1
        name = p.name
        if re.match(r"(test_.*|.*_test)\.py$|.*\.(test|spec)\.[jt]sx?$", name):
            tests.append(rel)
        if rel.startswith(".github/workflows/"):
            ci.append(name)
        if name in ("Dockerfile", "docker-compose.yml", "compose.yaml"):
            docker = True
        if name in ("pyproject.toml", "requirements.txt", "package.json", "setup.py", "Pipfile", "go.mod", "Cargo.toml",
                    ".env.example", "maestro-validate.json"):
            configs.append(rel)
            txt = _read(p).lower()
            if name == "package.json":
                try:
                    d = json.loads(_read(p))
                    deps |= set((d.get("dependencies") or {}) | (d.get("devDependencies") or {}))
                except ValueError:
                    pass
            elif name == ".env.example":
                env_names |= set(re.findall(r"^([A-Z][A-Z0-9_]{2,})\s*=", _read(p), re.M))
            else:
                deps |= set(re.findall(r"^\s*[\"']?([a-z0-9_.-]+)", txt, re.M))
        if ext in (".py", ".js", ".ts", ".tsx", ".jsx") and p.stat().st_size < 400_000:
            txt = _read(p)
            for a, b in route_re.findall(txt):
                if len(routes) < 80:
                    routes.append(a or b)
            for g in env_re.findall(txt):
                env_names.add(next(x for x in g if x))
    deps_l = {d.lower() for d in deps}
    return {
        "root": str(root), "commit": git_commit(root), "worktree": git_state(root),
        "languages": dict(sorted(langs.items(), key=lambda kv: -kv[1])),
        "frameworks": sorted({v for k, v in FRAMEWORKS.items() if k in deps_l}),
        "databases": sorted({v for k, v in DB_HINTS.items() if any(k in d for d in deps_l)}),
        "tests": {"files": len(tests), "sample": tests[:15],
                  "runner": "pytest" if any(t.endswith(".py") for t in tests) or "pytest" in deps_l else
                            ("npm" if (root / "package.json").exists() and tests else None)},
        "routes": sorted(set(routes))[:60], "env_vars": sorted(env_names)[:80], "ci": sorted(ci), "docker": docker,
        "configs": configs[:40], "declared": _declared(root),
    }


def _declared(root: Path) -> dict:
    """Opcional: ``maestro-validate.json`` no projeto declara como iniciar e verificar o serviço."""
    p = root / "maestro-validate.json"
    if not p.exists():
        return {}
    try:
        d = json.loads(_read(p))
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {"erro": "maestro-validate.json inválido"}


# -- planejamento ------------------------------------------------------------------------------------------
def interpret(objective: str) -> list[str]:
    o = f" {objective.lower()} "
    if any(w in o for w in ALL_WORDS):
        return list(AREAS)
    areas = [a for a, words in AREAS.items() if any(w in o for w in words)]
    return areas or ["estrutura", "testes", "seguranca"]


ACCEPT = {"static": "a ferramenta conclui sem apontamentos/erros", "local": "execução local termina com sucesso verificado na saída",
          "sim": "todas as verificações do simulador aprovadas", "real": "chamada real concluída com evidência do provedor",
          "ops": "operação comprovada no ambiente autorizado"}


def plan_detail(objective: str, checks: list[Check]) -> dict:
    """Plano explicado: o que foi entendido, o que se assume, o que falta e como cada item será julgado."""
    areas = interpret(objective)
    o = f" {objective.lower()} "
    understood = any(w in o for ws in AREAS.values() for w in ws) or any(w in o for w in ALL_WORDS)
    return {"objective": objective, "areas": areas,
            "uncertainty": None if understood else "objetivo sem termos reconhecidos: aplicado o plano padrão (estrutura, "
                                                   "testes, segurança); descreva a área desejada para um plano específico",
            "hypotheses": ["os testes existentes representam o comportamento esperado do projeto",
                           "o ambiente de execução tem as dependências declaradas (verificado em ambiente.dependencias)"],
            "steps": [{"id": c.id, "requirement": c.title, "level": LEVELS[c.level], "acceptance": ACCEPT[c.level],
                       "depends_on": c.depends, "needs": c.needs, "human_authorization": [n for n in c.needs if n in ("exec", "budget", "net")],
                       "risk": "custo" if c.cost_usd else ("executa código do projeto" if c.cmd and c.level != "static" else "leitura")}
                      for c in checks]}


def plan(disc: dict, objective: str, project: dict, is_maestro: bool = False) -> list[Check]:
    areas = interpret(objective)
    py = sys.executable
    langs = disc["languages"]
    checks: list[Check] = []
    exec_need = [] if project.get("allow_exec") else ["exec"]
    if "estrutura" in areas:
        if "Python" in langs:
            checks.append(Check("estrutura.python", "Todos os arquivos Python compilam", "estrutura", "static",
                                [py, "-m", "compileall", "-q", "-x", r"(\.venv|node_modules|/build/|/public/)", "."], "exit",
                                timeout=300))
        checks.append(Check("estrutura.configs", "Arquivos de configuração JSON válidos", "estrutura", "static",
                            builtin="json_configs"))
    if "qualidade" in areas and "Python" in langs and shutil.which("ruff"):
        root = Path(disc["root"])
        configured = (root / "ruff.toml").exists() or (root / ".ruff.toml").exists() or \
            "[tool.ruff" in _read(root / "pyproject.toml")
        if configured:  # regras do próprio projeto
            checks.append(Check("qualidade.ruff", "Análise estática (ruff, regras do projeto)", "qualidade", "static",
                                ["ruff", "check", "--output-format=concise", "."], "ruff", fix_cmd=["ruff", "check", "--fix", "-q"]))
        else:  # sem configuração: só regras de ERRO real (sintaxe, nomes indefinidos, comparações inválidas), não estilo
            sel = ["--isolated", "--select", "E9,F63,F7,F82"]
            checks.append(Check("qualidade.ruff", "Erros reais de código (ruff, regras conservadoras: projeto sem config. de lint)",
                                "qualidade", "static", ["ruff", "check", *sel, "--output-format=concise", "."], "ruff",
                                fix_cmd=["ruff", "check", *sel, "--fix", "-q"]))
    if "seguranca" in areas:
        checks.append(Check("seguranca.segredos", "Nenhum segredo com formato conhecido no código", "seguranca", "static",
                            builtin="secrets"))
        checks.append(Check("seguranca.env", "Arquivos .env não versionados", "seguranca", "static", builtin="env_tracked"))
    if ("dependencias" in areas or "seguranca" in areas) and shutil.which("pip-audit") and \
            any(c.endswith(("requirements.txt", "pyproject.toml")) for c in disc["configs"]):
        req = next((c for c in disc["configs"] if c.endswith("requirements.txt")), None)
        cmd = ["pip-audit", "-r", req] if req else ["pip-audit", "."]
        checks.append(Check("dependencias.vulnerabilidades", "Dependências sem vulnerabilidades conhecidas (pip-audit)",
                            "dependencias", "static", cmd, "pipaudit", needs=["net"], timeout=600))
    if ("testes" in areas or "dependencias" in areas or "estrutura" in areas) and "Python" in langs:
        checks.append(Check("ambiente.dependencias", "Dependências declaradas disponíveis no ambiente", "dependencias", "static",
                            builtin="env_deps"))
    runner = disc["tests"]["runner"]
    if "testes" in areas or "desempenho" in areas:
        if runner == "pytest":
            checks.append(Check("testes.suite", "Suíte de testes existente (pytest)", "testes", "local",
                                [py, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--no-header"], "pytest",
                                needs=exec_need, timeout=1800, depends=["estrutura.python"] if "estrutura" in areas else []))
        elif runner == "npm":
            ok = (Path(disc["root"]) / "node_modules").exists()
            checks.append(Check("testes.suite", "Suíte de testes existente (npm test)", "testes", "local",
                                ["npm", "test", "--silent"] if ok else None, "exit", needs=exec_need, timeout=1800,
                                reason_if_skipped="" if ok else "dependências JavaScript não instaladas (node_modules)"))
        else:
            checks.append(Check("testes.suite", "Suíte de testes existente", "testes", "local",
                                reason_if_skipped="nenhum teste automatizado encontrado no projeto"))
    if "desempenho" in areas:
        checks.append(Check("desempenho.suite", "Tempo da suíte de testes (desempenho)", "desempenho", "local",
                            builtin="duration_of:testes.suite", depends=["testes.suite"]))
    if "api_web" in areas:
        if is_maestro:
            checks.append(Check("api_web.ciclo", "Servidor: iniciar, usar, encerrar, reiniciar, persistência", "api_web", "local",
                                [py, "scripts/smoke_platform.py"], "smoke", needs=exec_need, timeout=300))
            checks.append(Check("api_web.navegador", "Interface no navegador (desktop e celular)", "api_web", "local",
                                [py, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_platform_ui.py"], "pytest",
                                needs=exec_need, timeout=900))
        elif disc["declared"].get("start") and disc["declared"].get("health"):
            checks.append(Check("api_web.servico", "Serviço declarado inicia e responde às rotas", "api_web", "local",
                                builtin="declared_service", needs=exec_need, timeout=300))
        else:
            checks.append(Check("api_web.servico", "Serviço web/API responde", "api_web", "local",
                                reason_if_skipped="o projeto não declara como iniciar o serviço (crie maestro-validate.json "
                                                  "com start, health e routes)" + (f"; rotas encontradas: {len(disc['routes'])}"
                                                                                    if disc["routes"] else "")))
    if "provedores" in areas:
        if is_maestro:
            checks.append(Check("provedores.simulados", "5+2 adaptadores e cenários multimodelo A–G contra simulador",
                                "provedores", "sim", [py, "scripts/multimodel_scenarios.py", "--out", "{tmp}"], "scenarios",
                                needs=exec_need, timeout=600))
            checks.append(Check("provedores.reais", "Provedores reais com as conexões da sua conta (teto de gasto)",
                                "provedores", "real", builtin="real_providers", needs=["budget", "conexão real de provedor"],
                                cost_usd=0.01))
        else:
            checks.append(Check("provedores.reais", "Integrações externas do projeto com credenciais reais", "provedores", "real",
                                needs=sorted(disc["env_vars"])[:10] or ["credenciais do projeto"],
                                reason_if_skipped="o projeto não declara testes de integração real executáveis com segurança "
                                                  "(declare em maestro-validate.json → real_tests)"))
    return checks


# -- execução e verificação independente --------------------------------------------------------------------
def _limits():  # pragma: no cover - roda no processo filho
    try:
        import resource
        # limite de CPU (não de espaço de endereçamento: navegadores e V8 reservam muita memória virtual e não abririam;
        # defeito encontrado pela autovalidação do MAVE). O tempo de parede já é limitado pelo executor.
        resource.setrlimit(resource.RLIMIT_CPU, (3600, 3600))
    except (ImportError, ValueError, OSError):
        pass


def _redact(text: str, secrets: list[str]) -> str:
    for s in secrets:
        if s and len(s) >= 6:
            text = text.replace(s, "***")
    for _n, rx in SECRET_PATTERNS:
        text = rx.sub("***", text)
    return text


def run_cmd(cmd: list[str], cwd: str, env: dict, timeout: int, secrets: list[str], cancel=None) -> Evidence:
    t0 = time.time()
    try:
        p = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             preexec_fn=_limits if os.name == "posix" else None)
    except OSError as exc:
        return Evidence(" ".join(cmd), None, 0.0, t0, f"não foi possível executar: {exc}", "", 0, None)
    out = b""
    try:
        while True:
            try:
                o, _ = p.communicate(timeout=1)
                out += o or b""
                break
            except subprocess.TimeoutExpired:
                if (cancel is not None and cancel.is_set()) or time.time() - t0 > timeout:
                    p.kill()
                    o, _ = p.communicate()
                    out += o or b""
                    out += b"\n[MAVE] interrompido: " + (b"cancelado" if cancel is not None and cancel.is_set() else b"tempo esgotado")
                    break
    finally:
        if p.poll() is None:
            p.kill()
    text = _redact(out.decode("utf-8", "replace"), secrets)
    # guarda início E fim: resumos aparecem em qualquer ponto da saída (ex.: cabeçalho de relatório)
    shown = text if len(text) <= 8000 else text[:2000] + "\n[… trecho omitido …]\n" + text[-6000:]
    from .mave_diag import extract
    lint = [ln for ln in text.splitlines() if _LINT_LINE.match(ln)][:5000]
    return Evidence(" ".join(cmd), p.returncode, round(time.time() - t0, 2), t0, shown,
                    hashlib.sha256(text.encode()).hexdigest(), len(text), None,
                    {"diag": extract(text), "lint": lint, "lint_count": len(lint),
                     # hash do trecho GUARDADO: com saída truncada, o hash completo não pode ser conferido pelo trecho
                     "shown_sha256": hashlib.sha256(shown.encode()).hexdigest()})


# arquivos de teste nunca são alterados por correções (inclui nomes em português: teste_x.py, testes/)
TEST_FILE = re.compile(r"(^|/)(tests?|testes?|__tests__|specs?)/|(^|/)testes?_|_(tests?|testes?)\.py$|\.(test|spec)\.|(^|/)conftest\.py$",
                       re.I)
_LINT_LINE = re.compile(r".+:\d+:\d+: ")


class Verifier:
    """Verificador independente: decide APENAS a partir da evidência bruta (saída e código de saída).
    Não recebe o estado proposto pelo executor — por construção, não pode simplesmente concordar com ele."""

    @staticmethod
    def passed(parser: str, ev: Evidence) -> tuple[bool | None, str]:
        out, code = ev.output_tail, ev.exit_code
        if code is None:
            return None, "comando não executou"
        if "[MAVE] interrompido" in out:
            return None, "execução interrompida (tempo ou cancelamento)"
        if parser == "pytest":
            last = [ln for ln in out.splitlines() if re.search(r"\d+ (passed|failed|errors?|skipped)", ln)]
            if not last:
                return (None, "pytest não informou resultados") if code not in (0, 1) else (False, "nenhum resultado de teste")
            s = last[-1]
            sk = int((re.search(r"(\d+) skipped", s) or [0, 0])[1])
            p = int((re.search(r"(\d+) passed", s) or [0, 0])[1])
            f = int((re.search(r"(\d+) failed", s) or [0, 0])[1]) + int((re.search(r"(\d+) errors?", s) or [0, 0])[1])
            if p == 0 and f == 0:
                return None, (f"todos os {sk} testes foram ignorados (dependência ausente no ambiente)" if sk else "nenhum teste executado")
            ok = f == 0 and code == 0
            return ok, f"{p} aprovados, {f} falhas (código {code})" + ("" if ok or f else " — código de saída indica falha")
        if parser == "ruff":
            ok = code == 0
            m = re.search(r"Found (\d+) errors?", out)  # resumo da própria ferramenta (a evidência pode estar truncada)
            n = int(m[1]) if m else ev.extra.get("lint_count")
            return ok, "sem apontamentos" if ok else (f"{n} apontamentos" if n is not None else "apontamentos (contagem indisponível)")
        if parser == "pipaudit":
            if "No known vulnerabilities" in out:
                return True, "nenhuma vulnerabilidade conhecida"
            m = re.search(r"Found (\d+) known vulnerabilit", out)
            if m:
                return False, f"{m[1]} vulnerabilidade(s) conhecida(s)"
            return None, "a ferramenta não conseguiu analisar as dependências (ver evidência)"
        if parser == "smoke":
            ok = code == 0 and "FUMAÇA OK" in out
            return ok, "ciclo completo aprovado" if ok else "ciclo de vida falhou"
        if parser == "scenarios":
            m = re.search(r"(\d+)/(\d+) verificações aprovadas", out)
            ok = bool(m) and m[1] == m[2] and code == 0
            return ok, (f"{m[1]}/{m[2]} verificações" if m else "resultado não encontrado na saída")
        return code == 0, f"código de saída {code}"

    @staticmethod
    def integrity(ev: Evidence) -> bool:
        """O trecho guardado é o que foi produzido? Antes, qualquer texto contendo o marcador de truncamento passava
        (a própria saída do projeto, ou uma evidência adulterada, podia incluí-lo). Agora o trecho truncado é conferido
        pelo seu próprio hash; sem esse hash, um trecho truncado não é verificável e é recusado."""
        h = hashlib.sha256(ev.output_tail.encode()).hexdigest()
        if h == ev.output_sha256:
            return True
        shown = (ev.extra or {}).get("shown_sha256")
        return bool(shown) and h == shown and ev.output_bytes > len(ev.output_tail)


# -- motor ---------------------------------------------------------------------------------------------------
class Engine:
    def __init__(self, workspace: str, project: dict, secrets: dict[str, str], is_maestro: bool = False,
                 cancel=None, progress: Callable[[str], None] | None = None, real_runner: Callable[[float], dict] | None = None,
                 max_seconds: int = 3600):
        self.ws, self.project, self.secrets, self.is_maestro = workspace, project, secrets, is_maestro
        self.cancel, self.progress = cancel, progress or (lambda _m: None)
        self.real_runner, self.max_seconds = real_runner, max_seconds
        self.results: dict[str, dict] = {}
        self.fixes: list[dict] = []
        self.issues: list[dict] = []
        self.spent = 0.0
        self.python = sys.executable  # trocado pelo ambiente isolado quando o MAVE instala dependências
        self.env_info: dict[str, Any] = {}
        self.knowledge: list[dict] = []  # memória técnica do projeto (só consulta; nunca aplicada automaticamente)
        self.arch = None
        try:
            from .mave_arch import ArchModel
            if any(Path(workspace).rglob("*.py")):
                self.arch = ArchModel(workspace)
        except Exception:  # noqa: BLE001 — o modelo é auxiliar; a validação segue sem ele
            self.arch = None
        self.polyglot = None
        try:
            from .mave_langs import PolyglotModel
            pg = PolyglotModel(workspace)
            self.polyglot = pg if pg.files else None
        except Exception:  # noqa: BLE001 — auxiliar, como o modelo Python
            self.polyglot = None
        try:
            from .mave_eco import analyze as _eco
            self.ecosystems = _eco(workspace)
        except Exception:  # noqa: BLE001
            self.ecosystems = None

    def _env(self) -> dict:
        keep = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT", "TEMP",
                                                             "TMP", "USERPROFILE", "APPDATA", "PLAYWRIGHT_BROWSERS_PATH", "CHROMIUM_PATH")}
        if self.project.get("allow_net", True):  # rede autorizada: proxy e certificados do ambiente (não são segredos do MAESTRO)
            keep.update({k: v for k, v in os.environ.items() if k.upper() in (
                "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE",
                "CURL_CA_BUNDLE", "PIP_INDEX_URL", "PIP_CERT", "NODE_EXTRA_CA_CERTS")})
        # PYTHONDONTWRITEBYTECODE: não deixar __pycache__ no projeto validado (achado pelos testes do MAVE 2.0)
        keep.update({"PYTHONIOENCODING": "utf-8", "CI": "1", "MAESTRO_MAVE": "1", "PYTHONDONTWRITEBYTECODE": "1"})
        if self.is_maestro:
            keep["PYTHONPATH"] = str(Path(self.ws) / "src")
        keep.update(self.secrets)  # SÓ as credenciais associadas a este projeto
        return keep

    def _status_for(self, c: Check) -> tuple[str | None, str]:
        """Pré-condições: credenciais, autorizações, orçamento."""
        if c.reason_if_skipped and not c.cmd and not c.builtin:
            return NOT_TESTED, c.reason_if_skipped
        if "exec" in c.needs:
            return NEED_AUTH, "o projeto não autorizou executar o próprio código (permitir execução)"
        if "net" in c.needs and not self.project.get("allow_net", True):
            return NEED_AUTH, "requer acesso à internet (não autorizado neste projeto)"
        if "budget" in c.needs and (self.project.get("budget_usd") or 0) < c.cost_usd:
            return NEED_AUTH, f"requer orçamento de pelo menos US$ {c.cost_usd} no projeto"
        cred = [n for n in c.needs if n not in ("exec", "net", "budget") and n.isupper() and n not in self.secrets]
        if cred and c.level == "real":
            return NEED_CRED, "credenciais ausentes: " + ", ".join(cred)
        if self.spent + c.cost_usd > (self.project.get("budget_usd") or 0) + 1e-12 and c.cost_usd:
            return NEED_AUTH, "orçamento do projeto esgotado nesta execução"
        for d in c.depends:
            st = self.results.get(d, {}).get("status")
            if st in (FAIL, INCOMPLETE, NOT_TESTED, NEED_AUTH, NEED_CRED, BLOCKED):
                return BLOCKED, f"depende de '{d}', que terminou como {st}"
        return None, ""

    def _execute(self, c: Check) -> tuple[Evidence | None, bool | None, str]:
        sec = list(self.secrets.values())
        if c.builtin:
            return self._builtin(c)
        import tempfile
        tmp = tempfile.mkdtemp(prefix="mave-")  # saídas auxiliares FORA do projeto validado (não suja o repositório)
        cmd = [x.replace("{tmp}", tmp) for x in c.cmd]
        if cmd and cmd[0] == sys.executable:
            cmd[0] = self.python
        ev = run_cmd(cmd, self.ws, self._env(), c.timeout, sec, self.cancel)
        ev.commit = git_commit(Path(self.ws))
        ok, why = Verifier.passed(c.parser, ev)
        if not Verifier.integrity(ev):
            return ev, None, "evidência inconsistente (hash)"
        return ev, ok, why

    def _builtin(self, c: Check) -> tuple[Evidence | None, bool | None, str]:
        t0, root = time.time(), Path(self.ws)
        if c.builtin == "secrets":
            hits = []
            for p in _walk(root):
                if p.suffix.lower() in (".png", ".jpg", ".gif", ".pdf", ".zip", ".whl", ".sqlite3", ".db", ".ico", ".woff2"):
                    continue
                txt = _read(p, 400_000)
                for name, rx in SECRET_PATTERNS:
                    if rx.search(txt):
                        hits.append(f"{p.relative_to(root)}: {name}")
            out = "\n".join(hits) or "nenhum segredo com formato conhecido encontrado"
            ok, why = not hits, f"{len(hits)} ocorrência(s)" if hits else "nenhuma ocorrência"
        elif c.builtin == "env_tracked":
            r = subprocess.run(["git", "-C", str(root), "ls-files"], capture_output=True, text=True, timeout=30)
            bad = [f for f in r.stdout.splitlines() if re.search(r"(^|/)\.env($|\.)", f) and not f.endswith((".example", ".sample", ".template"))]
            out = "\n".join(bad) or "nenhum .env versionado"
            ok, why = (not bad, f"{len(bad)} arquivo(s) .env versionado(s)") if r.returncode == 0 else (None, "não é repositório git")
        elif c.builtin == "json_configs":
            bad, n = [], 0
            for p in _walk(root):
                if p.suffix == ".json" and p.stat().st_size < 2_000_000 and "node_modules" not in p.parts:
                    n += 1
                    try:
                        json.loads(_read(p, 2_000_000))
                    except ValueError:
                        bad.append(str(p.relative_to(root)))
            out = "\n".join(bad) or f"{n} arquivo(s) JSON válidos"
            ok, why = not bad, (f"{n - len(bad)}/{n} válidos" if n else "nenhum arquivo JSON no projeto")
        elif c.builtin.startswith("duration_of:"):
            src = self.results.get(c.builtin.split(":", 1)[1], {})
            d = (src.get("evidence") or {}).get("duration_s")
            if d is None:
                return None, None, "a suíte de testes não executou"
            out, ok, why = f"duração da suíte: {d}s", src.get("status") in (LOCAL, SIM, REAL), f"{d}s (medido)"
        elif c.builtin == "real_providers":
            if not self.real_runner:
                return None, None, "sem conexões reais de provedor nesta conta"
            rep = self.real_runner(min(self.project.get("budget_usd") or 0, 0.05))
            provs = rep.get("providers") or []
            if not provs:
                return None, None, "nenhuma conexão REAL cadastrada (só simulador ou nenhuma)"
            fails = [f"{p['provider']}: {c2['check']}" for p in provs for c2 in p["checks"] if c2["ok"] is False]
            self.spent += float(rep.get("total_cost_usd") or 0)
            out = json.dumps({"providers": [{"provider": p["provider"], "model": p.get("model"), "checks": p["checks"]}
                                            for p in provs], "real": rep.get("real")}, ensure_ascii=False)[:6000]
            ok, why = (not fails and bool(rep.get("real"))), (f"{len(provs)} provedor(es); falhas: {fails}" if fails else f"{len(provs)} provedor(es) aprovados")
        elif c.builtin == "env_deps":
            return self._env_deps(c)
        elif c.builtin == "declared_service":
            return self._declared_service(c)
        else:
            return None, None, "verificação desconhecida"
        out = _redact(out, list(self.secrets.values()))
        ev = Evidence(f"[verificação interna] {c.builtin}", 0 if ok else 1, round(time.time() - t0, 2), t0, out[-6000:],
                      hashlib.sha256(out[-6000:].encode()).hexdigest(), len(out[-6000:]), git_commit(root))
        return ev, ok, why

    _MOD_ALIASES = {"pyyaml": "yaml", "scikit-learn": "sklearn", "python-dateutil": "dateutil", "beautifulsoup4": "bs4",
                    "pillow": "PIL", "opencv-python": "cv2", "python-binance": "binance", "typing-extensions": "typing_extensions",
                    "python-dotenv": "dotenv", "attrs": "attr", "protobuf": "google.protobuf", "msgpack-python": "msgpack"}

    def _declared_deps(self) -> list[str]:
        root, names = Path(self.ws), []
        req = root / "requirements.txt"
        if req.exists():
            names += re.findall(r"^\s*([A-Za-z0-9][A-Za-z0-9_.-]*)", _read(req), re.M)
        pp = _read(root / "pyproject.toml")
        m = re.search(r"^dependencies\s*=\s*\[(.*?)\]", pp, re.S | re.M)
        if m:
            names += re.findall(r"[\"']\s*([A-Za-z0-9][A-Za-z0-9_.-]*)", m.group(1))
        return sorted({n.lower() for n in names})

    def _missing(self, deps: list[str]) -> list[str]:
        mods = {d: self._MOD_ALIASES.get(d, d.replace("-", "_")) for d in deps}
        code = ("import importlib.util, json, sys\nm=json.loads(sys.argv[1])\n"
                "print(json.dumps([d for d, x in m.items() if importlib.util.find_spec(x) is None]))")
        r = subprocess.run([self.python, "-c", code, json.dumps(mods)], capture_output=True, text=True, timeout=120,
                           env=self._env(), cwd=self.ws)
        try:
            return json.loads(r.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return deps

    def _env_deps(self, c: Check):
        """Ambiente reproduzível: confere dependências declaradas, instala em ambiente ISOLADO só com permissão
        (nunca no Python do sistema) e registra a impressão digital das versões (pip freeze)."""
        t0, deps = time.time(), self._declared_deps()
        missing = self._missing(deps) if deps else []
        lines = [f"declaradas: {', '.join(deps) or 'nenhuma'}", f"ausentes: {', '.join(missing) or 'nenhuma'}"]
        if missing and self.project.get("allow_install"):
            import tempfile
            venv = Path(tempfile.gettempdir()) / f"mave-venv-{hashlib.sha256(self.ws.encode()).hexdigest()[:10]}"
            if not (venv / "pyvenv.cfg").exists():
                subprocess.run([sys.executable, "-m", "venv", "--system-site-packages", str(venv)], capture_output=True, timeout=300)
            vpy = str(venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))
            src = ["-r", "requirements.txt"] if (Path(self.ws) / "requirements.txt").exists() else ["."]
            # com internet: isolamento de build padrão do pip (baixa setuptools); sem internet: usa o do sistema
            iso = [] if self.project.get("allow_net", True) else ["--no-build-isolation"]
            ev = run_cmd([vpy, "-m", "pip", "install", "-q", *iso, *src], self.ws, self._env(), 900,
                         list(self.secrets.values()), self.cancel)
            lines.append(f"instalação no ambiente isolado {venv.name}: código {ev.exit_code}")
            if ev.exit_code == 0:
                self.python = vpy
                missing = self._missing(deps)
                lines.append(f"ausentes após instalar: {', '.join(missing) or 'nenhuma'}")
            else:
                lines.append(ev.output_tail[-1500:])
        frz = subprocess.run([self.python, "-m", "pip", "freeze"], capture_output=True, text=True, timeout=120, env=self._env())
        fp = hashlib.sha256(frz.stdout.encode()).hexdigest()[:16]
        self.env_info = {"python": self.python, "freeze_sha256": fp, "packages": len(frz.stdout.splitlines()), "missing": missing}
        lines.append(f"ambiente: {self.python} · {self.env_info['packages']} pacotes · impressão digital {fp}")
        for f in (self.ecosystems or {}).get("findings", []):  # informativo: não muda aprovação desta verificação
            lines.append(f"[{f['severity']}] {f['finding']} — {f['evidence']}")
        out = "\n".join(lines)
        ok = not missing
        why = (f"{len(deps)} declarada(s), todas disponíveis" if ok else
               f"ausentes: {', '.join(missing)}" + ("" if self.project.get("allow_install") else " (autorize 'instalar dependências')"))
        ev = Evidence("[verificação interna] env_deps", 0 if ok else 1, round(time.time() - t0, 2), t0, out,
                      hashlib.sha256(out.encode()).hexdigest(), len(out), git_commit(Path(self.ws)))
        return ev, (True if ok else None), why

    def _declared_service(self, c: Check):
        import urllib.parse

        from ..netsafe import OPENER
        d = Path(self.ws)
        decl = _declared(d)
        t0 = time.time()
        proc = subprocess.Popen(decl["start"] if isinstance(decl["start"], list) else decl["start"].split(), cwd=self.ws,
                                env=self._env(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        lines, ok = [], False
        try:
            base = str(decl["health"]).rstrip("/")
            if not re.match(r"^http://(127\.0\.0\.1|localhost)(:\d+)?(/|$)", base):
                return None, None, "health deve ser http://127.0.0.1:<porta>/… (só serviço local)"
            for _ in range(int(decl.get("wait_s", 60))):
                try:
                    OPENER.open(base, timeout=2).read(1000)  # 3xx para fora não é seguido
                    ok = True
                    break
                except Exception:
                    time.sleep(1)
            lines.append(f"health {base}: {'ok' if ok else 'sem resposta'}")
            origin = re.match(r"^http://[^/]+", base)[0]
            for r in (decl.get("routes") or [])[:50]:
                # A rota vem do repositório validado (não confiável): "@outro.host/" faria origin+r apontar para
                # outro host. Só caminho absoluto, e o host final precisa ser o mesmo da origem local.
                if (not isinstance(r, str) or not r.startswith("/") or r.startswith("//")
                        or urllib.parse.urlsplit(origin + r).netloc != urllib.parse.urlsplit(origin).netloc):
                    lines.append(f"rota recusada (só caminho local, ex.: /api): {str(r)[:80]!r}")
                    continue
                try:
                    with OPENER.open(origin + r, timeout=10) as resp:
                        lines.append(f"GET {r} → {resp.status}")
                except Exception as exc:
                    code = getattr(exc, "code", None)
                    lines.append(f"GET {r} → {code or type(exc).__name__}")
                    ok = ok and code is not None and code < 500
        finally:
            proc.kill()
            proc.wait(timeout=10)
        out = "\n".join(lines)
        ev = Evidence(f"[serviço declarado] {decl['start']}", 0 if ok else 1, round(time.time() - t0, 2), t0, out,
                      hashlib.sha256(out.encode()).hexdigest(), len(out), git_commit(d))
        return ev, ok, "serviço respondeu" if ok else "serviço não respondeu ou erro 5xx"

    def _git(self, *args: str) -> str:
        return subprocess.run(["git", "-C", self.ws, *args], capture_output=True, text=True, timeout=120).stdout

    def _try_fix(self, c: Check, ev: Evidence) -> dict | None:
        """Correção PROPORCIONAL e reversível (MAVE 2.0):
        * alvo = só os arquivos apontados pela verificação, menos testes, menos arquivos já alterados por outra pessoa
          (preserva mudanças de terceiros) e, se houver modelo arquitetural, menos arquivos sem nenhum teste que os
          exercite (uma regressão ali passaria despercebida);
        * acima de ``max_fix_files`` arquivos não aplica: vira PROPOSTA com análise de impacto, AGUARDANDO AUTORIZAÇÃO;
        * depois de aplicar: reverificação + regressão; se a regressão falhar, desfaz SÓ os arquivos desta correção."""
        if not (c.fix_cmd and self.project.get("allow_fix") and (Path(self.ws) / ".git").exists()):
            return None
        pre_dirty = {ln[3:] for ln in self._git("status", "--porcelain").splitlines() if ln.strip()}
        flagged = sorted({re.match(r"(.+?):\d+:\d+: ", ln)[1].replace("\\", "/") for ln in ev.extra.get("lint", []) if re.match(r"(.+?):\d+:\d+: ", ln)})
        excluded = {"testes (protegidos)": [f for f in flagged if TEST_FILE.search(f)],
                    "alterados por terceiros antes da correção": [f for f in flagged if f in pre_dirty]}
        cand = [f for f in flagged if f not in excluded["testes (protegidos)"] and f not in pre_dirty]
        if self.arch is not None:
            nocov = [f for f in cand if (lambda o: o is None or not self.arch.tests_covering(o))(self.arch.owner_of(f))]
            excluded["sem testes que exercitem o arquivo (regressão não detectável)"] = nocov
            cand = [f for f in cand if f not in nocov]
        fix = {"check": c.id, "command": " ".join(c.fix_cmd), "flagged_files": len(flagged), "excluded": excluded,
               "files": [], "tests_protected": excluded["testes (protegidos)"], "diff": "", "diff_sha256": "",
               "state": "NÃO EXECUTADA", "impact": []}
        limit = int(self.project.get("max_fix_files") or 20)
        appr = self.project.get("approved_fix") or {}
        if appr.get("check") == c.id:  # escopo aprovado explicitamente: só esses arquivos, mesmo acima do limite
            allowed = set(appr.get("files") or [])
            fix["approved_scope"] = {"from_run": appr.get("from_run"), "files": sorted(allowed),
                                     "outside_scope_skipped": sorted(f for f in cand if f not in allowed)}
            cand = [f for f in cand if f in allowed]
            limit = max(limit, len(allowed))
        if not cand:
            fix["state"], fix["reason"] = "NÃO EXECUTADA", "nenhum arquivo elegível dentro das regras de segurança"
            self.fixes.append(fix)
            return fix
        if len(cand) > limit:
            fix["state"] = "AGUARDANDO AUTORIZAÇÃO"
            fix["reason"] = (f"correção ampla: {len(cand)} arquivos (limite do projeto: {limit}); não aplicada — "
                             f"aprove ou rejeite a proposta no relatório (a aprovação vale só para estes arquivos)")
            fix["proposal_files"] = cand[:50]
            if self.arch is not None:
                fix["impact"] = [self.arch.impact(o) for o in {self.arch.owner_of(f) for f in cand[:10]} if o]
            self.fixes.append(fix)
            return fix
        before_head = git_commit(Path(self.ws))
        run_cmd(c.fix_cmd + cand, self.ws, self._env(), 300, list(self.secrets.values()), self.cancel)
        changed = [f for f in self._git("diff", "--name-only").split() if f not in pre_dirty]
        stray = [f for f in changed if f not in cand]  # ferramenta mexeu fora do alvo: desfaz
        for f in stray + [f for f in changed if TEST_FILE.search(f)]:
            self._git("checkout", "--", f)
        files = [f for f in changed if f in cand and not TEST_FILE.search(f)]
        diff = self._git("diff", "--", *files) if files else ""
        fix.update({"files": files, "stray_reverted": stray, "diff": _redact(diff, list(self.secrets.values()))[-20000:],
                    "diff_sha256": hashlib.sha256(diff.encode()).hexdigest(), "base_commit": before_head,
                    "state": "EM VERIFICAÇÃO"})
        if self.arch is not None:
            fix["impact"] = [self.arch.impact(o) for o in {self.arch.owner_of(f) for f in files[:10]} if o]
        self.fixes.append(fix)
        return fix

    def rollback(self, fix: dict) -> None:
        """Desfaz SOMENTE os arquivos desta correção (não toca em mudanças de terceiros, protegidas na seleção)."""
        for f in fix.get("files", []):
            self._git("checkout", "--", f)
        fix["state"] = "REVERTIDA"

    def run(self, checks: list[Check]) -> dict[str, dict]:
        t_start = time.time()
        order = {c.id: c for c in checks}
        for c in checks:
            if self.cancel is not None and self.cancel.is_set():
                self.results[c.id] = self._res(c, INCOMPLETE, "execução cancelada pelo usuário", None)
                continue
            if time.time() - t_start > self.max_seconds:
                self.results[c.id] = self._res(c, INCOMPLETE, "tempo total da execução esgotado", None)
                continue
            st, why = self._status_for(c)
            if st:
                self.results[c.id] = self._res(c, st, why, None)
                continue
            self.progress(f"executando: {c.title}")
            ev, ok, why = self._execute(c)
            status = PASS_BY_LEVEL[c.level] if ok else (FAIL if ok is False else (BLOCKED if c.level == "real" and ev is None else INCOMPLETE))
            res = self._res(c, status, why, ev)
            if ok is False and ev is not None and ev.extra.get("diag"):
                from .mave_diag import diagnose
                found = diagnose(ev.extra["diag"], ev.command, self.arch, c.id)
                seen = {k.get("signature") for k in self.knowledge}
                for it in found:
                    if it["id"] in seen:
                        it["memory"] = "já observado em execução anterior deste projeto (contexto; não aplicado automaticamente)"
                res["issues"] = [it["id"] for it in found]
                self.issues += found
            if ok is False:
                fix = self._try_fix(c, ev)
                if fix and fix["state"] == "EM VERIFICAÇÃO":
                    self.progress(f"correção aplicada, verificando: {c.title}")
                    ev2, ok2, why2 = self._execute(c)
                    reg = order.get("testes.suite")
                    has_reg = bool(reg and reg.id != c.id and reg.cmd and not self._status_for(reg)[0])
                    okr = None
                    if has_reg:
                        self.progress("regressão após correção")
                        evr, okr, whyr = self._execute(reg)
                        res_reg = {"check": reg.id, "status": PASS_BY_LEVEL[reg.level] if okr else FAIL,
                                   "detail": whyr, "evidence": asdict(evr) if evr else None}
                    state, reason = verify_fix(ev, ev2, ok2, okr, has_reg)
                    if state == "REPROVADA":
                        self.rollback(fix)  # desfaz só os arquivos desta correção
                        reason += "; alteração revertida"
                        state = "REVERTIDA"
                    fix["state"], fix["reason"] = state, reason
                    res = self._res(c, PASS_BY_LEVEL[c.level] if ok2 and state == "APROVADA" else FAIL,
                                    f"após correção: {why2} (antes: {why}) — correção {state}", ev2 if state != "REVERTIDA" else ev)
                    res["fixed"] = state == "APROVADA"
                    res["before"] = asdict(ev)
                    if has_reg:
                        res["regression"] = res_reg
                elif fix and fix["state"] == "AGUARDANDO AUTORIZAÇÃO":
                    res["detail"] += f" — correção proposta, não aplicada: {fix['reason']}"
            self.results[c.id] = res
        return self.results

    def _res(self, c: Check, status: str, detail: str, ev: Evidence | None) -> dict:
        return {"id": c.id, "title": c.title, "area": c.area, "level": LEVELS[c.level], "status": status, "detail": detail,
                "needs": c.needs, "cost_estimate_usd": c.cost_usd, "evidence": asdict(ev) if ev else None,
                "verified_by": "Verifier (independente do executor)" if ev else None}

def verify_fix(before: Evidence, after: Evidence | None, after_ok: bool | None, regression_ok: bool | None,
               has_regression: bool) -> tuple[str, str]:
    """Verificação INDEPENDENTE de uma correção: compara estado anterior e posterior a partir das evidências."""
    if after is None:
        return "INCONCLUSIVA", "a verificação não pôde ser repetida"
    n0 = before.extra.get("lint_count")
    n1 = after.extra.get("lint_count")
    improved = after_ok is True or (n0 is not None and n1 is not None and n1 < n0)
    if not improved:
        return "REPROVADA", "o problema não diminuiu após a correção"
    if has_regression and regression_ok is False:
        return "REPROVADA", "a correção causou regressão"
    if not has_regression or regression_ok is None:
        return "PARCIALMENTE VALIDADA", "melhorou, mas sem regressão executável que comprove o restante do comportamento"
    return ("APROVADA" if after_ok else "PARCIALMENTE VALIDADA",
            "problema resolvido e regressão aprovada" if after_ok else f"apontamentos reduzidos ({n0} → {n1}); regressão aprovada")



MAVE_VERSION = "2.0"


def report(project: dict, objective: str, disc: dict, checks: list[Check], results: dict, fixes: list, spent: float,
           started: float, run_id: int | None = None, engine: "Engine | None" = None) -> dict:
    items = [results[c.id] for c in checks if c.id in results]
    counts: dict[str, int] = {}
    for r in items:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    pending = [f"{r['title']}: {r['detail']}" for r in items if r["status"] in (NEED_CRED, NEED_AUTH, BLOCKED, NOT_TESTED, INCOMPLETE)]
    wt = disc.get("worktree") or {}
    body = {"run_id": run_id, "mave_version": MAVE_VERSION, "project": project.get("name"), "source": project.get("source"),
            "version": wt.get("label") or disc.get("commit"), "worktree": wt, "objective": objective,
            "permissions": {k: bool(project.get(k)) for k in ("allow_exec", "allow_fix", "allow_net", "allow_install")}
            | {"budget_usd": project.get("budget_usd", 0)},
            "plan_detail": plan_detail(objective, checks),
            "architecture": engine.arch.summary() if engine is not None and engine.arch is not None else None,
            "architecture_other_languages": engine.polyglot.summary() if engine is not None and engine.polyglot is not None else None,
            "ecosystems": engine.ecosystems if engine is not None else None,
            "issues": engine.issues if engine is not None else [],
            "environment": engine.env_info if engine is not None else {},
            "areas": interpret(objective), "discovery": disc,
            "plan": [{"id": c.id, "title": c.title, "level": LEVELS[c.level], "needs": c.needs, "depends": c.depends,
                      "cost_estimate_usd": c.cost_usd} for c in checks],
            "results": items, "counts_by_status": counts, "fixes": fixes, "spent_usd": round(spent, 6),
            "external_services": sorted({"provedores de IA (conexões da conta)" for r in items
                                         if r["id"] == "provedores.reais" and r["evidence"]}),
            "pending": pending, "started": started, "finished": time.time(),
            "note": "Cada item mostra o próprio estado e nível de prova; não há nota geral que esconda itens não validados."}
    body["report_sha256"] = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()
    return body


def verify_report(rep: dict) -> list[str]:
    """Verificador independente do RELATÓRIO: confere hash e reavalia cada item a partir da evidência."""
    problems = []
    body = {k: v for k, v in rep.items() if k != "report_sha256"}
    if hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest() != rep.get("report_sha256"):
        problems.append("hash do relatório não confere (alterado depois de gerado)")
    parsers = {"testes.suite": "pytest", "qualidade.ruff": "ruff", "api_web.ciclo": "smoke", "api_web.navegador": "pytest",
               "provedores.simulados": "scenarios"}
    for r in rep.get("results", []):
        approved = r["status"] in (REAL, SIM, LOCAL)
        if approved and not r.get("evidence"):
            problems.append(f"{r['id']}: aprovado sem evidência")
            continue
        if r["status"] == REAL and "real" not in r["level"] and "operacional" not in r["level"]:
            problems.append(f"{r['id']}: 'real' com nível {r['level']}")
        if r["status"] == SIM and "simulado" not in r["level"]:
            problems.append(f"{r['id']}: 'simulação' com nível {r['level']}")
        ev = r.get("evidence")
        if approved and ev and r["id"] in parsers and not ev["command"].startswith("[") and "correção" not in r.get("detail", ""):
            e = Evidence(**ev)
            if not Verifier.integrity(e):
                problems.append(f"{r['id']}: evidência adulterada (hash não confere)")
                continue
            ok, _ = Verifier.passed(parsers[r["id"]], e)
            if ok is not True:
                problems.append(f"{r['id']}: evidência não sustenta a aprovação")
    for f in rep.get("fixes", []):
        if f.get("state") == "APROVADA" and (not f.get("files") or not f.get("diff_sha256")):
            problems.append(f"correção em {f.get('check')}: aprovada sem diff registrado")
        if f.get("state") == "APROVADA" and not any(r.get("regression") for r in rep.get("results", []) if r["id"] == f.get("check")):
            problems.append(f"correção em {f.get('check')}: aprovada sem regressão")
    for it in rep.get("issues", []):
        if it.get("status") not in ("HIPÓTESE", "INCONCLUSIVO", "CONFIRMADA"):
            problems.append(f"problema {it.get('id')}: estado de diagnóstico inválido")
    return problems


def to_markdown(rep: dict) -> str:
    L = [f"# Validação autônoma — {rep['project']} (execução #{rep.get('run_id')})", "",
         f"Versão examinada: `{rep.get('version') or 'sem git'}` · objetivo: “{rep['objective']}” · áreas: {', '.join(rep['areas'])}",
         f"Gasto em serviços pagos: US$ {rep['spent_usd']} · hash do relatório: `{rep['report_sha256'][:16]}…`", "",
         "| verificação | nível de prova | estado | detalhe |", "|---|---|---|---|"]
    for r in rep["results"]:
        L.append(f"| {r['title']} | {r['level']} | **{r['status']}** | {str(r['detail']).replace('|', '/')[:200]} |")
    if rep["fixes"]:
        L += ["", "## Correções aplicadas (no espaço de trabalho; nada enviado ao repositório remoto)"]
        for f in rep["fixes"]:
            short = lambda xs: (", ".join(xs[:10]) + (f" … (+{len(xs) - 10})" if len(xs) > 10 else "")) or "nenhum"  # noqa: E731
            L.append(f"- `{f['command']}` → {len(f['files'])} arquivo(s): {short(f['files'])}; testes protegidos (revertidos): "
                     f"{len(f['tests_protected'])}: {short(f['tests_protected'])}; diff sha256 `{f['diff_sha256'][:12]}`")
    if rep["pending"]:
        L += ["", "## Pendências"] + [f"- {p}" for p in rep["pending"]]
    d = rep["discovery"]
    L += ["", "## Arquitetura descoberta", f"- Linguagens: {d['languages']}", f"- Frameworks: {', '.join(d['frameworks']) or '—'}",
          f"- Bancos: {', '.join(d['databases']) or '—'} · CI: {', '.join(d['ci']) or '—'} · Docker: {d['docker']}",
          f"- Testes: {d['tests']['files']} arquivos ({d['tests']['runner'] or 'sem executor'}) · rotas: {len(d['routes'])} · "
          f"variáveis de ambiente usadas: {len(d['env_vars'])}"]
    return "\n".join(L) + "\n"

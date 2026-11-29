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
AREAS = {  # palavras do objetivo → áreas de verificação
    "estrutura": ("estrutura", "arquitetura", "integridade", "compila", "sintaxe", "inicializ"),
    "testes": ("teste", "test", "regress", "unit", "integra", "funciona", "fluxo"),
    "qualidade": ("qualidade", "lint", "estilo", "padr"),
    "seguranca": ("segur", "segredo", "vulnerab", "credencia", "secur", "ataque"),
    "dependencias": ("depend", "pacote", "biblioteca", "vulnerab"),
    "desempenho": ("desempenho", "performance", "lent", "carga", "velocidade"),
    "api_web": ("api", "rota", "endpoint", "web", "servidor", "interface", "tela", "painel", "navega"),
    "provedores": ("provedor", "modelo", "ia ", "llm", "openai", "azure", "anthropic", "gemini", "roteador", "rotea",
                   "fallback", "consolida"),
}
ALL_WORDS = ("tudo", "completo", "completa", "inteiro", "integral", "geral", "todo", "everything", "full")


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
        "root": str(root), "commit": git_commit(root),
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
        checks.append(Check("qualidade.ruff", "Análise estática (ruff)", "qualidade", "static",
                            ["ruff", "check", "--output-format=concise", "."], "ruff", fix_cmd=["ruff", "check", "--fix", "-q", "."]))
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
    return Evidence(" ".join(cmd), p.returncode, round(time.time() - t0, 2), t0, shown,
                    hashlib.sha256(text.encode()).hexdigest(), len(text), None)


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
            n = len([ln for ln in out.splitlines() if _LINT_LINE.match(ln)])
            return ok, "sem apontamentos" if ok else f"{n} apontamentos"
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
        return hashlib.sha256(ev.output_tail.encode()).hexdigest() == ev.output_sha256 or "[… trecho omitido …]" in ev.output_tail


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
        self.spent = 0.0

    def _env(self) -> dict:
        keep = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT", "TEMP",
                                                             "TMP", "USERPROFILE", "APPDATA", "PLAYWRIGHT_BROWSERS_PATH", "CHROMIUM_PATH")}
        if self.project.get("allow_net", True):  # rede autorizada: proxy e certificados do ambiente (não são segredos do MAESTRO)
            keep.update({k: v for k, v in os.environ.items() if k.upper() in (
                "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE",
                "CURL_CA_BUNDLE", "PIP_INDEX_URL", "PIP_CERT", "NODE_EXTRA_CA_CERTS")})
        keep.update({"PYTHONIOENCODING": "utf-8", "CI": "1", "MAESTRO_MAVE": "1"})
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
        elif c.builtin == "declared_service":
            return self._declared_service(c)
        else:
            return None, None, "verificação desconhecida"
        out = _redact(out, list(self.secrets.values()))
        ev = Evidence(f"[verificação interna] {c.builtin}", 0 if ok else 1, round(time.time() - t0, 2), t0, out[-6000:],
                      hashlib.sha256(out[-6000:].encode()).hexdigest(), len(out[-6000:]), git_commit(root))
        return ev, ok, why

    def _declared_service(self, c: Check):
        import urllib.request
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
                    urllib.request.urlopen(base, timeout=2).read(1000)
                    ok = True
                    break
                except Exception:
                    time.sleep(1)
            lines.append(f"health {base}: {'ok' if ok else 'sem resposta'}")
            origin = re.match(r"^http://[^/]+", base)[0]
            for r in (decl.get("routes") or [])[:50]:
                try:
                    with urllib.request.urlopen(origin + r, timeout=10) as resp:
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

    def _try_fix(self, c: Check, ev: Evidence) -> dict | None:
        """Correção autorizada: só ferramenta determinística, nunca em testes, uma vez, com diff registrado."""
        if not (c.fix_cmd and self.project.get("allow_fix") and (Path(self.ws) / ".git").exists()):
            return None
        before = subprocess.run(["git", "-C", self.ws, "diff", "--stat"], capture_output=True, text=True).stdout
        run_cmd(c.fix_cmd, self.ws, self._env(), 300, list(self.secrets.values()), self.cancel)
        changed = subprocess.run(["git", "-C", self.ws, "diff", "--name-only"], capture_output=True, text=True).stdout.split()
        protected = [f for f in changed if TEST_FILE.search(f)]
        for f in protected:  # nunca alterar testes: desfaz
            subprocess.run(["git", "-C", self.ws, "checkout", "--", f], capture_output=True)
        diff = subprocess.run(["git", "-C", self.ws, "diff"], capture_output=True, text=True).stdout
        fix = {"check": c.id, "command": " ".join(c.fix_cmd), "files": [f for f in changed if f not in protected],
               "tests_protected": protected, "diff": _redact(diff, list(self.secrets.values()))[-20000:],
               "diff_sha256": hashlib.sha256(diff.encode()).hexdigest(), "had_previous_changes": bool(before.strip())}
        self.fixes.append(fix)
        return fix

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
            if ok is False:
                fix = self._try_fix(c, ev)
                if fix and fix["files"]:
                    self.progress(f"correção aplicada, repetindo: {c.title}")
                    ev2, ok2, why2 = self._execute(c)
                    res = self._res(c, PASS_BY_LEVEL[c.level] if ok2 else FAIL, f"após correção: {why2} (antes: {why})", ev2)
                    res["fixed"] = bool(ok2)
                    res["before"] = asdict(ev)
                    reg = order.get("testes.suite")  # regressão: a suíte roda de novo depois da correção
                    if reg and reg.id != c.id and reg.cmd and not reg.needs:
                        self.progress("regressão após correção")
                        evr, okr, whyr = self._execute(reg)
                        res["regression"] = {"check": reg.id, "status": PASS_BY_LEVEL[reg.level] if okr else FAIL,
                                             "detail": whyr, "evidence": asdict(evr) if evr else None}
            self.results[c.id] = res
        return self.results

    def _res(self, c: Check, status: str, detail: str, ev: Evidence | None) -> dict:
        return {"id": c.id, "title": c.title, "area": c.area, "level": LEVELS[c.level], "status": status, "detail": detail,
                "needs": c.needs, "cost_estimate_usd": c.cost_usd, "evidence": asdict(ev) if ev else None,
                "verified_by": "Verifier (independente do executor)" if ev else None}


def report(project: dict, objective: str, disc: dict, checks: list[Check], results: dict, fixes: list, spent: float,
           started: float, run_id: int | None = None) -> dict:
    items = [results[c.id] for c in checks if c.id in results]
    counts: dict[str, int] = {}
    for r in items:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    pending = [f"{r['title']}: {r['detail']}" for r in items if r["status"] in (NEED_CRED, NEED_AUTH, BLOCKED, NOT_TESTED, INCOMPLETE)]
    body = {"run_id": run_id, "project": project.get("name"), "version": disc.get("commit"), "objective": objective,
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
        if approved and ev and r["id"] in parsers and not ev["command"].startswith("["):
            ok, _ = Verifier.passed(parsers[r["id"]], Evidence(**ev))
            if ok is not True:
                problems.append(f"{r['id']}: evidência não sustenta a aprovação")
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

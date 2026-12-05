"""Motor de descoberta: coleta controlada → normalização → classificação → deduplicação → relevância → evidência.

Princípios (da especificação consolidada):

* Fontes intercambiáveis (``Source``). Só existem fontes LOCAIS (arquivos JSON/CSV do próprio usuário) e FIXTURES.
  Nenhuma fonte acessa a rede, contrata serviço ou usa API paga.
* Origem sempre rastreada: cada achado guarda de que fonte veio, o hash do registro bruto e quando foi coletado.
  Registros de fixture saem com ``origin="fixture"`` e o rótulo SIMULADO; nunca contam como descoberta real.
* Dados incompletos não são inventados nem descartados em silêncio: ganham marcas de qualidade. Só se descarta um
  registro sem organização ou sem descrição do problema (não há o que avaliar), e o descarte é contado.
* Informação desatualizada é marcada (``stale``) e perde relevância; não some.
* Nenhuma ação externa: o motor não contata ninguém. Contato comercial exige aprovação humana (MACS), fora daqui.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Protocol

ORIGINS = ("local", "fixture")  # "network" só para discovery.net.NetworkSource (política explícita)
MAX_RECORDS_PER_SOURCE = 10_000
MAX_FIELD = 2_000

# Categorias de problema e termos indicativos (pt-BR e en). Determinístico e auditável: sem modelo de linguagem.
CATEGORIES: dict[str, tuple[str, ...]] = {
    "custos": ("custo", "caro", "despesa", "desperdício", "desperdicio", "margem", "prejuízo", "prejuizo", "cost",
               "waste", "expense"),
    "atendimento": ("atendimento", "reclamação", "reclamacao", "cliente insatisfeito", "fila", "espera", "sac",
                    "complaint", "support", "churn"),
    "processos": ("manual", "planilha", "retrabalho", "atraso", "gargalo", "erro operacional", "processo",
                  "spreadsheet", "delay", "bottleneck", "rework"),
    "conformidade": ("multa", "auditoria", "lgpd", "conformidade", "fiscal", "regulat", "compliance", "fine",
                     "gdpr"),
    "tecnologia": ("sistema legado", "legado", "integração", "integracao", "fora do ar", "instabilidade",
                   "legacy", "outage", "integration", "downtime"),
}
CATEGORY_WEIGHT = {"conformidade": 1.0, "custos": 0.9, "processos": 0.8, "atendimento": 0.7, "tecnologia": 0.7}
REQUIRED = ("organization", "problem")
OPTIONAL = ("sector", "region", "source_url", "observed_at", "size")


class DiscoveryError(Exception):
    """Entrada inválida ou fonte recusada."""


@dataclass
class RawRecord:
    data: dict
    source: str
    origin: str
    fetched_at: str

    @property
    def raw_hash(self) -> str:
        return hashlib.sha256(json.dumps(self.data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


class Source(Protocol):
    name: str
    origin: str

    def fetch(self) -> list[RawRecord]: ...


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _check_file(path: Path) -> Path:
    p = Path(path)
    if not p.is_file():
        raise DiscoveryError(f"fonte inexistente: {p.name}")
    if p.stat().st_size > 20 * 1024 * 1024:
        raise DiscoveryError(f"fonte grande demais (> 20 MiB): {p.name}")
    return p


@dataclass
class JSONFileSource:
    """Lista de objetos JSON num arquivo local do usuário."""
    path: Path
    origin: str = "local"

    @property
    def name(self) -> str:
        return f"json:{Path(self.path).name}"

    def fetch(self) -> list[RawRecord]:
        p = _check_file(self.path)
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise DiscoveryError(f"JSON inválido em {p.name}: {exc}") from None
        if isinstance(data, dict):
            data = data.get("records", [])
        if not isinstance(data, list):
            raise DiscoveryError(f"{p.name}: esperado uma lista de registros")
        t = _now()
        return [RawRecord(d, self.name, self.origin, t) for d in data[:MAX_RECORDS_PER_SOURCE] if isinstance(d, dict)]


@dataclass
class CSVFileSource:
    """CSV local com cabeçalho (UTF-8)."""
    path: Path
    origin: str = "local"

    @property
    def name(self) -> str:
        return f"csv:{Path(self.path).name}"

    def fetch(self) -> list[RawRecord]:
        p = _check_file(self.path)
        t = _now()
        with p.open(encoding="utf-8", newline="") as fh:
            rows = []
            for i, row in enumerate(csv.DictReader(fh)):
                if i >= MAX_RECORDS_PER_SOURCE:
                    break
                rows.append(RawRecord({k: v for k, v in row.items() if k}, self.name, self.origin, t))
        return rows


@dataclass
class FixtureSource:
    """Registros fornecidos em código (testes e demonstração). Sempre ``origin='fixture'``: SIMULADO."""
    records: list[dict]
    label: str = "fixture"

    origin = "fixture"

    @property
    def name(self) -> str:
        return f"fixture:{self.label}"

    def fetch(self) -> list[RawRecord]:
        t = _now()
        return [RawRecord(dict(r), self.name, "fixture", t) for r in self.records]


@dataclass
class RecordsSource:
    """Registros enviados pelo próprio usuário pela plataforma (``origin='local'``: dado do usuário, não descoberta em
    rede). Mesmos limites dos arquivos: até ``MAX_RECORDS_PER_SOURCE`` objetos; o que não for objeto é ignorado."""
    records: list
    label: str = "plataforma"

    origin = "local"

    @property
    def name(self) -> str:
        return f"usuario:{self.label}"

    def fetch(self) -> list[RawRecord]:
        if not isinstance(self.records, list):
            raise DiscoveryError("registros devem ser uma lista de objetos")
        if len(self.records) > MAX_RECORDS_PER_SOURCE:
            raise DiscoveryError(f"mais de {MAX_RECORDS_PER_SOURCE} registros")
        t = _now()
        return [RawRecord(dict(r), self.name, "local", t) for r in self.records if isinstance(r, dict)]


@dataclass
class GitHubIssuesFileSource:
    """Issues PÚBLICAS do GitHub no formato da API REST v3 (``GET /repos/{dono}/{repo}/issues``), exportadas pelo
    próprio usuário (ex.: ``gh api repos/O/R/issues --paginate > issues.json``). O motor NÃO acessa a rede.

    Contrato usado (docs.github.com/rest/issues/issues): ``title``, ``body``, ``html_url``, ``updated_at`` (ISO 8601 UTC),
    ``state``, ``labels[].name``, ``pull_request`` (presente => é PR, ignorado). A organização é o dono do repositório
    (extraído de ``html_url``). Conteúdo público continua sujeito aos termos do GitHub e à licença de cada repositório:
    a atribuição fica em ``source_url`` de cada evidência."""
    path: Path
    origin: str = "local"
    _URL = re.compile(r"^https://github\.com/([A-Za-z0-9-]{1,39})/([\w.-]{1,100})/issues/\d{1,10}$")

    @property
    def name(self) -> str:
        return f"github-issues:{Path(self.path).name}"

    def fetch(self) -> list[RawRecord]:
        p = _check_file(self.path)
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise DiscoveryError(f"JSON inválido em {p.name}: {exc}") from None
        if isinstance(data, list) and data and all(isinstance(x, list) for x in data):
            data = [i for page in data for i in page]  # saída de --paginate --slurp: lista de páginas
        if not isinstance(data, list):
            raise DiscoveryError(f"{p.name}: esperado a lista de issues da API REST do GitHub")
        return github_issue_records(data, self.name, self.origin)


def github_issue_records(data: list, name: str, origin: str) -> list[RawRecord]:
    """Converte a lista de issues da API REST do GitHub em registros (compartilhado por arquivo e rede)."""
    t, out = _now(), []
    for it in data[:MAX_RECORDS_PER_SOURCE]:
        if not isinstance(it, dict) or "pull_request" in it:
            continue
        m = GitHubIssuesFileSource._URL.match(str(it.get("html_url") or ""))
        if not m:
            continue  # sem URL canônica não há como atribuir nem rastrear: não entra
        labels = [lb.get("name") for lb in it.get("labels") or [] if isinstance(lb, dict) and lb.get("name")]
        out.append(RawRecord({"organization": m.group(1), "problem": " — ".join(
            x for x in (it.get("title"), it.get("body")) if isinstance(x, str) and x),
            "sector": "software", "source_url": it["html_url"], "observed_at": it.get("updated_at"),
            "github_state": it.get("state"), "github_labels": labels[:20]}, name, origin, t))
    return out


def source_from_path(path: str | Path) -> Source:
    p = Path(path)
    if p.suffix.lower() == ".json":
        return JSONFileSource(p)
    if p.suffix.lower() == ".csv":
        return CSVFileSource(p)
    raise DiscoveryError(f"formato não suportado: {p.suffix or 'sem extensão'} (use .json ou .csv)")


# --- normalização ----------------------------------------------------------------------------------------------

_SUFFIXES = re.compile(r"\b(ltda|s\.?a\.?|me|epp|eireli|inc|llc|ltd|corp|co)\b\.?", re.I)
_CTRL = re.compile(r"[\x00-\x1f\x7f]")


def _clean(v) -> str | None:
    if v is None:
        return None
    s = _CTRL.sub(" ", str(v)).strip()
    s = re.sub(r"\s+", " ", s)[:MAX_FIELD]
    return s or None


def org_key(name: str) -> str:
    """Chave de deduplicação: sem acento, caixa, pontuação e sufixo societário."""
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    s = _SUFFIXES.sub(" ", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


_ISO = re.compile(r"(?P<date>\d{4}-\d{2}-\d{2})[T ](?P<time>\d{2}:\d{2}:\d{2})(?:\.(?P<frac>\d{1,9}))?"
                  r"(?P<tz>[Zz]|[+-]\d{2}:\d{2})?")


_DATE_ONLY = ("%Y-%m-%d", "%d/%m/%Y")


def instant_key(observed_instant: str | None, observed_at: str | None) -> str:
    """Chave cronológica comparável como texto: instante completo; data sem hora conta como o início do dia (UTC)."""
    if observed_instant:
        return observed_instant
    return f"{observed_at}T00:00:00.000000+00:00" if observed_at else ""


def _iso(d: datetime) -> str:
    return d.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _precision(v: str | None) -> str | None:
    if not v:
        return None
    for fmt in _DATE_ONLY:
        try:
            datetime.strptime(v, fmt)
            return "dia"
        except ValueError:
            pass
    return "instante"


def _parse_date(v: str | None) -> datetime | None:
    if not v:
        return None
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S", "%d/%m/%Y"):
        try:
            d = datetime.strptime(v, fmt)
            return d.astimezone(timezone.utc) if d.tzinfo else d.replace(tzinfo=timezone.utc)  # sempre UTC: mesmo instante, mesma data
        except ValueError:
            continue
    # ISO 8601 com fração de segundo e/ou espaço (ex.: toISOString() do JavaScript: 2024-01-01T00:00:00.123Z).
    # fromisoformat do Python 3.10 não aceita "Z" nem frações fora de 3/6 dígitos: normaliza antes.
    m = _ISO.fullmatch(v)
    if m:
        frac = (m["frac"] or "")[:6].ljust(6, "0") if m["frac"] else ""
        tz = "+00:00" if m["tz"] in ("Z", "z") else (m["tz"] or "")
        try:
            d = datetime.fromisoformat(f"{m['date']}T{m['time']}{'.' + frac if frac else ''}{tz}")
        except ValueError:
            return None
        return d.astimezone(timezone.utc) if d.tzinfo else d.replace(tzinfo=timezone.utc)  # sempre UTC: mesmo instante, mesma data
    return None


@dataclass
class Evidence:
    source: str
    origin: str
    raw_hash: str
    fetched_at: str
    source_url: str | None = None


@dataclass
class Finding:
    key: str
    organization: str
    problem: str
    categories: list[str]
    sector: str | None
    region: str | None
    observed_at: str | None
    quality: list[str]
    stale: bool
    relevance: float
    origin: str  # "local" se ALGUMA evidência for local; "fixture" se todas forem fixture
    evidence: list[Evidence] = field(default_factory=list)
    # N-24: instante completo em UTC quando a fonte deu hora; com só a data, precisão "dia" (nenhuma hora inventada)
    observed_instant: str | None = None
    observed_precision: str | None = None  # "instante" | "dia" | None

    @property
    def label(self) -> str:
        if self.origin == "fixture":
            return "SIMULADO — dado de fixture, não é descoberta real"
        return "REDE — fonte externa autorizada pelo operador" if self.origin == "network" else "LOCAL — dado do usuário"

    def as_dict(self) -> dict:
        d = asdict(self)
        d["label"] = self.label
        return d


_NEG = re.compile(r"(?:\b(?:sem|nao|nenhum|nenhuma|nunca|no|not|without|zero)\b\W+(?:\w+\W+)?)$")


def _ascii(s: str) -> str:
    return unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()


def classify(text: str) -> list[str]:
    """Categorias cujos termos aparecem SEM negação logo antes ("sem multa", "no complaints" não contam)."""
    t = _ascii(text)
    out = []
    for cat, terms in CATEGORIES.items():
        hit = False
        for term in terms:
            for mt in re.finditer(re.escape(_ascii(term)), t):
                if not _NEG.search(t[max(0, mt.start() - 40):mt.start()]):
                    hit = True
                    break
            if hit:
                break
        if hit:
            out.append(cat)
    return out


def relevance(categories: list[str], quality: list[str], stale: bool, n_sources: int) -> float:
    """0–1, determinística: gravidade da categoria, completude, atualidade e corroboração por fontes distintas."""
    if not categories:
        base = 0.2
    else:
        base = max(CATEGORY_WEIGHT[c] for c in categories) + 0.05 * (len(categories) - 1)
    base -= 0.08 * len(quality)
    if stale:
        base *= 0.5
    base += min(0.15, 0.05 * (n_sources - 1))
    return round(max(0.0, min(1.0, base)), 3)


@dataclass
class Report:
    findings: list[Finding]
    collected: int
    discarded: int
    duplicates_merged: int
    sources: list[str]
    errors: list[str]
    generated_at: str

    @property
    def simulated_only(self) -> bool:
        return bool(self.findings) and all(f.origin == "fixture" for f in self.findings)

    def as_dict(self) -> dict:
        return {"generated_at": self.generated_at, "collected": self.collected, "discarded": self.discarded,
                "duplicates_merged": self.duplicates_merged, "sources": self.sources, "errors": self.errors,
                "simulated_only": self.simulated_only, "findings": [f.as_dict() for f in self.findings]}


def _authorized_network(s) -> bool:
    """Origem "network" só vale para a fonte de rede do próprio motor (isinstance, não um atributo declarado)."""
    from .net import NetworkSource  # import tardio: o motor funciona sem o módulo de rede
    return isinstance(s, NetworkSource) and s.origin == "network"


def run(sources: Iterable[Source], max_age_days: int = 365, now: datetime | None = None) -> Report:
    """Executa o pipeline completo. Uma fonte com erro não derruba as outras: o erro vai para o relatório."""
    now = now or datetime.now(timezone.utc)
    raw: list[RawRecord] = []
    names, errors = [], []
    for s in sources:
        if getattr(s, "origin", None) not in ORIGINS and not _authorized_network(s):
            errors.append(f"{getattr(s, 'name', '?')}: origem não permitida")
            continue
        names.append(s.name)
        try:
            raw.extend(s.fetch())
        except DiscoveryError as exc:
            errors.append(str(exc))
    merged: dict[str, Finding] = {}
    discarded = dup = 0
    for r in raw:
        d = {k.strip().lower(): v for k, v in r.data.items() if isinstance(k, str)}
        org, prob = _clean(d.get("organization") or d.get("empresa")), _clean(d.get("problem") or d.get("problema"))
        if not org or not prob or not org_key(org):
            discarded += 1
            continue
        quality = [f"sem {k}" for k in OPTIONAL if not _clean(d.get(k))]
        obs = _parse_date(_clean(d.get("observed_at")))
        if _clean(d.get("observed_at")) and obs is None:
            quality.append("data inválida")
        elif obs is not None and (obs - now).days >= 1:
            # data no futuro: não pode valer como "a mais recente" nem impedir que o achado envelheça
            quality.append("data no futuro")
            obs = None
        stale = bool(obs and (now - obs).days > max_age_days)
        prec = _precision(_clean(d.get("observed_at"))) if obs else None
        inst = _iso(obs) if obs and prec == "instante" else None
        ev = Evidence(r.source, r.origin, r.raw_hash, r.fetched_at, _clean(d.get("source_url")))
        cats = classify(prob)
        key = hashlib.sha256(f"{org_key(org)}|{','.join(sorted(cats)) or org_key(prob)[:60]}".encode()).hexdigest()[:16]
        f = merged.get(key)
        if f is None:
            merged[key] = Finding(key, org, prob, cats, _clean(d.get("sector")), _clean(d.get("region")),
                                  obs.date().isoformat() if obs else None, quality, stale, 0.0, r.origin, [ev],
                                  inst, prec)
            continue
        dup += 1
        if all(e.raw_hash != ev.raw_hash or e.source != ev.source for e in f.evidence):
            f.evidence.append(ev)
        f.quality = sorted(set(f.quality) & set(quality))  # outra fonte pode completar o que faltava
        for attr in ("sector", "region"):
            if not getattr(f, attr):
                setattr(f, attr, _clean(d.get(attr)))
        new_key = instant_key(inst, obs.date().isoformat() if obs else None)
        if obs and new_key > instant_key(f.observed_instant, f.observed_at):  # instante real, não só a data
            f.observed_at, f.stale, f.observed_instant, f.observed_precision = obs.date().isoformat(), stale, inst, prec
        if r.origin == "local":
            f.origin = "local"
        elif r.origin == "network" and f.origin == "fixture":
            f.origin = "network"
    for f in merged.values():
        f.relevance = relevance(f.categories, f.quality, f.stale, len({e.source for e in f.evidence}))
    findings = sorted(merged.values(), key=lambda f: (-f.relevance, f.organization.lower(), f.key))
    return Report(findings, len(raw), discarded, dup, names, errors, _now())

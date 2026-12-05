"""Confiança no avaliador automático (verificador) — defesa contra feedback comprometido.

Problema (BENCHMARK.md, cenário ``adversarial_feedback``): quando o roteador aprende de um verificador e esse
verificador passa a mentir, o próprio aprendizado vira o vetor de ataque. Nenhum sinal interno distingue "o
especialista piorou" de "o juiz passou a mentir" — é preciso uma evidência INDEPENDENTE.

Mecanismo (não conhece o ataque, a categoria nem o momento):

* **auditoria por amostragem**: uma fração ``rate`` das tarefas (sorteio determinístico pelo id) também passa por
  uma checagem de referência (em produção: conferência humana ou ferramenta exata; em benchmark: o gabarito), com
  custo próprio;
* **confiança por categoria**: Beta(concordâncias, discordâncias) entre o veredito do verificador e a referência,
  com esquecimento (``decay``) para acompanhar um juiz que muda com o tempo;
* **quarentena**: se a confiança média ficar abaixo de ``threshold`` (com pelo menos ``min_audits`` auditorias), o
  feedback do verificador naquela categoria é IGNORADO (não é invertido: inverter confiaria na consistência do
  atacante). Sai da quarentena quando a confiança volta acima de ``threshold + hysteresis``;
* tarefas auditadas ensinam o roteador com a referência, não com o verificador; em quarentena a taxa de auditoria
  sobe ``boost`` vezes, para o roteador continuar aprendendo por evidência confiável enquanto o juiz não é usável.

Limites: com ``rate`` = 0 não há defesa; um juiz que mente só fora das amostras auditadas não é detectável por
construção se o sorteio for previsível pelo atacante (aqui o sorteio usa uma semente secreta do operador).
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field

from .specialists import stable_rng


@dataclass
class VerifierTrust:
    rate: float = 0.1
    threshold: float = 0.7
    hysteresis: float = 0.1
    decay: float = 0.85
    min_audits: int = 4
    secret: str = "auditoria"
    boost: float = 4.0  # em quarentena, audita ``boost``x mais (reaprende pela referência; só encarece sob suspeita)
    # None: regra da média (Beta média < threshold). Número c em (0,5; 1): quarentena só quando
    # P(acerto do juiz < threshold | auditorias) >= c — exige EVIDÊNCIA, não só média baixa (menos alarme falso);
    # liberação quando essa probabilidade cai abaixo de 1 - c.
    confidence: float | None = None
    # CUSUM de Bernoulli (sem esquecimento, piso 0): acumula a razão de verossimilhança "juiz com acerto cusum_bad"
    # contra "juiz com acerto cusum_good" a cada auditoria; quarentena quando passa de cusum_h. Pega ataques
    # PARCIAIS e TARDIOS que a Beta com esquecimento (≈ 1/(1-decay) auditorias efetivas) não acumula. None = desligado.
    cusum_h: float | None = None
    cusum_good: float = 0.85
    cusum_bad: float = 0.55
    suspect_frac: float | None = None  # ex.: 0.5 — sob suspeita a auditoria sobe ``boost``x (só com cusum_h)
    _ab: dict[str, list[float]] = field(default_factory=dict)
    _n: dict[str, int] = field(default_factory=dict)
    quarantined: set[str] = field(default_factory=set)

    def __post_init__(self):
        if not 0.0 <= self.rate <= 1.0:
            raise ValueError("rate deve estar em [0, 1]")
        if not 0.5 < self.threshold < 1.0 or self.threshold + self.hysteresis > 1.0:
            raise ValueError("threshold em (0,5; 1) e threshold + hysteresis <= 1")
        if not 0.0 < self.decay <= 1.0:
            raise ValueError("decay em (0, 1]")
        if self.confidence is not None and not 0.5 < self.confidence < 1.0:
            raise ValueError("confidence em (0,5; 1)")
        if self.cusum_h is not None and (not self.cusum_h > 0 or not 0.0 < self.cusum_bad < self.cusum_good < 1.0):
            raise ValueError("cusum_h > 0 e 0 < cusum_bad < cusum_good < 1")
        self._llr = (math.log(self.cusum_bad / self.cusum_good),
                     math.log((1.0 - self.cusum_bad) / (1.0 - self.cusum_good)))

    # True: além da categoria ("text.reverse"), acumula evidência no DOMÍNIO ("text"). Categorias finas recebem poucas
    # auditorias; o domínio junta as irmãs e detecta antes. Quarentena do domínio vale para todas as suas categorias.
    pool_domain: bool = False
    last_changes: list = field(default_factory=list)
    _cusum: dict[str, float] = field(default_factory=dict)
    cusum_killed: bool = False

    def cusum_active(self) -> bool:
        """CUSUM configurado E não desligado. Desligamento imediato, sem reiniciar: ``MAESTRO_CUSUM_KILL=1`` no
        ambiente (vale para todos os objetos do processo, lido a cada auditoria) ou ``self.cusum_killed = True``.
        Desligado: não cria quarentena nem eleva a auditoria; quarentenas existentes seguem a regra Beta."""
        return (self.cusum_h is not None and not self.cusum_killed
                and os.environ.get("MAESTRO_CUSUM_KILL", "").strip() not in ("1", "true", "yes"))

    def _keys(self, category: str) -> list[str]:
        if self.pool_domain and "." in category:
            return [category, category.split(".", 1)[0]]
        return [category]

    def should_audit(self, task_id: str, category: str | None = None) -> bool:
        hot = category is not None and (not self.usable(category) or self.suspicious(category))
        r = min(1.0, self.rate * (self.boost if hot else 1.0))
        return r > 0 and stable_rng("audit", self.secret, task_id).random() < r

    def trust(self, category: str) -> float:
        a, b = self._ab.get(category, (1.0, 1.0))
        return a / (a + b)

    def record(self, category: str, verdict: float, reference_ok: bool) -> str | None:
        """Registra uma auditoria. Devolve "quarantine"/"release" quando o estado de alguma chave (categoria ou
        domínio) muda, senão None; ``last_changes`` lista as mudanças [(chave, estado), ...]."""
        agree = (verdict >= 0.5) == bool(reference_ok)
        self.last_changes = []
        for key in self._keys(category):
            ch = self._record_key(key, agree)
            if ch:
                self.last_changes.append((key, ch))
        states = [c for _, c in self.last_changes]
        return "quarantine" if "quarantine" in states else ("release" if states else None)

    def _record_key(self, key: str, agree: bool) -> str | None:
        a, b = self._ab.get(key, [1.0, 1.0])
        a, b = a * self.decay + (1.0 if agree else 0.0), b * self.decay + (0.0 if agree else 1.0)
        self._ab[key] = [a, b]
        self._n[key] = self._n.get(key, 0) + 1
        if self.confidence is not None:
            p_bad = beta_cdf(self.threshold, a, b)
            enter, leave = p_bad >= self.confidence, p_bad <= 1.0 - self.confidence
        else:
            t = a / (a + b)
            enter, leave = t < self.threshold, t >= self.threshold + self.hysteresis
        if self.cusum_active():
            c = max(0.0, self._cusum.get(key, 0.0) + self._llr[0 if agree else 1])
            if c > self.cusum_h and key not in self.quarantined:
                enter, c = True, 0.0
            self._cusum[key] = c
        if key not in self.quarantined and self._n[key] >= self.min_audits and enter:
            self.quarantined.add(key)
            return "quarantine"
        if key in self.quarantined and leave:
            self.quarantined.discard(key)
            return "release"
        return None

    def suspicious(self, category: str) -> bool:
        """Evidência parcial (CUSUM acima de ``suspect_frac`` do limiar): audita mais para decidir mais cedo."""
        if not self.cusum_active() or self.suspect_frac is None:
            return False
        return any(self._cusum.get(k, 0.0) > self.cusum_h * self.suspect_frac for k in self._keys(category))

    def cusum(self, key: str) -> float:
        return self._cusum.get(key, 0.0)

    def usable(self, category: str) -> bool:
        return not any(k in self.quarantined for k in self._keys(category))

def beta_cdf(x: float, a: float, b: float) -> float:
    """P(X <= x) para X ~ Beta(a, b), a, b > 0 (função beta incompleta regularizada; fração contínua de Lentz)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    if x > (a + 1.0) / (a + b + 2.0):  # simetria: a fração converge rápido só deste lado
        return 1.0 - beta_cdf(1.0 - x, b, a)
    ln_front = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)
    tiny, f, c, d = 1e-300, 1.0, 1.0, 0.0
    for i in range(400):
        m = i // 2
        if i == 0:
            num = 1.0
        elif i % 2 == 0:
            num = m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m))
        else:
            num = -((a + m) * (a + b + m) * x) / ((a + 2 * m) * (a + 2 * m + 1))
        d = 1.0 + num * d
        d = tiny if abs(d) < tiny else d
        c = 1.0 + num / c
        c = tiny if abs(c) < tiny else c
        d = 1.0 / d
        f *= c * d
        if abs(1.0 - c * d) < 1e-12:
            break
    return math.exp(ln_front) * (f - 1.0) / a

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

    def should_audit(self, task_id: str, category: str | None = None) -> bool:
        r = min(1.0, self.rate * (self.boost if category in self.quarantined else 1.0))
        return r > 0 and stable_rng("audit", self.secret, task_id).random() < r

    def trust(self, category: str) -> float:
        a, b = self._ab.get(category, (1.0, 1.0))
        return a / (a + b)

    def record(self, category: str, verdict: float, reference_ok: bool) -> str | None:
        """Registra uma auditoria. Devolve "quarantine"/"release" quando o estado muda, senão None."""
        agree = (verdict >= 0.5) == bool(reference_ok)
        a, b = self._ab.get(category, [1.0, 1.0])
        a, b = a * self.decay + (1.0 if agree else 0.0), b * self.decay + (0.0 if agree else 1.0)
        self._ab[category] = [a, b]
        self._n[category] = self._n.get(category, 0) + 1
        t = a / (a + b)
        if category not in self.quarantined and self._n[category] >= self.min_audits and t < self.threshold:
            self.quarantined.add(category)
            return "quarantine"
        if category in self.quarantined and t >= self.threshold + self.hysteresis:
            self.quarantined.discard(category)
            return "release"
        return None

    def usable(self, category: str) -> bool:
        return category not in self.quarantined

"""Maestro — núcleo de coordenação adaptativa (prova de conceito)."""

__version__ = "0.4.0"

import logging as _logging  # noqa: E402


from .coordinator import Coordinator
from .evaluation import Evaluator, summarize
from .isolation import IsolatedSpecialist
from .knowledge import KnowledgeBase
from .memory import Episode, ExperienceStore
from .policy import PolicyGate
from .resilience import CircuitBreaker, SpecialistTimeout
from .routing import AdaptiveRouter, CascadeRouter, FixedRouter, Router, RuleBasedRouter
from .specialists import (FunctionSpecialist, InvalidInput, SimulatedSpecialist, Specialist, SpecialistError,
                          ToolSpecialist)
from .types import Decision, Evaluation, Outcome, SpecialistOutput, Task

# Biblioteca não imprime nada a menos que a aplicação configure logging
# (ver maestro.observability.configure_logging).
_logging.getLogger("maestro").addHandler(_logging.NullHandler())

__all__ = [
    "AdaptiveRouter", "CascadeRouter", "CircuitBreaker", "Coordinator", "Decision", "Episode", "Evaluation",
    "Evaluator", "ExperienceStore", "FixedRouter", "FunctionSpecialist", "IsolatedSpecialist", "InvalidInput", "KnowledgeBase",
    "Outcome", "PolicyGate", "Router", "RuleBasedRouter", "SimulatedSpecialist", "Specialist", "SpecialistError",
    "SpecialistOutput", "SpecialistTimeout", "Task", "ToolSpecialist", "summarize", "__version__",
]

"""Maestro — núcleo de coordenação adaptativa (prova de conceito)."""

__version__ = "0.2.0"

from .coordinator import Coordinator
from .evaluation import Evaluator, summarize
from .knowledge import KnowledgeBase
from .memory import Episode, ExperienceStore
from .policy import PolicyGate
from .resilience import CircuitBreaker, SpecialistTimeout
from .routing import AdaptiveRouter, CascadeRouter, FixedRouter, Router, RuleBasedRouter
from .specialists import (FunctionSpecialist, InvalidInput, SimulatedSpecialist, Specialist, SpecialistError,
                          ToolSpecialist)
from .types import Decision, Evaluation, Outcome, SpecialistOutput, Task

__all__ = [
    "AdaptiveRouter", "CascadeRouter", "CircuitBreaker", "Coordinator", "Decision", "Episode", "Evaluation",
    "Evaluator", "ExperienceStore", "FixedRouter", "FunctionSpecialist", "InvalidInput", "KnowledgeBase",
    "Outcome", "PolicyGate", "Router", "RuleBasedRouter", "SimulatedSpecialist", "Specialist", "SpecialistError",
    "SpecialistOutput", "SpecialistTimeout", "Task", "ToolSpecialist", "summarize", "__version__",
]

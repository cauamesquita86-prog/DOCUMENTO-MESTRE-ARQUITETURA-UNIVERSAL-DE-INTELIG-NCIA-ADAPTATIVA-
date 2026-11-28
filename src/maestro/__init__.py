"""Maestro — núcleo de coordenação adaptativa (prova de conceito)."""

__version__ = "0.1.0"

from .coordinator import Coordinator
from .evaluation import Evaluator, summarize
from .memory import Episode, ExperienceStore
from .routing import AdaptiveRouter, FixedRouter, Router, RuleBasedRouter
from .specialists import FunctionSpecialist, SimulatedSpecialist, Specialist, SpecialistError
from .types import Decision, Evaluation, Outcome, SpecialistOutput, Task

__all__ = [
    "AdaptiveRouter", "Coordinator", "Decision", "Episode", "Evaluation", "Evaluator", "ExperienceStore",
    "FixedRouter", "FunctionSpecialist", "Outcome", "Router", "RuleBasedRouter", "SimulatedSpecialist",
    "Specialist", "SpecialistError", "SpecialistOutput", "Task", "summarize", "__version__",
]

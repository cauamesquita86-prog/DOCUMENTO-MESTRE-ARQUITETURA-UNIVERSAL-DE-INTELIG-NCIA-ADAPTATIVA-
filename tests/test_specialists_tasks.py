import random

import pytest

from maestro.specialists import (
    SOLVERS, SimulatedSpecialist, SpecialistError, UnsupportedTask, corrupt, solve_arith, solve_bool, solve_sort,
)
from maestro.tasks import GENERATORS, make_task
from maestro.types import Task


@pytest.mark.parametrize("category", sorted(GENERATORS))
def test_solvers_agree_with_independent_ground_truth(category):
    rng = random.Random(123)
    for i in range(300):
        task = make_task(category, rng, f"t{i}")
        assert SOLVERS[category](task.payload) == task.expected, task


def test_arith_is_safe():
    assert solve_arith("2 + 3 * (-4)") == -10
    for bad in ["__import__('os')", "2 ** 10", "1 / 2", "x + 1"]:
        with pytest.raises(SpecialistError):
            solve_arith(bad)


def test_bool_and_sort():
    assert solve_bool("(not (True and False)) or False") is True
    with pytest.raises(SpecialistError):
        solve_bool("1 and True")
    assert solve_sort([3, -1, 2, 2]) == [-1, 2, 2, 3]


@pytest.mark.parametrize("value", [True, 0, 7, "ab", "a", "", [1, 2], [5], [], 1.5])
def test_corrupt_always_changes_value(value):
    rng = random.Random(0)
    for _ in range(20):
        assert corrupt(value, rng) != value


def test_can_handle_hierarchy():
    s = SimulatedSpecialist("s", ("math",), {"math": 1.0}, 1.0, 0.1)
    g = SimulatedSpecialist("g", ("*",), {"*": 1.0}, 1.0, 0.1)
    assert s.can_handle("math.arith") and s.can_handle("math")
    assert not s.can_handle("mathx.arith") and not s.can_handle("text.upper")
    assert g.can_handle("anything.at_all")


def test_simulated_noise_matches_reliability_and_is_deterministic():
    s = SimulatedSpecialist("s", ("math",), {"math": 0.7}, 1.0, 0.1, seed=5)
    rng = random.Random(1)
    tasks = [make_task("math.arith", rng, f"t{i}") for i in range(4000)]
    hits = [s.solve(t).value == t.expected for t in tasks]
    assert abs(sum(hits) / len(hits) - 0.7) < 0.03
    # mesma tarefa, mesmo especialista, mesma tentativa -> mesmo resultado
    assert [s.solve(t).value for t in tasks[:50]] == [s.solve(t).value for t in tasks[:50]]


def test_unsupported_and_failures():
    s = SimulatedSpecialist("s", ("math",), {"math": 1.0}, 1.0, 0.1, failure_rate=1.0)
    with pytest.raises(UnsupportedTask):
        s.solve(Task("x", "text.upper", "a", "A"))
    with pytest.raises(SpecialistError):
        s.solve(Task("y", "math.arith", "1 + 1", 2))


def test_invalid_reliability_rejected():
    with pytest.raises(ValueError):
        SimulatedSpecialist("s", ("math",), {"math": 1.5}, 1.0, 0.1)

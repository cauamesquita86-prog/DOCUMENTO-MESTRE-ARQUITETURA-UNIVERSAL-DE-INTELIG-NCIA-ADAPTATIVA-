"""Teste diferencial: o ``can_handle`` indexado tem de concordar com a definição original (varredura linear)."""
import random

from maestro.specialists import ToolSpecialist


def _reference(domains, category):
    return any(d == "*" or d == category or category.startswith(d + ".") for d in domains)


def test_indexed_can_handle_matches_linear_definition_on_random_inputs():
    rng = random.Random(2026)
    atoms = ["a", "b", "ab", "math", "text", "", "x.y", "a.b", "*", "m"]
    for _ in range(4000):
        doms = tuple(".".join(rng.choice(atoms) for _ in range(rng.randint(1, 3))) for _ in range(rng.randint(0, 6)))
        cat = ".".join(rng.choice(atoms) for _ in range(rng.randint(1, 4)))
        s = ToolSpecialist("t", doms) if doms else ToolSpecialist("t", ("zz",))
        if not doms:
            s.domains = ()
        assert s.can_handle(cat) == _reference(s.domains, cat), (s.domains, cat)


def test_reassigning_domains_invalidates_the_index():
    s = ToolSpecialist("t", ("math",))
    assert s.can_handle("math.arith") and not s.can_handle("text.upper")
    s.domains = ("text",)
    assert s.can_handle("text.upper") and not s.can_handle("math.arith")
    s.domains = ("*",)
    assert s.can_handle("qualquer.coisa")
    assert not ToolSpecialist("t", ("math",)).can_handle("mathx.arith")  # prefixo sem ponto não cobre

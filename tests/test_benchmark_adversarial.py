"""Cenário adversarial: juiz comprometido inverte o julgamento de texto a partir do passo 300, para TODOS os que
dependem do verificador (comparação justa)."""
from maestro import benchmark as B
from maestro.tasks import make_task
import random


def test_adversarial_verifier_inverts_only_after_start_and_only_text():
    t = {"now": 0.0}
    v = B.adversarial_verifier(1, lambda: t["now"])
    honest = B.noisy_verifier(1)
    rng = random.Random(0)
    txt = next(x for x in (make_task(c, rng, f"id{i}") for i, c in enumerate(B.KNOWN_CATEGORIES * 5))
               if x.category.startswith("text"))
    mth = next(x for x in (make_task(c, rng, f"m{i}") for i, c in enumerate(B.KNOWN_CATEGORIES * 5))
               if not x.category.startswith("text"))
    assert v(txt, txt.expected) == honest(txt, txt.expected)
    t["now"] = 300.0
    assert v(txt, txt.expected) == 1.0 - honest(txt, txt.expected)
    assert v(mth, mth.expected) == honest(mth, mth.expected)


def test_cascade_also_uses_the_compromised_judge():
    sc = B.SCENARIOS["adversarial_feedback"]
    c = B.build_coordinator(sc, "cascade", 0, B.default_roster(0), clock=lambda: 999.0)
    rng = random.Random(1)
    txt = next(x for x in (make_task(c2, rng, f"z{i}") for i, c2 in enumerate(B.KNOWN_CATEGORIES * 5))
               if x.category.startswith("text"))
    assert c.verifier(txt, txt.expected) == 1.0 - B.noisy_verifier(0)(txt, txt.expected)

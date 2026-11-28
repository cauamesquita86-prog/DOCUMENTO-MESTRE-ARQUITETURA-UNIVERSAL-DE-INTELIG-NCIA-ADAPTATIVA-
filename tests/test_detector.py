"""Critérios do detector de mudança (P4), medidos em sementes de validação.

Avaliação completa e tabela comparativa: ``python scripts/evaluate_detector.py``.
"""
import importlib.util
import math
from pathlib import Path

import pytest

from maestro.routing import AdaptiveRouter, PageHinkley

_spec = importlib.util.spec_from_file_location("evaldet", Path(__file__).resolve().parents[1] / "scripts/evaluate_detector.py")
evaldet = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(evaldet)
SEEDS = range(1000, 1080)


@pytest.fixture(scope="module")
def new():
    return evaldet.evaluate(True, SEEDS)


@pytest.fixture(scope="module")
def old():
    return evaldet.evaluate(False, SEEDS)


def test_false_alarms_below_one_per_thousand_for_every_noise_level(new):
    for name, r in new.items():
        assert r["fa_per_1000"] < 1.0, (name, r)


def test_regression_noisy_specialists_no_longer_flood_alarms(old, new):
    assert old["estável p=0,60"]["fa_per_1000"] > 5      # problema original reproduzido
    assert new["estável p=0,60"]["fa_per_1000"] < 0.2


def test_real_changes_detected(new):
    for name in ("queda abrupta 0,95→0,30", "queda pequena 0,95→0,75", "degradação gradual 0,95→0,30",
                 "melhora 0,40→0,90"):
        assert new[name]["recall"] == 1.0, name
    assert new["queda ruidosa 0,80→0,40"]["recall"] >= 0.95
    assert new["queda abrupta 0,95→0,30"]["delay_median"] <= 10


def test_low_noise_sensitivity_preserved(old, new):
    for name in ("queda abrupta 0,95→0,30", "queda pequena 0,95→0,75", "degradação gradual 0,95→0,30"):
        assert new[name]["delay_median"] <= old[name]["delay_median"] * 1.25, name


def test_regression_missing_data_ignored():
    d = PageHinkley()
    for _ in range(50):
        d.update(1.0)
    d.update(float("nan"))
    d.update(None)
    assert d.n == 50 and not math.isnan(d.mean)
    hits = [d.update(0.0) for _ in range(40)]
    assert "decrease" in hits  # continua detectando após dados ausentes


def test_insufficient_samples_never_alarm():
    d = PageHinkley(min_samples=10)
    assert all(d.update(0.0 if i % 2 else 1.0) is None for i in range(9))


def test_independent_baselines_and_simultaneous_changes():
    """Detectores por (categoria, especialista): mudanças simultâneas em dois especialistas
    com distribuições diferentes são detectadas, e um terceiro estável não alarma."""
    import random
    r = AdaptiveRouter(change_detection=True)
    rng = random.Random(3)
    for i in range(800):
        changed = i >= 400
        r.update("math.a", "precise", float(rng.random() < (0.30 if changed else 0.97)), 1, 0.1)
        r.update("math.a", "noisy", float(rng.random() < (0.20 if changed else 0.70)), 1, 0.1)
        r.update("math.a", "stable", float(rng.random() < 0.80), 1, 0.1)
    alarmed = {e["specialist"] for e in r.events if e["direction"] == "decrease" and e["update"] > 400 * 3}
    early = [e for e in r.events if e["update"] <= 400 * 3]
    assert {"precise", "noisy"} <= alarmed and "stable" not in alarmed
    assert len(early) <= 1


def test_legacy_mode_still_available_and_snapshot_compatible():
    a = AdaptiveRouter(change_detection=True, ph_scale_by_variance=False)
    for i in range(30):
        a.update("x.y", "s", float(i % 2), 1, 1)
    b = AdaptiveRouter(change_detection=True)
    b.load_state_dict(a.state_dict())
    assert b.ph_scale_by_variance is False
    st = a.state_dict()
    st["params"].pop("ph_scale_by_variance")  # snapshot v0.2.0
    AdaptiveRouter(change_detection=True).load_state_dict(st)

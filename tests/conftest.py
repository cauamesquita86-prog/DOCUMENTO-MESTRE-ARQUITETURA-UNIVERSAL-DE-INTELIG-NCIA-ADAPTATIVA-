"""Classificação dos testes por categoria (``pytest -m <categoria>``).

A categoria vem do arquivo; testes de regressão e segurança são marcados
também pelo nome. Assim, ``pytest -m security`` executa todos os testes de
segurança, onde quer que estejam.
"""
import pytest

FILE_MARKERS = {
    "test_specialists_tasks.py": ["unit"],
    "test_routing.py": ["unit"],
    "test_coordinator_memory.py": ["integration"],
    "test_v2_core.py": ["unit"],
    "test_v2_memory_policy_knowledge.py": ["integration"],
    "test_adapters.py": ["integration"],
    "test_benchmark.py": ["benchmark"],
    "test_demo.py": ["integration", "security"],
    "test_load.py": ["performance"],
    "test_redact.py": ["security"],
    "test_config_secrets.py": ["security"],
    "test_site.py": ["e2e"],
    "test_examples.py": ["integration"],
    "test_audit_2026_11_28.py": ["unit"],
    "test_detector.py": ["unit"],
    "test_isolation.py": ["isolation"],
    "test_concurrency.py": ["concurrency"],
    "test_persistence.py": ["integration", "recovery"],
    "test_cli_observability.py": ["ux"],
    "test_showcase.py": ["integration", "isolation", "ux"],
    "test_server.py": ["web", "security"],
    "test_web_ui.py": ["web", "e2e"],
    "test_platform.py": ["platform", "security", "integration"],
    "test_platform_ui.py": ["platform", "web", "e2e"],
    "test_platform_v07.py": ["platform", "security", "integration"],
    "test_v08_security.py": ["security", "regression"],
    "test_platform_v08.py": ["platform", "integration"],
    "test_v09_robustness.py": ["platform", "recovery", "regression"],
    "test_v091_usability.py": ["platform", "regression"],
    "test_nuvem.py": ["platform", "regression"],
    "test_azure.py": ["platform", "regression"],
    "test_mave.py": ["platform", "regression"],
    "test_mave2.py": ["platform", "regression"],
    "test_mave_langs.py": ["platform", "regression"],
    "test_i18n.py": ["platform", "web", "e2e"],
    "test_docs_i18n.py": ["regression"],
    "test_permanent_ids.py": ["platform", "regression"],
}
NAME_MARKERS = {"regression": ["regression"], "inject": ["security"], "safe": ["security"], "tamper": ["security"],
                "secret": ["security"], "validation": ["security"], "snapshot": ["security"]}


def pytest_collection_modifyitems(items):
    for item in items:
        for m in FILE_MARKERS.get(item.path.name, []):
            item.add_marker(getattr(pytest.mark, m))
        for key, ms in NAME_MARKERS.items():
            if key in item.name:
                for m in ms:
                    item.add_marker(getattr(pytest.mark, m))

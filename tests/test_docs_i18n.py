"""Documentação bilíngue: os dois READMEs e as traduções em docs/en/ devem continuar sincronizados (mesmos comandos,
mesmas seções, mesmos números-chave, links válidos) e o glossário deve concordar com o dicionário da interface."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EN_README = (ROOT / "README.md").read_text(encoding="utf-8")
PT_README = (ROOT / "README.pt-BR.md").read_text(encoding="utf-8")


def shell_commands(md: str) -> list[str]:
    """Linhas de comando dos blocos bash/powershell, sem os comentários (que são escritos em cada idioma)."""
    out = []
    for _lang, body in re.findall(r"```(bash|powershell|sh)\n(.*?)```", md, re.S):
        for ln in body.splitlines():
            cmd = re.sub(r"\s+#.*$", "", ln).strip()
            if cmd and not cmd.startswith("#"):
                out.append(re.sub(r"\$HOME/(projects|projetos)", "$HOME/<dir>", cmd))
    return out


def test_readmes_link_to_each_other_and_share_commands_and_sections():
    assert "[Português (Brasil)](README.pt-BR.md)" in EN_README.split("\n", 4)[2]
    assert "[English](README.md)" in PT_README.split("\n", 4)[2]
    assert shell_commands(EN_README) == shell_commands(PT_README), "comandos diferentes entre os READMEs"
    sec = lambda md: [h for h in re.findall(r"^## (\d+)\.", md, re.M)]  # noqa: E731
    assert sec(EN_README) == sec(PT_README) == [str(i) for i in range(1, 17)]


def test_key_numbers_are_identical_in_both_readmes():
    norm = lambda s: re.sub(r"(?<=\d),(?=\d)", ".", s)  # noqa: E731 — vírgula decimal no português
    for needle in ("987 passed, 8 skipped", "945 passed, 15 skipped", "84/84", "1361 passed, 9 skipped", "0.82 s", "15.7 MiB", "172.9 MiB", "2.23 s",
                   "0.894", "0.064", "0.041", "0.29", "83%", "≥ 80%", "3.10", "0.9.0"):
        assert needle in norm(EN_README) and needle in norm(PT_README), needle


def test_every_relative_link_in_bilingual_docs_resolves():
    files = [ROOT / "README.md", ROOT / "README.pt-BR.md", ROOT / "SECURITY.md", ROOT / "CONTRIBUTING.md",
             ROOT / "CODE_OF_CONDUCT.md", ROOT / "docs" / "GLOSSARY.md", *sorted((ROOT / "docs" / "en").glob("*.md")),
             *sorted((ROOT / "docs" / "pt-BR").glob("*.md"))]
    broken = []
    for f in files:
        for target in re.findall(r"\]\(([^)\s]+)\)", f.read_text(encoding="utf-8")):
            if re.match(r"^(https?:|mailto:|#)", target):
                continue
            path = target.split("#", 1)[0]
            if path and not (f.parent / path).exists():
                broken.append(f"{f.relative_to(ROOT)} → {target}")
    assert broken == []


def test_each_english_document_has_a_portuguese_counterpart_and_switch():
    for f in sorted((ROOT / "docs" / "en").glob("*.md")):
        head = "\n".join(f.read_text(encoding="utf-8").splitlines()[:4])
        m = re.search(r"\*\*Language:\*\* English · \[Português \(Brasil\)\]\(([^)]+)\)", head)
        assert m, f"{f.name}: sem alternância de idioma no topo"
        pt = (f.parent / m.group(1)).resolve()
        assert pt.exists(), f"{f.name}: contraparte em português ausente"
        back = "\n".join(pt.read_text(encoding="utf-8").splitlines()[:4])
        assert "English" in back and "Idioma" in back, f"{pt.name}: sem alternância de volta para o inglês"


def test_glossary_statuses_match_the_interface_dictionary():
    i18n = (ROOT / "src" / "maestro" / "web" / "i18n.js").read_text(encoding="utf-8")
    pairs = dict(re.findall(r'"([A-ZÀ-Ú][A-ZÀ-Ú ]+)": "([A-Z][A-Z ]+)"', i18n))
    gloss = (ROOT / "docs" / "GLOSSARY.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\| ([A-Z][A-Z ]+) \| ([A-ZÀ-Ú][A-ZÀ-Ú ]+) \| `([^`]+)` \|$", gloss, re.M)
    assert len(rows) >= 9
    for en, pt, stored in rows:
        assert pt == stored, (en, pt, stored)
        assert pairs.get(pt) == en, f"glossário diz {pt} → {en}; a interface diz {pairs.get(pt)}"

"""Cas de test déclaratifs : chaque fichier de tests/cases/ marque les lignes fautives par « # !CODE ».
Un cas sans marqueur doit compiler sans erreur ni avertissement."""
import re
from pathlib import Path

import pytest

from nckl.compiler import collect, compile_files

ROOT = Path(__file__).resolve().parent.parent
CASES = sorted((ROOT / "tests" / "cases").glob("*.nckl"))
MARK = re.compile(r'#\s*!\s*([A-Za-z0-9_.]+)(?:\s+"([^"]*)")?')


def expected(path: Path):
    out = []
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        for m in MARK.finditer(line):
            out.append((m.group(1), i, m.group(2)))
    return out


@pytest.mark.parametrize("case", CASES, ids=[c.stem for c in CASES])
def test_case(case):
    files = collect([ROOT / "core", ROOT / "domains", ROOT / "tests" / "fixtures"]) + [case]
    res = compile_files(files)
    diags = [d for d in res.diags if d.severity != "info"]
    foreign = [str(d) for d in diags if d.file != str(case)]
    assert not foreign, "diagnostics hors du cas :\n" + "\n".join(foreign)
    actual = [d for d in diags if d.file == str(case)]
    exp = expected(case)
    unmatched = list(actual)
    problems = []
    for code, line, sub in exp:
        hit = next((d for d in unmatched if d.code == code and d.line == line), None)
        if hit is None:
            problems.append(f"attendu {code} à la ligne {line}, absent")
            continue
        if sub and sub not in hit.msg:
            problems.append(f"{code} ligne {line} : le message devrait contenir « {sub} » : {hit.msg}")
        unmatched.remove(hit)
    for d in unmatched:
        problems.append(f"diagnostic inattendu : {d}")
    assert not problems, "\n" + "\n".join(problems)

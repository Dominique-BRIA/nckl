import json
import shutil
import sqlite3
from pathlib import Path

import pytest

from nckl.compiler import compile_paths
from nckl.pack import build_pack
from nckl.path import learning_path
from nckl.versions import check_versions, snapshot

ROOT = Path(__file__).resolve().parent.parent
PATHS = [ROOT / "core", ROOT / "domains", ROOT / "corpus"]


@pytest.fixture(scope="module")
def res():
    return compile_paths(PATHS)


def test_corpus_sans_erreur(res):
    assert not res.diags.errors, "\n".join(map(str, res.diags.errors))


def test_corpus_multi_domaines(res):
    doms = {e.domain for e in res.model.entities.values()}
    assert {"net", "prog", "phys", "fr"} <= doms


def test_transfert_reseau_programmation(res):
    ali = [(a.left, a.right) for a in res.model.aligns if a.kind == "analogous"]
    assert ("net.ipv4_address", "prog.var_name") in ali


def test_automate_tcp(res):
    m = next(x for x in res.model.machines if x.id == "net.tcp_connection")
    states = {t["src"] for t in m.transitions} | {t["dst"] for t in m.transitions}
    assert {"CLOSED", "LISTEN", "SYN_SENT", "ESTABLISHED", "TIME_WAIT", "LAST_ACK"} <= states


def test_homonyme_ip(res):
    assert any(set(h.ids) == {"net.ipv4_address", "net.ipv6_address"} for h in res.model.homonyms)


def test_compilation_deterministe():
    a = compile_paths(PATHS, run_shacl_stage=False)
    b = compile_paths(PATHS, run_shacl_stage=False)
    assert snapshot(a.model) == snapshot(b.model)


def test_parcours(res):
    ids = [s["id"] for s in learning_path(res.model, "net.tcp_segment")]
    assert ids.index("net.ipv4") < ids.index("net.tcp") < ids.index("net.tcp_segment")
    assert ids[-1] == "net.tcp_segment"
    assert learning_path(res.model, "net.tcp_segment", known={"net.ipv4", "net.tcp"}) == [
        s for s in learning_path(res.model, "net.tcp_segment", known={"net.ipv4", "net.tcp"})]
    assert "net.ipv4" not in [s["id"] for s in learning_path(res.model, "net.tcp_segment", known={"net.ipv4"})]


def test_pack_aller_retour(res, tmp_path):
    out = tmp_path / "p.sqlite"
    build_pack(res.model, out)
    db = sqlite3.connect(out)
    n = db.execute("select count(*) from notion").fetchone()[0]
    assert n == len([e for e in res.model.entities.values() if not e.broken])
    assert db.execute("select count(*) from link").fetchone()[0] == len(res.model.links)
    assert {r[0] for r in db.execute("select notion from alias where label='adresse IP'")} == {"net.ipv4_address", "net.ipv6_address"}
    assert db.execute("select count(*) from machine").fetchone()[0] == len(res.model.machines)


# ---- R9
def _copy(tmp_path):
    d = tmp_path / "c"
    shutil.copytree(ROOT / "corpus", d / "corpus")
    shutil.copytree(ROOT / "core", d / "core")
    shutil.copytree(ROOT / "domains", d / "domains")
    return d


def _codes(d, snap):
    r = compile_paths([d], run_shacl_stage=False)
    assert not r.diags.errors
    check_versions(r.model, snap, r.diags)
    return {x.code for x in r.diags.errors}


def test_r9_inchange(res, tmp_path):
    assert _codes(_copy(tmp_path), snapshot(res.model)) == set()


def test_r9_contenu_sans_version(res, tmp_path):
    d = _copy(tmp_path)
    f = d / "corpus/net/round1.nckl"
    s = f.read_text(encoding="utf-8")
    i = s.index("NOTION net.mac_address")
    f.write_text(s[:i] + s[i:].replace('name: "', 'name: "Adresse ', 1), encoding="utf-8")
    assert _codes(d, snapshot(res.model)) == {"R9.bump"}


def test_r9_contenu_avec_version(res, tmp_path):
    d = _copy(tmp_path)
    f = d / "corpus/net/round1.nckl"
    s = f.read_text(encoding="utf-8")
    i = s.index("NOTION net.mac_address")
    t = s[i:].replace('name: "', 'name: "Adresse ', 1)
    t = t.replace("status: validated", "status: validated\n  version: 2", 1)
    f.write_text(s[:i] + t, encoding="utf-8")
    assert _codes(d, snapshot(res.model)) == set()


def test_r9_suppression(res, tmp_path):
    snap = snapshot(res.model)
    snap["net.fantome"] = {"version": 1, "hash": "x", "status": "validated"}
    assert _codes(_copy(tmp_path), snap) == {"R9.removed"}


def test_r9_regression_statut(res, tmp_path):
    d = _copy(tmp_path)
    f = d / "corpus/net/round1.nckl"
    f.write_text(f.read_text(encoding="utf-8").replace("status: validated", "status: proposed", 1),
                 encoding="utf-8")
    assert _codes(d, snapshot(res.model)) == {"R9.regress"}

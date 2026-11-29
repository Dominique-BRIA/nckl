"""Lot 7 : le service de compilation et la distribution du paquet.

Le point à tenir : le service valide et annonce, il n'écrit jamais dans le
corpus. Un enseignant peut tout envoyer sans rien installer et sans rien
pouvoir casser.
"""
import json
import threading
import urllib.error
import urllib.request
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from nckl.compiler import compile_paths
from nckl.pack import build_pack
from nckl.serve import Handler, pack_manifest, validate_text, write_manifest
from nckl.site import build_site

ROOT = Path(__file__).resolve().parent.parent
PATHS = [ROOT / "core", ROOT / "domains", ROOT / "corpus"]

BON = '''
NOTION net.exemple_valide : net.identifier {
  name: "Identifiant d'exemple"
  definition: "Notion écrite pour vérifier le service de validation."
  level: introductory
  size_bits = 16
  scope = network
  designates -> net.network_interface
  source: [src.internal]
}
'''

MAUVAIS = '''
NOTION net.exemple_casse : net.famille_qui_n_existe_pas {
  name: "Cassé"
  source: [src.internal]
}
'''


# ------------------------------------------------------------------ validation
def test_un_envoi_correct_est_accepte():
    r = validate_text(BON, PATHS)
    assert r["accepte"], r["diagnostics"]
    assert r["erreurs"] == 0
    assert r["notions"] > 100


def test_un_envoi_fautif_est_refuse_avec_la_ligne():
    r = validate_text(MAUVAIS, PATHS)
    assert not r["accepte"]
    assert r["erreurs"] >= 1
    d = r["diagnostics"][0]
    assert d["ligne"] >= 1, "un diagnostic sans ligne ne sert à rien"
    assert d["code"].startswith("R2"), d
    assert "famille" in d["message"]


def test_les_diagnostics_de_la_base_ne_sont_pas_imputes_a_l_envoi():
    r = validate_text(BON, PATHS)
    assert all(d["gravite"] != "error" for d in r["diagnostics"])
    assert r["base_en_erreur"] == [], "la base du dépôt doit compiler sans erreur"


def test_le_service_n_ecrit_rien_dans_le_corpus():
    """Le corpus est un dépôt de sources relu : une page web n'y ajoute rien."""
    avant = {p: p.read_bytes() for p in sorted((ROOT / "corpus").rglob("*.nckl"))}
    validate_text(BON, PATHS)
    validate_text(MAUVAIS, PATHS)
    apres = {p: p.read_bytes() for p in sorted((ROOT / "corpus").rglob("*.nckl"))}
    assert avant == apres


# ------------------------------------------------------------------ manifeste
def test_le_manifeste_decrit_le_paquet(tmp_path):
    res = compile_paths(PATHS, run_shacl_stage=False)
    pack = tmp_path / "p.sqlite"
    build_pack(res.model, pack, "1.2.3")
    m = pack_manifest(pack, "1.2.3", {"notions": len(res.model.entities)})
    assert m["version"] == "1.2.3"
    assert m["octets"] == pack.stat().st_size
    assert len(m["sha256"]) == 64
    assert m["notions"] == len(res.model.entities)


def test_le_manifeste_change_si_le_paquet_change(tmp_path):
    res = compile_paths(PATHS, run_shacl_stage=False)
    a = tmp_path / "a.sqlite"
    build_pack(res.model, a, "1")
    m1 = pack_manifest(a, "1")
    a.write_bytes(a.read_bytes() + b"x")
    m2 = pack_manifest(a, "1")
    assert m1["sha256"] != m2["sha256"], (
        "l'empreinte doit bouger, sinon un appareil garderait un paquet périmé")


def test_le_manifeste_est_ecrit_a_cote_du_paquet(tmp_path):
    res = compile_paths(PATHS, run_shacl_stage=False)
    pack = tmp_path / "p.sqlite"
    build_pack(res.model, pack, "9")
    out = write_manifest(pack, "9")
    assert out == tmp_path / "p.json"
    assert json.loads(out.read_text(encoding="utf-8"))["version"] == "9"


# ------------------------------------------------------------------ service HTTP
@pytest.fixture(scope="module")
def serveur(tmp_path_factory):
    out = tmp_path_factory.mktemp("srv")
    res = compile_paths(PATHS)
    build_site(res.model, out / "site", "test-7")
    pack = out / "site" / "pack.sqlite"
    build_pack(res.model, pack, "test-7")
    Handler.base_paths = [str(p) for p in PATHS]
    Handler.manifest = pack_manifest(pack, "test-7", {"notions": len(res.model.entities)})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=str(out / "site")))
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def get(url, **kw):
    with urllib.request.urlopen(url, timeout=15, **kw) as r:
        return r.status, r.read()


def test_le_site_est_servi(serveur):
    code, body = get(serveur + "/index.html")
    assert code == 200
    assert b"Biblioth" in body


def test_le_paquet_est_annonce(serveur):
    code, body = get(serveur + "/paquet")
    m = json.loads(body)
    assert code == 200 and m["version"] == "test-7"
    assert m["notions"] > 100 and len(m["sha256"]) == 64


def test_valider_par_http(serveur):
    req = urllib.request.Request(
        serveur + "/valider", data=BON.encode("utf-8"),
        headers={"Content-Type": "text/plain; charset=utf-8"}, method="POST")
    code, body = get(req)
    r = json.loads(body)
    assert code == 200 and r["accepte"], r


def test_valider_en_json(serveur):
    req = urllib.request.Request(
        serveur + "/valider", data=json.dumps({"nckl": MAUVAIS}).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    code, body = get(req)
    r = json.loads(body)
    assert not r["accepte"] and r["erreurs"] >= 1


def test_un_corps_vide_est_refuse_proprement(serveur):
    req = urllib.request.Request(serveur + "/valider", data=b"",
                                 headers={"Content-Length": "0"}, method="POST")
    with pytest.raises(urllib.error.HTTPError) as e:
        get(req)
    assert e.value.code == 400


def test_un_envoi_trop_gros_est_refuse(serveur):
    from nckl.serve import MAX_BODY
    req = urllib.request.Request(serveur + "/valider", data=b"#" * (MAX_BODY + 1),
                                 headers={"Content-Type": "text/plain"}, method="POST")
    with pytest.raises(urllib.error.HTTPError) as e:
        get(req)
    assert e.value.code == 413, "un envoi sans limite de taille est une porte ouverte"


def test_le_formulaire_de_validation_existe(serveur):
    code, body = get(serveur + "/valider")
    assert code == 200
    assert "Valider du NCKL".encode("utf-8") in body
    assert b"Rien n'est enregistr" in body


def test_la_verification_de_version_est_dans_le_site():
    js = (ROOT / "nckl" / "assets" / "nckl.js").read_text(encoding="utf-8")
    assert "pack.json" in js and "checkForUpdate" in js
    assert "location.reload" in js
    # elle propose, elle n'impose pas
    assert "Recharger" in js


def test_le_service_worker_est_versionne_par_le_paquet(tmp_path):
    res = compile_paths(PATHS, run_shacl_stage=False)
    out = tmp_path / "s"
    build_site(res.model, out, "abc-123")
    sw = (out / "sw.js").read_text(encoding="utf-8")
    assert '"abc-123"' in sw, "le cache doit porter le numéro du paquet"
    assert "NCKL_CORE_FILES" in sw

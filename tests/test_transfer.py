"""Lot 8 : l'instrument de mesure du transfert.

Les journaux utilisés ici sont FABRIQUÉS, et c'est dit. Ils servent à vérifier
que l'instrument mesure ce qu'il prétend mesurer — pas à conclure quoi que ce
soit sur le transfert, ce qui demanderait de vrais apprenants.
"""
import json
from pathlib import Path

import pytest

from nckl.compiler import compile_paths
from nckl.transfer import (MIN_PAR_GROUPE, analog_pairs, first_encounters, load_logs,
                           measure, per_pair)

ROOT = Path(__file__).resolve().parent.parent
PATHS = [ROOT / "core", ROOT / "domains", ROOT / "corpus"]
JOUR = 86400000


@pytest.fixture(scope="module")
def model():
    r = compile_paths(PATHS, run_shacl_stage=False)
    assert not r.diags.errors
    return r.model


@pytest.fixture(scope="module")
def pairs(model):
    return analog_pairs(model)


def journal(nom, events):
    return {"apprenant": nom, "events": events}


def rep(t, notions, ok):
    return {"type": "answer", "t": t, "notions": notions, "ok": ok}


# ------------------------------------------------------------------ le graphe
def test_les_analogies_sont_indexees_dans_les_deux_sens(pairs):
    assert "prog.var_name" in pairs["net.ipv4_address"]
    assert "net.ipv4_address" in pairs["prog.var_name"]


def test_le_corpus_declare_assez_d_analogies_pour_mesurer(pairs):
    assert len(pairs) >= 10, (
        "sans analogies déclarées il n'y a rien à mesurer : le corpus doit en porter")


# ------------------------------------------------------------------ premières rencontres
def test_seule_la_premiere_rencontre_compte(pairs):
    """Après la première fois, on mesure l'apprentissage de B, plus le transfert."""
    logs = [journal("a", [
        rep(1 * JOUR, ["prog.var_name"], True),
        rep(2 * JOUR, ["prog.var_name"], True),
        rep(3 * JOUR, ["prog.var_name"], False),
    ])]
    rows = first_encounters(logs, pairs)
    assert len(rows) == 1
    assert rows[0]["juste"] is True


def test_l_avance_est_vue_quand_l_analogue_est_maitrise(pairs):
    logs = [journal("a", [
        rep(1 * JOUR, ["net.ipv4_address"], True),
        rep(2 * JOUR, ["net.ipv4_address"], True),      # deux réussites : maîtrisée
        rep(3 * JOUR, ["prog.var_name"], True),         # première rencontre
    ])]
    rows = first_encounters(logs, pairs)
    cible = next(r for r in rows if r["notion"] == "prog.var_name")
    assert cible["analogue_maitrise"] is True


def test_une_seule_reussite_ne_vaut_pas_maitrise(pairs):
    logs = [journal("a", [
        rep(1 * JOUR, ["net.ipv4_address"], True),
        rep(2 * JOUR, ["prog.var_name"], True),
    ])]
    rows = first_encounters(logs, pairs)
    cible = next(r for r in rows if r["notion"] == "prog.var_name")
    assert cible["analogue_maitrise"] is False


def test_un_echec_casse_la_serie(pairs):
    logs = [journal("a", [
        rep(1 * JOUR, ["net.ipv4_address"], True),
        rep(2 * JOUR, ["net.ipv4_address"], False),
        rep(3 * JOUR, ["net.ipv4_address"], True),
        rep(4 * JOUR, ["prog.var_name"], True),
    ])]
    rows = first_encounters(logs, pairs)
    cible = next(r for r in rows if r["notion"] == "prog.var_name")
    assert cible["analogue_maitrise"] is False


def test_une_notion_sans_analogue_n_entre_pas_dans_la_mesure(pairs):
    seule = next(n for n in ("net.subnet_mask", "net.ssid", "net.bridge_id")
                 if n not in pairs)
    rows = first_encounters([journal("a", [rep(JOUR, [seule], True)])], pairs)
    assert rows == [], "la question du transfert ne se pose pas sans analogue déclaré"


def test_l_ordre_des_evenements_est_retabli(pairs):
    """Un journal fusionné depuis deux appareils n'est pas forcément trié."""
    logs = [journal("a", [
        rep(3 * JOUR, ["prog.var_name"], True),
        rep(1 * JOUR, ["net.ipv4_address"], True),
        rep(2 * JOUR, ["net.ipv4_address"], True),
    ])]
    rows = first_encounters(logs, pairs)
    cible = next(r for r in rows if r["notion"] == "prog.var_name")
    assert cible["analogue_maitrise"] is True


# ------------------------------------------------------------------ la mesure
def test_sans_donnees_l_instrument_refuse_de_conclure():
    out = measure([])
    assert out["assez_de_donnees"] is False
    assert out["conclusion"] is None
    assert out["ecart"] is None
    assert "Pas assez de données" in out["avertissement"]


def test_quelques_apprenants_ne_suffisent_pas():
    rows = ([{"apprenant": f"a{i}", "notion": "x", "analogue_maitrise": True, "juste": True}
             for i in range(5)]
            + [{"apprenant": f"b{i}", "notion": "x", "analogue_maitrise": False, "juste": False}
               for i in range(5)])
    out = measure(rows)
    assert out["assez_de_donnees"] is False, (
        "un écart calculé sur cinq apprenants n'est pas un résultat")


def test_un_ecart_net_est_vu_quand_il_y_a_de_quoi():
    n = MIN_PAR_GROUPE * 3
    rows = ([{"apprenant": f"a{i}", "notion": "x", "analogue_maitrise": True,
              "juste": i % 10 != 0} for i in range(n)]           # 90 % de réussite
            + [{"apprenant": f"b{i}", "notion": "x", "analogue_maitrise": False,
                "juste": i % 10 < 4} for i in range(n)])         # 40 % de réussite
    out = measure(rows)
    assert out["assez_de_donnees"] is True
    assert out["ecart"] > 0.3
    assert out["conclusion"] == "le transfert aide"


def test_l_absence_d_ecart_est_dite_telle_quelle():
    n = MIN_PAR_GROUPE * 5
    rows = ([{"apprenant": f"a{i}", "notion": "x", "analogue_maitrise": True,
              "juste": i % 2 == 0} for i in range(n)]
            + [{"apprenant": f"b{i}", "notion": "x", "analogue_maitrise": False,
                "juste": i % 2 == 0} for i in range(n)])
    out = measure(rows)
    assert out["assez_de_donnees"] is True
    assert out["conclusion"] == "aucun écart lisible"


def test_un_effet_negatif_n_est_pas_masque():
    """Si l'avance par analogie nuisait, l'instrument doit le dire."""
    n = MIN_PAR_GROUPE * 3
    rows = ([{"apprenant": f"a{i}", "notion": "x", "analogue_maitrise": True,
              "juste": i % 10 < 3} for i in range(n)]
            + [{"apprenant": f"b{i}", "notion": "x", "analogue_maitrise": False,
                "juste": i % 10 != 0} for i in range(n)])
    out = measure(rows)
    assert out["ecart"] < 0
    assert "nuit" in out["conclusion"]


def test_l_intervalle_se_resserre_quand_les_donnees_augmentent():
    def largeur(n):
        rows = [{"apprenant": str(i), "notion": "x", "analogue_maitrise": True,
                 "juste": i % 4 != 0} for i in range(n)]
        iv = measure(rows)["avec_analogue_maitrise"]["intervalle"]
        return iv[1] - iv[0]
    assert largeur(1000) < largeur(100) < largeur(30)


# ------------------------------------------------------------------ détail
def test_le_detail_par_notion_donne_son_nom(model, pairs):
    rows = first_encounters([journal("a", [
        rep(1 * JOUR, ["net.ipv4_address"], True),
        rep(2 * JOUR, ["net.ipv4_address"], True),
        rep(3 * JOUR, ["prog.var_name"], True),
    ])], pairs)
    detail = per_pair(rows, model)
    ligne = next(d for d in detail if d["notion"] == "prog.var_name")
    assert ligne["nom"] == "Nom de variable"
    assert ligne["avec_n"] == 1


# ------------------------------------------------------------------ chargement
def test_les_journaux_se_chargent_depuis_un_dossier(tmp_path):
    (tmp_path / "e1.json").write_text(json.dumps(
        {"version": 1, "events": [rep(JOUR, ["net.ipv4_address"], True)]}), encoding="utf-8")
    (tmp_path / "e2.json").write_text(json.dumps(
        {"version": 1, "events": [rep(JOUR, ["prog.var_name"], False)]}), encoding="utf-8")
    logs = load_logs([tmp_path])
    assert len(logs) == 2
    assert {len(l["events"]) for l in logs} == {1}


def test_le_format_exporte_par_le_site_est_lisible(tmp_path):
    """Ce que l'écran « Progression » produit doit entrer ici sans conversion."""
    export = {"version": 1, "pack": "2026.11.29",
              "events": [{"type": "answer", "t": 1700000000000, "ex": "x1",
                          "kind": "nature", "notions": ["net.ipv4_address"], "ok": True}]}
    f = tmp_path / "progression.json"
    f.write_text(json.dumps(export, ensure_ascii=False), encoding="utf-8")
    logs = load_logs([f])
    assert logs[0]["events"][0]["notions"] == ["net.ipv4_address"]

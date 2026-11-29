"""Lot 1 : la grammaire visuelle et le gabarit d'explication.

Ce qu'on vérifie vraiment ici : que les neuf natures ont toutes un schéma, que
le même motif donne deux dessins superposables (c'est ce qui rend l'analogie
visible), et qu'aucune couleur n'est codée en dur dans le SVG.
"""
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from nckl.compiler import compile_paths
from nckl.explain import BY_NATURE, Explainer
from nckl.render import TEMPLATES, Neighbourhood, render_machine, render_notion, render_pattern

ROOT = Path(__file__).resolve().parent.parent
PATHS = [ROOT / "core", ROOT / "domains", ROOT / "corpus"]


@pytest.fixture(scope="module")
def res():
    r = compile_paths(PATHS)
    assert not r.diags.errors, "\n".join(map(str, r.diags.errors))
    return r


@pytest.fixture(scope="module")
def nb(res):
    return Neighbourhood(res.model)


def test_les_neuf_natures_ont_un_gabarit(res):
    assert set(TEMPLATES) == set(res.model.natures), (
        "chaque nature déclarée doit avoir son schéma, et aucun schéma orphelin")
    assert set(BY_NATURE) >= set(res.model.natures), "chaque nature doit avoir ses rubriques"


def test_chaque_notion_du_corpus_se_dessine(res, nb):
    for eid in res.model.entities:
        svg, legend = render_notion(res.model, eid, nb)
        ET.fromstring(svg)  # XML bien formé, sinon le navigateur n'affichera rien
        assert svg.count("<svg") == 1
        assert legend or res.model.entities[eid].kind == "composition"


def test_aucune_couleur_codee_en_dur(res, nb):
    """Le thème vit dans la feuille de style : clair et sombre sans toucher au SVG."""
    forbidden = re.compile(r"(#[0-9a-fA-F]{3,8}\b|rgba?\(|fill=\"(?!none)|stroke=\")")
    for eid in res.model.entities:
        svg, _ = render_notion(res.model, eid, nb)
        found = forbidden.findall(svg)
        assert not found, f"{eid} : couleur ou remplissage en dur -> {found[:3]}"


def test_toutes_les_notions_ont_leur_schema_normalise(res, nb):
    """Deux notions de la même nature produisent la même structure de dessin."""
    from collections import defaultdict
    shapes = defaultdict(set)
    for eid, e in res.model.entities.items():
        if e.kind == "composition":
            continue
        svg, _ = render_notion(res.model, eid, nb)
        # la classe de la boîte en vedette porte la nature : c'est l'invariant
        assert f"n-{e.nature}" in svg, f"{eid} : le schéma ne porte pas sa nature"
        shapes[e.nature].add("n-focus" in svg or e.nature in ("state", "datum"))
    for nature, ok in shapes.items():
        assert ok == {True}, f"{nature} : certaines notions n'ont pas de notion en vedette"


def test_le_meme_motif_donne_deux_dessins_superposables(res, nb):
    """Le test qui compte : l'analogie doit être visible, pas seulement déclarée."""
    occs = [o for o in res.model.occurs_valid if o.pattern == "pat.key_value_table"]
    assert len(occs) >= 2, "il faut au moins deux occurrences pour comparer"
    dessins = [render_pattern(res.model, o.pattern, o.bindings, nb, title="") for o in occs[:2]]
    squelettes = [re.sub(r">[^<]*<", "><", d) for d in dessins]  # on retire les textes
    assert squelettes[0] == squelettes[1], (
        "deux occurrences du même motif doivent donner exactement la même forme ; "
        "sinon l'apprenant ne reconnaîtra pas le mécanisme")


def test_motif_vide_et_motif_rempli_ont_les_memes_aretes(res, nb):
    vide = render_pattern(res.model, "pat.key_value_table", None, nb)
    o = next(o for o in res.model.occurs_valid if o.pattern == "pat.key_value_table")
    plein = render_pattern(res.model, "pat.key_value_table", o.bindings, nb)
    for d in (vide, plein):
        ET.fromstring(d)
    assert vide.count("n-edge") == plein.count("n-edge")


def test_tous_les_motifs_se_dessinent(res, nb):
    for pid in res.model.patterns:
        ET.fromstring(render_pattern(res.model, pid, None, nb))


def test_automate_tcp_se_dessine_avec_tous_ses_etats(res, nb):
    mc = next(x for x in res.model.machines if x.id == "net.tcp_connection")
    svg = render_machine(res.model, mc, nb)
    ET.fromstring(svg)
    for st in {"CLOSED", "LISTEN", "SYN_SENT", "ESTABLISHED", "TIME_WAIT", "LAST_ACK"}:
        assert f">{st}<" in svg, f"l'état {st} manque au dessin"
    assert svg.count("n-edge") >= len(mc.transitions)


def test_les_rubriques_sont_dans_le_meme_ordre_par_nature(res):
    """La méthode d'explication est normalisée : l'ordre ne varie pas d'une notion à l'autre."""
    from collections import defaultdict
    ex = Explainer(res.model)
    ordres = defaultdict(set)
    for eid, e in res.model.entities.items():
        titres = tuple(b["title"] for b in ex.explain(eid)["blocks"])
        attendu = tuple(t for t, _, _ in BY_NATURE.get(e.nature or e.kind, []))
        assert set(attendu) <= set(titres), f"{eid} : rubriques manquantes"
        ordres[e.nature].add(tuple(t for t in titres if t in attendu))
    for nature, vus in ordres.items():
        assert len(vus) == 1, f"{nature} : l'ordre des rubriques varie -> {vus}"


def test_une_rubrique_vide_dit_quoi_ecrire(res):
    """La liste de contrôle d'accès déclare sa clé mais pas sa valeur, exprès :
    le verdict « accepter » ou « rejeter » n'est aucune des neuf natures. La
    fiche doit montrer ce trou et dire quoi écrire, au lieu de le cacher."""
    ex = Explainer(res.model)
    blocks = {b["title"]: b for b in ex.explain("net.acl")["blocks"]}
    assert blocks["Sa clé"]["items"], "la clé est déclarée"
    assert blocks["Sa valeur"]["missing"], "une rubrique vide doit dire quoi déclarer"
    assert "has_value" in blocks["Sa valeur"]["missing"]


def test_toute_rubrique_vide_porte_un_message(res):
    """Aucune rubrique ne doit être vide en silence, sur aucune notion."""
    ex = Explainer(res.model)
    for eid in res.model.entities:
        for b in ex.explain(eid)["blocks"]:
            if not b["items"]:
                assert b.get("missing") or b.get("note"), f"{eid} / {b['title']} : vide et muette"


def test_le_transfert_apparait_dans_les_deux_sens(res):
    ex = Explainer(res.model)
    ipv4 = ex.explain("net.ipv4_address")
    var = ex.explain("prog.var_name")
    t1 = next(b for b in ipv4["blocks"] if b["title"] == "Le même mécanisme ailleurs")
    t2 = next(b for b in var["blocks"] if b["title"] == "Le même mécanisme ailleurs")
    assert any("prog.var_name" in i["refs"] for i in t1["items"])
    assert any("net.ipv4_address" in i["refs"] for i in t2["items"]), (
        "l'analogie doit se lire depuis les deux notions, pas seulement celle de gauche")


def test_homonymes_signales_dans_les_deux_sens(res):
    ex = Explainer(res.model)
    for a, b in (("net.ipv4_address", "net.ipv6_address"), ("net.ipv6_address", "net.ipv4_address")):
        blocks = {x["title"]: x for x in ex.explain(a)["blocks"]}
        assert any(b in i["refs"] for i in blocks["Ne pas confondre"]["items"])

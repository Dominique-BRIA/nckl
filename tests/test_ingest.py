"""Lot 5 : l'ingestion d'un cours.

Ce qu'on exige d'elle n'est pas d'avoir toujours raison, mais de ne jamais
affirmer à tort : une famille fausse qui a l'air sûre coûte plus cher à réparer
qu'un passage honnêtement déclaré ambigu.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from nckl import ai
from nckl.compiler import compile_paths
from nckl.ingest import Ingestor, Proposal, extract_text, passages, review_html, slug, validate

ROOT = Path(__file__).resolve().parent.parent
COURS = ROOT / "tests" / "fixtures" / "cours-exemple.txt"
PATHS = [ROOT / "core", ROOT / "domains", ROOT / "corpus"]


@pytest.fixture(scope="module")
def model():
    r = compile_paths(PATHS, run_shacl_stage=False)
    assert not r.diags.errors
    return r.model


@pytest.fixture(scope="module")
def props(model):
    ing = Ingestor(model, "net", "src.internal")
    return ing.run(passages(extract_text(COURS)))


def notions(props):
    return [p for p in props if p.kind == "notion"]


def by_name(props, name):
    return next(p for p in notions(props) if p.label == name)


# ------------------------------------------------------------------ extraction
def test_le_texte_est_decoupe_en_phrases():
    ps = passages(extract_text(COURS))
    assert len(ps) > 10
    assert all(25 <= len(p["text"]) <= 400 for p in ps)
    assert all(p["page"] == 1 for p in ps)


def test_slug_sans_accents_ni_ponctuation():
    assert slug("Étiquette 802.1Q") == "etiquette_802_1q"
    assert slug("apprentissage d'adresses") == "apprentissage_d_adresses"


# ------------------------------------------------------------------ étape 2
def test_une_notion_deja_ecrite_n_est_pas_redeclaree(props):
    """Le cliquet : ce que la base connaît déjà ne repasse pas par la machine."""
    assert not [p for p in notions(props) if "adresse mac" in p.label.lower()], (
        "« adresse MAC » est déjà dans le corpus : la proposer de nouveau créerait un doublon")
    mentions = [p for p in props if p.kind == "mention"]
    assert mentions, "les passages citant des notions connues doivent être signalés comme tels"
    assert any("net.mac_address" in m.tags for m in mentions)


# ------------------------------------------------------------------ étape 3
def test_les_articles_sont_retires_du_nom(props):
    for p in notions(props):
        assert not re.match(r"^(le|la|les|l'|un|une|des)\b", p.label, re.I), p.label
        assert p.label[0].isupper(), p.label
        assert not re.match(r"^net\.(le|la|les|l_|un|une|des)_", p.nid), p.nid


def test_la_famille_vient_du_genre_pas_de_la_phrase(props):
    """« une table qui associe chaque adresse MAC » est une table, pas une adresse."""
    assert ": net.structure" in by_name(props, "Table de commutation").nckl
    assert ": net.mechanism" in by_name(props, "Inondation").nckl
    assert ": net.mechanism" in by_name(props, "Apprentissage d'adresses").nckl
    assert ": net.event" in by_name(props, "Tempête de diffusion").nckl
    assert ": net.protocol" in by_name(props, "Protocole STP").nckl
    assert ": net.identifier" in by_name(props, "Étiquette 802.1Q").nckl
    assert ": net.actor" in by_name(props, "Commutateur").nckl


def test_les_attributs_evidents_sont_releves(props):
    assert "size_bits = 12" in by_name(props, "Étiquette 802.1Q").nckl
    assert "layer = [link]" in by_name(props, "Protocole STP").nckl


def test_ce_qui_n_est_pas_sur_est_declare_ambigu(props):
    """Mieux vaut un passage ambigu qu'une famille inventée."""
    amb = [p for p in props if p.kind == "ambigu"]
    assert amb, "le cours contient des passages que les règles ne tranchent pas"
    labels = {p.label for p in amb}
    assert "VLAN" in labels, (
        "« un réseau local virtuel » ne correspond à aucune famille : à ne pas deviner")
    assert not [p for p in notions(props) if p.label == "VLAN"]


def test_un_paragraphe_sans_definition_ne_propose_rien(model):
    ing = Ingestor(model, "net", "src.internal")
    bruit = [{"page": 1, "text": "Ce chapitre présente les réseaux locaux et leurs usages "
                                 "courants dans les entreprises de taille moyenne."}]
    assert not [p for p in ing.run(bruit) if p.kind == "notion"]


def test_toutes_les_propositions_sont_au_statut_proposed(props):
    for p in notions(props):
        assert "status: proposed" in p.nckl
        assert "validated" not in p.nckl, "l'ingestion ne peut pas valider (décision D8)"
        assert "src.internal@" in p.nckl, "chaque proposition cite sa page"


# ------------------------------------------------------------------ étape 5
def test_les_propositions_compilent(props, tmp_path):
    kept, info = validate(props, PATHS, tmp_path / "w")
    assert len(kept) == len(notions(props)), "aucune proposition ne devrait être rejetée ici"
    assert info["erreurs_hors_propositions"] == 0


def test_une_proposition_qui_ne_compile_pas_est_ecartee(props, tmp_path):
    """La validation automatique est le filet : ce qui casse ne sort pas."""
    cassee = Proposal("notion",
                      'NOTION net.fausse : net.famille_inexistante {\n  name: "Fausse"\n}',
                      "Fausse", "test", 1, "test", "basse", nid="net.fausse")
    kept, _ = validate(notions(props) + [cassee], PATHS, tmp_path / "w2")
    assert "net.fausse" not in {p.nid for p in kept}
    assert len(kept) == len(notions(props))


# ------------------------------------------------------------------ IA
def test_aucun_appel_d_ia_par_defaut():
    p = ai.get_provider()
    assert p.name == "aucun"
    assert p.classify("un passage", "Label", [("protocol", "Protocoles")]) is None


def test_le_fournisseur_d_environnement_refuse_sans_cle(monkeypatch):
    monkeypatch.delenv("NCKL_AI_KEY", raising=False)
    with pytest.raises(RuntimeError, match="NCKL_AI_KEY"):
        ai.EnvProvider()


def test_l_ia_ne_produit_que_du_propose(model, props):
    """Même branchée, elle ne peut pas valider : le NCKL est écrit chez nous."""
    class Faux:
        name = "faux"

        def classify(self, passage, label, families):
            return "actor"

    ancien = ai.get_provider()
    ai.set_provider(Faux())
    try:
        amb = [p for p in props if p.kind == "ambigu"][:1]
        out = ai.resolve_ambiguous(amb, model, "net", "src.internal")
    finally:
        ai.set_provider(ancien)
    assert out and all("status: proposed" in p.nckl for p in out)
    assert all("ia" in p.tags for p in out), "ce que l'IA a produit doit être traçable"


def test_le_plafond_est_respecte(model, props):
    """Un cours mal découpé ne doit pas pouvoir vider un quota."""
    appels = []

    class Compteur:
        name = "compteur"

        def classify(self, passage, label, families):
            appels.append(label)
            return None

    ancien = ai.get_provider()
    ai.set_provider(Compteur())
    try:
        ai.resolve_ambiguous([p for p in props if p.kind == "ambigu"][:1],
                             model, "net", "src.internal")
    finally:
        ai.set_provider(ancien)
    assert len(appels) == 1


# ------------------------------------------------------------------ relecture
def test_l_ecran_de_relecture_montre_tout(props):
    html = review_html(props, "cours", "src.internal")
    assert "Rien ici n'est validé" in html
    for p in notions(props):
        assert p.label in html
    assert html.count('class="card prop') == len(props)
    assert "sortie" in html and "Produire le fichier .nckl" in html


def test_la_chaine_complete_en_ligne_de_commande(tmp_path):
    out = tmp_path / "prop"
    r = subprocess.run(
        [sys.executable, "-m", "nckl.ingest", str(COURS), "--domain", "net",
         "--source", "src.internal", "--out", str(out)],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
    rapport = json.loads((out / "rapport.json").read_text(encoding="utf-8"))
    assert rapport["notions_proposees"] >= 6
    assert rapport["appels_ia"] == 0, "aucun appel d'IA sans --ia"
    assert rapport["ambigus"] >= 1
    assert (out / "cours-exemple.revue.html").exists()
    assert (out / "cours-exemple.propose.nckl").exists()


def test_le_resultat_de_l_ingestion_compile_avec_le_corpus(tmp_path):
    """Le vrai critère : le fichier produit peut être ajouté au corpus tel quel."""
    out = tmp_path / "prop2"
    subprocess.run(
        [sys.executable, "-m", "nckl.ingest", str(COURS), "--domain", "net",
         "--source", "src.internal", "--out", str(out)],
        cwd=ROOT, capture_output=True, text=True, check=True, encoding="utf-8")
    produit = out / "cours-exemple.propose.nckl"
    res = compile_paths(PATHS + [produit], run_shacl_stage=False)
    assert not res.diags.errors, "\n".join(map(str, res.diags.errors[:5]))

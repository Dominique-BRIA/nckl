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
COURS = ROOT / "tests" / "fixtures" / "cours-exemple.txt"      # couvert par le corpus
NOUVEAU = ROOT / "tests" / "fixtures" / "cours-nouveau.txt"    # notions absentes du corpus
PATHS = [ROOT / "core", ROOT / "domains", ROOT / "corpus"]


@pytest.fixture(scope="module")
def model():
    r = compile_paths(PATHS, run_shacl_stage=False)
    assert not r.diags.errors
    return r.model


@pytest.fixture(scope="module")
def props(model):
    """Le cours d'exemple : son contenu est maintenant presque tout dans le corpus."""
    ing = Ingestor(model, "net", "src.internal")
    return ing.run(passages(extract_text(COURS)))


@pytest.fixture(scope="module")
def neufs(model):
    """Un cours aux notions absentes : c'est là qu'on juge les règles."""
    ing = Ingestor(model, "net", "src.internal")
    return ing.run(passages(extract_text(NOUVEAU)))


def notions(props):
    return [p for p in props if p.kind == "notion"]


def by_name(props, name):
    return next(p for p in notions(props) if p.label == name)


# ------------------------------------------------------------------ extraction
def test_le_texte_est_decoupe_en_phrases():
    ps = passages(extract_text(NOUVEAU))
    assert len(ps) > 10
    assert all(25 <= len(p["text"]) <= 400 for p in ps)
    assert all(p["page"] == 1 for p in ps)


def test_slug_sans_accents_ni_ponctuation():
    assert slug("Étiquette 802.1Q") == "etiquette_802_1q"
    assert slug("apprentissage d'adresses") == "apprentissage_d_adresses"


# ------------------------------------------------------------------ étape 2
def test_une_notion_deja_ecrite_n_est_pas_redeclaree(props):
    """Le cliquet, mesuré.

    Ce cours a servi à mettre au point la chaîne avant que le corpus couvre la
    commutation. Maintenant que ces notions y sont, la chaîne ne propose presque
    plus rien du même texte : c'est l'effet qui doit faire baisser la facture
    d'IA à mesure que la base grandit.
    """
    labels = {p.label.lower() for p in notions(props)}
    for deja in ("adresse mac", "commutateur", "table de commutation", "inondation",
                 "protocole stp", "tempête de diffusion"):
        assert deja not in labels, f"« {deja} » est dans le corpus : à ne pas reproposer"
    mentions = [p for p in props if p.kind == "mention"]
    assert mentions, "les passages citant des notions connues doivent être signalés"
    assert any("net.mac_address" in m.tags for m in mentions)
    assert len(notions(props)) <= 2, (
        f"cours couvert par le corpus : {len(notions(props))} proposition(s) restante(s)")


# ------------------------------------------------------------------ étape 3
def test_les_articles_sont_retires_du_nom(neufs):
    for p in notions(neufs):
        assert not re.match(r"^(le|la|les|l'|un|une|des)\b", p.label, re.I), p.label
        assert p.label[0].isupper(), p.label
        assert not re.match(r"^net\.(le|la|les|l_|un|une|des)_", p.nid), p.nid


def test_la_famille_vient_du_genre_pas_de_la_phrase(neufs):
    """« une table qui associe chaque adresse de groupe » est une table, pas une adresse."""
    attendu = {
        "Table de groupes": "net.structure",
        "Fragmentation": "net.mechanism",
        "Diffusion restreinte": "net.mechanism",
        "Tunnel": "net.mechanism",
        "Épuisement des ports": "net.event",
        "Protocole IGMP": "net.protocol",
        "Adresse de groupe": "net.identifier",
        "Mandataire": "net.actor",
        "Répartiteur de charge": "net.actor",
        "Unité maximale de transmission": "net.property",
    }
    for label, famille in attendu.items():
        assert f": {famille}" in by_name(neufs, label).nckl, label


def test_les_attributs_evidents_sont_releves(neufs):
    assert "size_bits = 32" in by_name(neufs, "Adresse de groupe").nckl
    assert "layer = [network]" in by_name(neufs, "Protocole IGMP").nckl
    assert "layer = [transport]" in by_name(neufs, "Répartiteur de charge").nckl


def test_ce_qui_n_est_pas_sur_est_declare_ambigu(neufs):
    """Mieux vaut un passage ambigu qu'une famille inventée."""
    amb = [p for p in neufs if p.kind == "ambigu"]
    assert amb, "le cours contient des passages que les règles ne tranchent pas"
    labels = {p.label for p in amb}
    assert "Transparence" in labels, (
        "« une propriété souhaitable » ne tombe dans aucune famille : à ne pas deviner")
    assert not [p for p in notions(neufs) if p.label == "Transparence"]


def test_un_paragraphe_sans_definition_ne_propose_rien(model):
    ing = Ingestor(model, "net", "src.internal")
    bruit = [{"page": 1, "text": "Ce chapitre présente les réseaux locaux et leurs usages "
                                 "courants dans les entreprises de taille moyenne."}]
    assert not [p for p in ing.run(bruit) if p.kind == "notion"]


def test_toutes_les_propositions_sont_au_statut_proposed(neufs):
    for p in notions(neufs):
        assert "status: proposed" in p.nckl
        assert "validated" not in p.nckl, "l'ingestion ne peut pas valider (décision D8)"
        assert "src.internal@" in p.nckl, "chaque proposition cite sa page"


# ------------------------------------------------------------------ étape 5
def test_les_propositions_compilent(neufs, tmp_path):
    kept, info = validate(neufs, PATHS, tmp_path / "w")
    assert len(kept) == len(notions(neufs)), "aucune proposition ne devrait être rejetée ici"
    assert info["erreurs_hors_propositions"] == 0


def test_une_proposition_qui_ne_compile_pas_est_ecartee(neufs, tmp_path):
    """La validation automatique est le filet : ce qui casse ne sort pas."""
    cassee = Proposal("notion",
                      'NOTION net.fausse : net.famille_inexistante {\n  name: "Fausse"\n}',
                      "Fausse", "test", 1, "test", "basse", nid="net.fausse")
    kept, _ = validate(notions(neufs) + [cassee], PATHS, tmp_path / "w2")
    assert "net.fausse" not in {p.nid for p in kept}
    assert len(kept) == len(notions(neufs))


# ------------------------------------------------------------------ IA
def test_aucun_appel_d_ia_par_defaut():
    p = ai.get_provider()
    assert p.name == "aucun"
    assert p.classify("un passage", "Label", [("protocol", "Protocoles")]) is None


def test_le_fournisseur_d_environnement_refuse_sans_cle(monkeypatch):
    monkeypatch.delenv("NCKL_AI_KEY", raising=False)
    with pytest.raises(RuntimeError, match="NCKL_AI_KEY"):
        ai.EnvProvider()


def test_l_ia_ne_produit_que_du_propose(model, neufs):
    """Même branchée, elle ne peut pas valider : le NCKL est écrit chez nous."""
    class Faux:
        name = "faux"

        def classify(self, passage, label, families):
            return "actor"

    ancien = ai.get_provider()
    ai.set_provider(Faux())
    try:
        amb = [p for p in neufs if p.kind == "ambigu"][:1]
        out = ai.resolve_ambiguous(amb, model, "net", "src.internal")
    finally:
        ai.set_provider(ancien)
    assert out and all("status: proposed" in p.nckl for p in out)
    assert all("ia" in p.tags for p in out), "ce que l'IA a produit doit être traçable"


def test_le_plafond_est_respecte(model, neufs):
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
        ai.resolve_ambiguous([p for p in neufs if p.kind == "ambigu"][:1],
                             model, "net", "src.internal")
    finally:
        ai.set_provider(ancien)
    assert len(appels) == 1


# ------------------------------------------------------------------ relecture
def test_l_ecran_de_relecture_montre_tout(neufs):
    html = review_html(neufs, "cours", "src.internal")
    assert "Rien ici n'est validé" in html
    for p in notions(neufs):
        assert p.label in html
    assert html.count('class="card prop') == len(neufs)
    assert "sortie" in html and "Produire le fichier .nckl" in html


def test_la_chaine_complete_en_ligne_de_commande(tmp_path):
    out = tmp_path / "prop"
    r = subprocess.run(
        [sys.executable, "-m", "nckl.ingest", str(NOUVEAU), "--domain", "net",
         "--source", "src.internal", "--out", str(out)],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
    rapport = json.loads((out / "rapport.json").read_text(encoding="utf-8"))
    assert rapport["notions_proposees"] >= 6
    assert rapport["appels_ia"] == 0, "aucun appel d'IA sans --ia"
    assert rapport["ambigus"] >= 1
    assert (out / "cours-nouveau.revue.html").exists()
    assert (out / "cours-nouveau.propose.nckl").exists()


def test_le_resultat_de_l_ingestion_compile_avec_le_corpus(tmp_path):
    """Le vrai critère : le fichier produit peut être ajouté au corpus tel quel."""
    out = tmp_path / "prop2"
    subprocess.run(
        [sys.executable, "-m", "nckl.ingest", str(NOUVEAU), "--domain", "net",
         "--source", "src.internal", "--out", str(out)],
        cwd=ROOT, capture_output=True, text=True, check=True, encoding="utf-8")
    produit = out / "cours-nouveau.propose.nckl"
    res = compile_paths(PATHS + [produit], run_shacl_stage=False)
    assert not res.diags.errors, "\n".join(map(str, res.diags.errors[:5]))


# ------------------------------------------------------------------ PDF
PDF = ROOT / "tests" / "fixtures" / "cours-seuils.pdf"


def test_un_vrai_pdf_est_lu_et_decoupe():
    """Un PDF ne met pas de ligne vide entre ses paragraphes : il donne des lignes.

    Sans recollage, le titre du chapitre reste collé à la première phrase et
    plus aucune définition n'est reconnue. C'est le défaut que ce test garde.
    """
    pages = extract_text(PDF)
    assert len(pages) == 1
    ps = passages(pages)
    textes = [p["text"] for p in ps]
    assert any(t.startswith("Le seuil d'alerte est") for t in textes), (
        "la définition doit commencer le passage, pas suivre le titre du chapitre")
    assert all(p["page"] == 1 for p in ps)


def test_les_notions_d_un_pdf_sont_proposees(model):
    ing = Ingestor(model, "net", "src.internal")
    props_pdf = [p for p in ing.run(passages(extract_text(PDF))) if p.kind == "notion"]
    par_nom = {p.label: p for p in props_pdf}
    assert ": net.property" in par_nom["Seuil d'alerte"].nckl
    assert ": net.actor" in par_nom["Sonde"].nckl
    assert ": net.event" in par_nom["Depassement de seuil"].nckl
    for p in props_pdf:
        assert 'page 1' in p.nckl, "la page du PDF doit servir de localisateur de source"


def test_le_recollage_des_lignes():
    from nckl.ingest import paragraphs
    # une ligne qui continue en minuscule appartient au même paragraphe
    assert paragraphs("La sonde est un equipement qui\nreleve une mesure.") == [
        "La sonde est un equipement qui releve une mesure."]
    # une majuscule après une ligne sans ponctuation ouvre un paragraphe
    assert paragraphs("Chapitre 3 - Supervision\nLe seuil est une grandeur.") == [
        "Chapitre 3 - Supervision", "Le seuil est une grandeur."]
    # une ponctuation de fin ferme le paragraphe
    assert paragraphs("Fin de phrase.\nautre chose") == ["Fin de phrase.", "autre chose"]

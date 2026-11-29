"""Lots 2, 3 et 4 : le site, les exercices et le modèle de l'apprenant.

On ne peut pas vérifier ici qu'un site est agréable. On peut vérifier qu'il est
complet et qu'il ne ment pas : chaque notion a sa page, aucun lien ne pointe
dans le vide, les fichiers JavaScript sont syntaxiquement valides, et les
exercices ne laissent pas fuiter leur réponse.
"""
import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote, urldefrag

import pytest

from nckl.compiler import compile_paths
from nckl.exercises import build_exercises
from nckl.site import build_site

ROOT = Path(__file__).resolve().parent.parent
PATHS = [ROOT / "core", ROOT / "domains", ROOT / "corpus"]
ASSETS = ROOT / "nckl" / "assets"


@pytest.fixture(scope="module")
def res():
    r = compile_paths(PATHS)
    assert not r.diags.errors, "\n".join(map(str, r.diags.errors))
    return r


@pytest.fixture(scope="module")
def site(res, tmp_path_factory):
    out = tmp_path_factory.mktemp("site") / "s"
    info = build_site(res.model, out, "test")
    return out, info


# ------------------------------------------------------------------ structure
def test_chaque_notion_a_sa_page(res, site):
    out, _ = site
    for eid in res.model.entities:
        assert (out / "n" / f"{eid}.html").exists(), f"{eid} n'a pas de page"


def test_les_ecrans_attendus_existent(site):
    out, _ = site
    for f in ("index.html", "comment-lire.html", "motifs.html", "parcours.html",
              "exercices.html", "progression.html", "automates.html",
              "nckl.css", "nckl.js", "progress.js", "quiz.js", "data.js",
              "exercices.js", "progression-ui.js", "sw.js", "manifest.webmanifest"):
        assert (out / f).exists(), f"{f} manque"


def test_aucun_lien_interne_casse(site):
    out, _ = site
    manquants = []
    for page in sorted(out.rglob("*.html")):
        txt = page.read_text(encoding="utf-8")
        for attr in ("href", "src"):
            for target in re.findall(rf'{attr}="([^"]+)"', txt):
                if target.startswith(("http://", "https://", "#", "mailto:", "data:")):
                    continue
                target = unquote(urldefrag(target)[0])
                if not target:
                    continue
                dest = (page.parent / target).resolve()
                if not dest.exists():
                    manquants.append(f"{page.relative_to(out)} -> {target}")
    assert not manquants, "liens cassés :\n" + "\n".join(manquants[:20])


def test_html_bien_forme(site):
    """Le HTML engendré doit être analysable : sinon le navigateur improvise."""
    out, _ = site
    for page in sorted(out.rglob("*.html")):
        txt = page.read_text(encoding="utf-8")
        # les SVG inclus sont du XML : on les vérifie un par un
        for svg in re.findall(r"<svg\b.*?</svg>", txt, re.S):
            ET.fromstring(svg)
        assert txt.count("<body") == 1 and txt.count("</body>") == 1
        assert txt.count("<main") == txt.count("</main>")


def test_le_javascript_est_valide(site):
    """`node --check` sur chaque fichier : une faute de frappe casserait tout l'écran."""
    if shutil.which("node") is None:
        pytest.skip("node absent")
    out, _ = site
    for js in sorted(out.glob("*.js")):
        r = subprocess.run(["node", "--check", str(js)], capture_output=True, text=True)
        assert r.returncode == 0, f"{js.name} : {r.stderr[:400]}"


def test_les_donnees_embarquees_sont_du_json_valide(site, res):
    out, _ = site
    txt = (out / "data.js").read_text(encoding="utf-8")
    payload = json.loads(txt.split("window.NCKL_DATA = ", 1)[1].split(";\n", 1)[0])
    assert len(payload["notions"]) == len(res.model.entities)
    assert payload["pack"] == "test"
    txt2 = (out / "exercices.js").read_text(encoding="utf-8")
    exos = json.loads(txt2.split("window.NCKL_EXERCISES = ", 1)[1].rstrip().rstrip(";"))
    assert exos == build_exercises(res.model)


def test_le_site_ne_depend_d_aucun_domaine_exterieur(site):
    """Hors ligne veut dire hors ligne : aucune ressource distante."""
    out, _ = site
    for page in sorted(out.rglob("*.html")):
        txt = page.read_text(encoding="utf-8")
        externes = re.findall(r'(?:href|src)="(https?://[^"]+)"', txt)
        assert not externes, f"{page.name} charge {externes[:2]}"


def test_les_homonymes_sont_signales_a_la_recherche(site, res):
    """La recherche doit poser la question, pas choisir à notre place."""
    out, _ = site
    data = (out / "data.js").read_text(encoding="utf-8")
    payload = json.loads(data.split("window.NCKL_DATA = ", 1)[1].split(";\n", 1)[0])
    alias_count = {}
    for n in payload["notions"]:
        for lab in [n["name"]] + n["aliases"]:
            alias_count.setdefault(lab.lower(), []).append(n["id"])
    assert len(alias_count.get("adresse ip", [])) == 2, (
        "les deux notions partageant « adresse IP » doivent être dans l'index de recherche")
    js = (out / "nckl.js").read_text(encoding="utf-8")
    assert "amb" in js, "la recherche doit marquer les libellés ambigus"


# ------------------------------------------------------------------ exercices
def test_les_exercices_ne_laissent_pas_fuiter_la_reponse(res):
    exos = build_exercises(res.model)
    for q in exos:
        corrects = [c for c in q["choices"] if c["correct"]]
        assert len(corrects) == 1, f"{q['id']} : {len(corrects)} bonne(s) réponse(s)"
        vraifaux = len(q["choices"]) == 2
        assert vraifaux or len(q["choices"]) >= 3, f"{q['id']} : pas assez de choix"
        if vraifaux:
            # Une question fermée doit offrir deux formulations comparables : sinon
            # la bonne réponse se repère à sa longueur, sans rien savoir du sujet.
            a, b = (len(c["text"]) for c in q["choices"])
            assert abs(a - b) <= 8, f"{q['id']} : les deux choix sont de longueurs inégales"
        textes = [c["text"] for c in q["choices"]]
        assert len(set(textes)) == len(textes), f"{q['id']} : deux choix identiques"
        # la bonne réponse ne doit pas être le seul choix cité dans l'énoncé
        bonne = corrects[0]["text"]
        if f"« {bonne} »" in q["prompt"]:
            pytest.fail(f"{q['id']} : la réponse « {bonne} » est écrite dans l'énoncé")


def test_les_exercices_sont_deterministes(res):
    a = build_exercises(res.model)
    b = build_exercises(res.model)
    assert a == b, "deux générations doivent donner exactement la même liste"


def test_tous_les_types_d_exercices_sont_produits(res):
    kinds = {q["kind"] for q in build_exercises(res.model)}
    assert {"nature", "relation", "automate", "motif", "analogie", "homonyme",
            "prérequis", "champ"} <= kinds


def test_chaque_exercice_porte_ses_notions(res):
    for q in build_exercises(res.model):
        assert q["notions"], f"{q['id']} ne dit pas quelles notions il met en jeu"
        for n in q["notions"]:
            assert n in res.model.entities, f"{q['id']} cite une notion inconnue {n}"


def test_l_analogie_est_interrogee_dans_les_deux_sens(res):
    exos = [q for q in build_exercises(res.model) if q["kind"] == "analogie"]
    sens = {(q["prompt"].split("»")[0], q["answer"]) for q in exos}
    assert len(sens) >= 4, "chaque alignement doit donner une question dans chaque sens"
    reponses = {q["answer"] for q in exos}
    assert any(r.startswith("prog.") for r in reponses)
    assert any(r.startswith("net.") for r in reponses)


def test_un_exercice_de_motif_ne_donne_pas_deja_la_reponse(res):
    for q in build_exercises(res.model):
        if q["kind"] != "motif":
            continue
        donnees = re.findall(r"« ([^»]+) »", q["prompt"])
        bonne = next(c["text"] for c in q["choices"] if c["correct"])
        assert bonne not in donnees, f"{q['id']} : la réponse figure déjà dans l'énoncé"


# ------------------------------------------------------------------ progression
def test_le_modele_de_l_apprenant_respecte_ses_regles():
    """Lecture du code : les trois règles annoncées doivent y être, pas seulement promises."""
    js = (ASSETS / "progress.js").read_text(encoding="utf-8")
    assert "events.push" in js and "events.splice" not in js, "le journal doit être en ajout seul"
    assert "level: from ? 1 : mine" in js, (
        "le transfert doit rester discret : au plus « rencontré », jamais « acquis »")
    assert "function ready" in js and "blockedBy" in js, "les prérequis doivent bloquer"


def test_la_file_de_revision_ne_propose_rien_de_bloque():
    js = (ASSETS / "progress.js").read_text(encoding="utf-8")
    bloc = js.split("function queue(", 1)[1].split("\n  }", 1)[0]
    assert "if (!ready(id)) return;" in bloc


def test_les_questions_fermees_ont_les_deux_reponses(res):
    """Si la réponse est toujours « non », on réussit sans rien savoir."""
    fermees = [q for q in build_exercises(res.model) if len(q["choices"]) == 2]
    assert fermees, "le corpus devrait produire des questions fermées"
    reponses = {q["answer"] for q in fermees}
    assert reponses == {"oui", "non"}, f"réponses rencontrées : {reponses}"


def test_les_paires_inter_domaines_viennent_d_abord(res, site):
    """L'écran des motifs doit montrer d'abord ce qui traverse un domaine.

    Apparier dans l'ordre de déclaration mettait les paires réseau-réseau en
    tête et reléguait la paire réseau-programmation à la fin : c'est pourtant
    elle qui montre que le mécanisme ne tient pas au domaine.
    """
    import re
    out, _ = site
    page = out / "m" / "pat.key_value_table.html"
    caps = re.findall(r"<figcaption>([^<]*)</figcaption>",
                      page.read_text(encoding="utf-8"))
    assert len(caps) >= 4
    paires = [(caps[i], caps[i + 1]) for i in range(0, len(caps) - 1, 2)]
    croisees = [i for i, (a, b) in enumerate(paires) if a != b]
    assert croisees, "il doit exister au moins une paire entre deux domaines"
    assert croisees[0] == 0, f"les paires croisées doivent ouvrir la page : {paires}"
    assert max(croisees) < len([p for p in paires if p[0] != p[1]])

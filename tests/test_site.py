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


# ------------------------------------------------------------------ ergonomie
# Les règles ci-dessous viennent du cours d'IHM (AFNOR Z67-110, J.-M. Pujos /
# CNAM). Elles sont vérifiables mécaniquement ; celles qui ne le sont pas —
# compatibilité avec les habitudes, qualité du vocabulaire — ne peuvent être
# jugées qu'en regardant, et des captures servent à cela.

CSS = ROOT / "nckl" / "assets" / "nckl.css"


def test_aucune_majuscule_forcee():
    """Un texte en majuscules se lit 13 % moins vite (Tullis, 1988)."""
    css = CSS.read_text(encoding="utf-8")
    sans_commentaires = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    fautes = [l for l in sans_commentaires.splitlines()
              if "text-transform" in l and "uppercase" in l]
    assert not fautes, "majuscules forcées : " + " | ".join(fautes)


def test_la_prose_est_bornee_en_largeur():
    """« La lecture est améliorée si la ligne fait 50 à 55 caractères. »"""
    css = CSS.read_text(encoding="utf-8")
    assert "--prose:" in css
    assert "max-width: var(--prose)" in css
    # les grilles et schémas, eux, doivent rester larges
    assert "max-width: none" in css


def test_les_cibles_tactiles_sont_assez_grandes():
    """Loi de Fitts : plus la cible est grande, plus on l'atteint vite."""
    css = CSS.read_text(encoding="utf-8")
    assert "--touch: 44px" in css
    for selecteur in ("button.icon", ".mainnav a", ".search input", ".item"):
        bloc = css.split(selecteur, 1)[1].split("}", 1)[0]
        assert "var(--touch)" in bloc or "48px" in bloc, f"{selecteur} sans cible minimale"
    assert "@media (pointer: coarse)" in css, "pas de renfort des cibles au doigt"


def test_chaque_page_dit_ou_l_on_est(site):
    """Guidage : la page courante est marquée dans le menu."""
    out, _ = site
    for nom in ("index.html", "cours.html", "exercices.html", "progression.html",
                "motifs.html", "parcours.html", "comment-lire.html"):
        txt = (out / nom).read_text(encoding="utf-8")
        assert txt.count('aria-current="page"') == 1, f"{nom} ne marque pas sa rubrique"
        assert f'href="{nom}" aria-current="page"' in txt, f"{nom} marque la mauvaise rubrique"


def test_le_menu_ne_depasse_pas_sept_entrees(site):
    """Concision : au-delà de 7±2, un menu cesse d'être lu (Miller, 1956)."""
    out, _ = site
    txt = (out / "index.html").read_text(encoding="utf-8")
    nav = txt.split('<nav class="mainnav"', 1)[1].split("</nav>", 1)[0]
    assert 3 <= nav.count("<a ") <= 7, f"{nav.count('<a ')} entrées de menu"


def test_la_navigation_marche_sans_javascript(site):
    """Le menu est un <details> : il s'ouvre sans script, au clavier compris."""
    out, _ = site
    txt = (out / "index.html").read_text(encoding="utf-8")
    assert "<details class=\"menu\">" in txt
    assert "<summary" in txt
    css = CSS.read_text(encoding="utf-8")
    assert ".menu[open] ~ .mainnav" in css, "l'ouverture doit être purement CSS"
    # la nav est HORS du <details> : un <details> fermé cache ses enfants,
    # ce qui ferait disparaître le menu sur grand écran.
    avant = txt.split('<nav class="mainnav"', 1)[0]
    assert "</details>" in avant, "la navigation ne doit pas être dans le <details>"


def test_on_peut_aller_droit_au_contenu(site):
    out, _ = site
    for nom in ("index.html", "exercices.html"):
        txt = (out / nom).read_text(encoding="utf-8")
        assert 'class="skip"' in txt and 'id="contenu"' in txt
        assert "<main" in txt


def test_les_reglages_de_confort_existent(site):
    """Souplesse : « l'outil doit s'adapter à l'homme et non l'inverse »."""
    out, _ = site
    txt = (out / "index.html").read_text(encoding="utf-8")
    assert 'id="theme-btn"' in txt and 'id="size-btn"' in txt
    css = CSS.read_text(encoding="utf-8")
    assert '[data-size="grand"]' in css and '[data-size="tres-grand"]' in css
    assert "prefers-reduced-motion" in css


def test_aucun_point_d_exclamation_dans_les_messages(site):
    """« Messages sans point d'exclamation ni mot hostile. »"""
    out, _ = site
    # Mots que le cours proscrit : ceux qui accusent l'utilisateur ou dramatisent.
    # « interdit » est exclu de la liste : c'est un verbe français ordinaire, et
    # une question d'identité de famille l'emploie à bon droit.
    hostiles = ("erreur fatale", "vous avez échoué", "opération illégale",
                "vous devez obligatoirement")
    for page in sorted(out.rglob("*.html")):
        txt = page.read_text(encoding="utf-8")
        visible = re.sub(r"<script.*?</script>", "", txt, flags=re.S)
        visible = re.sub(r"<[^>]+>", " ", visible)
        assert "!" not in visible, f"{page.name} contient un point d'exclamation"
        for mot in hostiles:
            assert mot not in visible.lower(), f"{page.name} : « {mot} »"


def test_un_schema_qui_defile_le_dit(site):
    """Guidage : rien ne doit se cacher hors de l'écran sans prévenir."""
    out, _ = site
    txt = (out / "n" / "net.arp_cache.html").read_text(encoding="utf-8")
    assert txt.count('class="diagram"') == txt.count('class="scroll-hint"'), (
        "chaque schéma doit annoncer qu'il défile sur petit écran")


def test_la_recherche_a_un_etat_vide():
    """Gestion des erreurs : un résultat vide dit quoi faire."""
    js = (ROOT / "nckl" / "assets" / "nckl.js").read_text(encoding="utf-8")
    assert "Aucune notion ne porte ce nom" in js
    assert "notions trouvées" in js, "le nombre de résultats doit être annoncé"


def test_une_question_peut_etre_reprise():
    """Contrôle explicite : on tolère le changement de décision."""
    js = (ROOT / "nckl" / "assets" / "quiz.js").read_text(encoding="utf-8")
    assert "Reprendre cette question" in js
    assert "compte[q.id]" in js, "une reprise ne doit pas regonfler le score affiché"


def test_la_couleur_n_est_jamais_seule():
    """« Ce ne doit pas être le seul élément discriminant. »"""
    css = CSS.read_text(encoding="utf-8")
    for etat in (".right", ".wrong"):
        bloc = css.split("button.choice" + etat + "::before", 1)
        assert len(bloc) == 2, f"l'état {etat} n'a pas de marque non colorée"
    assert '.tag.st-validated' in css and 'st-stub' in css

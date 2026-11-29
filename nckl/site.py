"""Générateur du site de consultation (lot 2), avec les exercices (lot 3) et la
progression (lot 4).

Choix d'architecture, et pourquoi il diffère du plan initial : pas de cadriciel,
pas d'étape de construction, pas de base compilée en WebAssembly. Le site est un
ensemble de fichiers HTML statiques accompagnés de deux fichiers de données en
JavaScript. Trois raisons :

- il s'ouvre par double-clic depuis le disque autant que servi par un serveur,
  alors que `fetch` et les modules ES sont bloqués sur `file://` ;
- il s'héberge tel quel sur des pages statiques, à l'adresse qui sert déjà
  d'espace de noms aux identifiants RDF ;
- il n'a aucune dépendance à installer, donc rien à maintenir à jour.

Le paquet SQLite reste le format d'échange pour une future application mobile ;
le site, lui, embarque les mêmes données sous une forme que le navigateur lit
sans rien installer.
"""
from __future__ import annotations

import html
import json
import shutil
from collections import defaultdict
from pathlib import Path

from .exercises import build_exercises, stats as exo_stats
from .explain import LEVELS_FR, NATURE_FR, STATUS_FR, Explainer
from .model import Model
from .render import Neighbourhood, render_machine, render_notion, render_pattern

ASSETS = Path(__file__).parent / "assets"

SHAPE_LEGEND = [
    ("identifier", "une étiquette à encoche, qui pointe vers ce qu'elle désigne"),
    ("entity", "un rectangle plein : ce qui agit"),
    ("datum", "un bandeau découpé en champs, lu de gauche à droite"),
    ("rule", "un cadre épais : ce qui entre à gauche, ce qui sort à droite"),
    ("operation", "un rectangle à coins arrondis : entrée, consultation, sortie"),
    ("state", "une table à deux colonnes, clé et valeur"),
    ("quantity", "une échelle graduée portant son unité"),
    ("event", "un hexagone qui arrive de l'extérieur"),
    ("role", "un emplacement en pointillés : une position, pas une chose"),
]


SCROLL_HINT = ('<p class="scroll-hint">Faites glisser le schéma pour le voir en entier.</p>')


def pl(n: int, mot: str, pluriel: str | None = None) -> str:
    """« 1 notion », « 3 notions ». Un message bien écrit ne dit pas « 1 notion(s) »."""
    return f"{n} {mot}" if abs(n) < 2 else f"{n} {pluriel or (mot + chr(115))}"


def e(x) -> str:
    return html.escape("" if x is None else str(x), quote=True)


class Site:
    def __init__(self, m: Model, out: Path, pack_version: str = "0"):
        self.m = m
        self.out = Path(out)
        self.nb = Neighbourhood(m)
        self.ex = Explainer(m, self.nb)
        self.pack_version = pack_version
        self.exercises = build_exercises(m, self.nb)
        self.by_family = defaultdict(list)
        self.by_domain = defaultdict(list)
        for eid, en in m.entities.items():
            if en.family:
                self.by_family[en.family].append(eid)
            self.by_domain[en.domain].append(eid)
        self.exo_by_notion = defaultdict(int)
        for q in self.exercises:
            for n in q["notions"]:
                self.exo_by_notion[n] += 1

    # ------------------------------------------------------------ ossature
    # Sept entrées au plus : au-delà, un menu cesse d'être lu (Miller, 7±2).
    # Les libellés sont courts et au vocabulaire de l'apprenant, pas au nôtre.
    NAV = [
        ("index.html", "Accueil"),
        ("cours.html", "Cours"),
        ("comment-lire.html", "Lire un schéma"),
        ("motifs.html", "Motifs"),
        ("parcours.html", "Parcours"),
        ("exercices.html", "Exercices"),
        ("progression.html", "Progression"),
    ]

    def page(self, depth: int, title: str, body: str, scripts: list | None = None,
             crumbs: str = "", active: str = "") -> str:
        """Le gabarit de toutes les pages.

        Guidage : la page courante est marquée, et pas seulement par la couleur.
        Le menu est un <details> — il se déplie sur petit écran, redevient une
        barre sur grand écran, et fonctionne sans JavaScript ni souris.
        """
        b = "../" * depth
        links = []
        for href, label in self.NAV:
            cur = ' aria-current="page"' if href == active else ""
            links.append(f'<a href="{b}{href}"{cur}>{e(label)}</a>')
        extra = "".join(f'<script src="{b}{s}"></script>' for s in (scripts or []))
        return f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} — NCKL</title>
<link rel="stylesheet" href="{b}nckl.css">
<link rel="manifest" href="{b}manifest.webmanifest">
<meta name="color-scheme" content="light dark">
<meta name="description" content="Bibliothèque normalisée de notions : {e(title)}">
<script src="{b}data.js"></script>
</head>
<body>
<a class="skip" href="#contenu">Aller au contenu</a>
<header class="topbar">
  <div class="topbar-row">
    <a class="brand" href="{b}index.html">NCKL</a>
    <details class="menu">
      <summary aria-label="Ouvrir le menu">Menu</summary>
    </details>
    <div class="tools">
      <button id="size-btn" class="icon" type="button"
              title="Changer la taille du texte">Aa</button>
      <button id="theme-btn" class="icon" type="button"
              title="Changer de thème">Thème</button>
    </div>
    <nav class="mainnav" aria-label="Navigation principale">{"".join(links)}</nav>
    <div class="search">
      <label class="sr-only" for="q">Chercher une notion</label>
      <input id="q" type="search" placeholder="Chercher une notion…"
             autocomplete="off">
      <div class="search-results" role="listbox" aria-label="Résultats"></div>
    </div>
  </div>
</header>
<main class="wrap" id="contenu">
{crumbs}
{body}
</main>
<footer class="site">
  Bibliothèque normalisée de notions · paquet {e(self.pack_version)} ·
  <span class="offline">consultable hors ligne</span>
</footer>
<script src="{b}nckl.js"></script>
<script src="{b}progress.js"></script>
{extra}
</body>
</html>
"""

    def write(self, rel: str, content: str) -> None:
        p = self.out / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")

    def link(self, eid: str, depth: int) -> str:
        b = "../" * depth
        return f'<a href="{b}n/{e(eid)}.html">{e(self.nb.name(eid))}</a>'

    def status_tag(self, en) -> str:
        return (f'<span class="tag st-{e(en.status)}">{e(STATUS_FR.get(en.status, en.status))}</span>')

    # ------------------------------------------------------------ fiche notion
    def notion_page(self, eid: str) -> str:
        en = self.m.entities[eid]
        data = self.ex.explain(eid)
        head = data["head"]
        svg, legend = render_notion(self.m, eid, self.nb)

        crumbs = (f'<p class="crumbs"><a href="../index.html">Accueil</a> › '
                  f'<a href="../d/{e(en.domain)}.html">{e(head["domain_label"])}</a>'
                  + (f' › <a href="../f/{e(en.family)}.html">{e(head["family_label"])}</a>'
                     if en.family else "") + "</p>")

        tags = [f'<span class="tag">{e(head["nature_label"])}</span>']
        if head["level"]:
            tags.append(f'<span class="tag">niveau {e(LEVELS_FR.get(head["level"], head["level"]))}</span>')
        tags.append(self.status_tag(en))
        if en.abstract:
            tags.append('<span class="tag">notion générale</span>')
        for t in en.tags:
            tags.append(f'<span class="tag">{e(t)}</span>')

        parts = [crumbs, '<div class="card">',
                 f"<h1>{e(head['name'])}</h1>"]
        if head["aliases"]:
            parts.append('<p class="sub">appelée aussi ' +
                         ", ".join(f"« {e(a)} »" for a in head["aliases"]) + "</p>")
        parts.append(f'<p class="row">{"".join(tags)}</p>')
        parts.append(f'<p data-mastery="{e(eid)}" class="small"></p>')
        if head["definition"]:
            parts.append(f'<p class="lede">{e(head["definition"])}</p>')
        else:
            parts.append(f'<p class="notice gap">{e(head["definition_missing"])}</p>')
        if head["question"]:
            parts.append(f'<p class="sub"><b>Question d\'identité de la famille :</b> '
                         f'{e(head["question"])}</p>')
        parts.append("</div>")

        parts.append('<h2>Schéma</h2>')
        parts.append(f'<div class="diagram">{svg}</div>{SCROLL_HINT}')
        if legend:
            parts.append(f'<p class="legend">{e(legend)} '
                         f'<a href="../comment-lire.html">Comment lire un schéma</a></p>')

        parts.append('<div class="card"><div class="blocks">')
        for blk in data["blocks"]:
            parts.append(f'<section class="block"><h3>{e(blk["title"])}</h3>')
            if blk["items"]:
                parts.append("<ul>")
                for it in blk["items"]:
                    if it["refs"]:
                        txt = e(it["text"])
                        for r in it["refs"]:
                            nm = e(self.nb.name(r))
                            if nm in txt:
                                txt = txt.replace(nm, f'<a href="{e(r)}.html">{nm}</a>', 1)
                            else:
                                txt += f' ({self.link(r, 1)})'
                        parts.append(f"<li>{txt}</li>")
                    else:
                        parts.append(f'<li>{e(it["text"])}</li>')
                parts.append("</ul>")
            if blk.get("missing"):
                parts.append(f'<p class="empty">{e(blk["missing"])}</p>')
            if blk.get("note"):
                parts.append(f'<p class="small muted">{e(blk["note"])}</p>')
            parts.append("</section>")
        parts.append("</div></div>")

        # automate attaché à cette notion
        for mc in self.m.machines:
            if mc.entity == eid:
                parts.append(f'<h2>Automate</h2><div class="diagram">'
                             f"{render_machine(self.m, mc, self.nb)}</div>" + SCROLL_HINT)
                parts.append('<p class="legend">L\'état de départ et les états finaux sont '
                             'marqués ; une transition en pointillés revient en arrière.</p>')

        # occurrences de motifs où cette notion apparaît
        occs = [o for o in getattr(self.m, "occurs_valid", [])
                if eid in o.bindings.values()]
        if occs:
            parts.append("<h2>Motifs où elle apparaît</h2>")
            for o in occs:
                p = self.m.patterns[o.pattern]
                parts.append(f'<div class="diagram">'
                             f"{render_pattern(self.m, o.pattern, o.bindings, self.nb)}</div>"
                             + SCROLL_HINT +
                             f'<p class="legend">Motif « {e(p.label)} » — '
                             f'<a href="../m/{e(o.pattern)}.html">voir le même motif ailleurs</a></p>')

        if self.exo_by_notion.get(eid):
            parts.append(f'<h2>S\'exercer</h2><div id="quiz-notion" data-notion="{e(eid)}"></div>')

        return self.page(1, head["name"], "\n".join(parts),
                         scripts=["exercices.js", "quiz.js"])

    # ------------------------------------------------------------ familles, domaines
    def family_page(self, fid: str) -> str:
        fam = self.m.families[fid]
        ids = sorted(self.by_family[fid], key=lambda i: self.nb.name(i))
        items = "".join(
            f'<li><a class="item" href="../n/{e(i)}.html"><span class="nm">{e(self.nb.name(i))}</span>'
            f'<span class="ds">{e(STATUS_FR.get(self.m.entities[i].status, ""))}</span></a></li>'
            for i in ids)
        body = f"""
<p class="crumbs"><a href="../index.html">Accueil</a> ›
  <a href="../d/{e(fam.domain)}.html">{e(self.m.domains[fam.domain].label
                                        if fam.domain in self.m.domains else fam.domain)}</a></p>
<div class="card">
  <h1>{e(fam.label)}</h1>
  <p class="sub">{e(NATURE_FR.get(fam.nature, fam.nature))} · {pl(len(ids), "notion")}</p>
  {f'<p class="lede">{e(fam.question)}</p>' if fam.question else ''}
  <p class="small muted">Toutes les notions de cette famille se lisent avec le même schéma et
  les mêmes rubriques, dans le même ordre.
  <a href="../comment-lire.html">Comment lire un schéma</a></p>
  {f'<p class="small muted">Caractéristiques de la famille : {e(", ".join(fam.attrs))}</p>'
   if fam.attrs else ''}
</div>
<ul class="grid">{items}</ul>
"""
        return self.page(1, fam.label, body)

    def domain_page(self, did: str) -> str:
        dom = self.m.domains[did]
        fams = sorted((f for f in self.m.families.values() if f.domain == did),
                      key=lambda f: f.label)
        cards = "".join(
            f'<li><a class="item" href="../f/{e(f.id)}.html"><span class="nm">{e(f.label)}</span>'
            f'<span class="ds">{e(NATURE_FR.get(f.nature, f.nature))} · '
            f'{pl(len(self.by_family[f.id]), "notion")}</span></a></li>' for f in fams)
        body = f"""
<p class="crumbs"><a href="../index.html">Accueil</a></p>
<div class="card">
  <h1>{e(dom.label)}</h1>
  <p class="sub">{pl(len(fams), "famille")}, {pl(len(self.by_domain[did]), "notion")}</p>
</div>
<ul class="grid">{cards}</ul>
"""
        return self.page(1, dom.label, body)

    # ------------------------------------------------------------ motifs
    def _domains_of(self, occ) -> frozenset:
        return frozenset(self.m.entities[x].domain for x in occ.bindings.values()
                         if x in self.m.entities)

    def pair_occurrences(self, occs: list) -> list:
        """Apparie les occurrences en mettant d'abord celles de domaines différents.

        Apparier dans l'ordre de déclaration mettrait les paires réseau-réseau
        en tête et reléguerait la paire réseau-programmation à la fin : or c'est
        exactement celle qui montre que le mécanisme ne tient pas au domaine.
        """
        restantes = list(occs)
        paires = []
        while len(restantes) >= 2:
            a = restantes.pop(0)
            da = self._domains_of(a)
            autre = next((o for o in restantes if not (self._domains_of(o) & da)), None)
            if autre is None:
                autre = restantes[0]
            restantes.remove(autre)
            paires.append([a, autre])
        if restantes:
            paires.append([restantes[0]])
        # les paires qui traversent deux domaines d'abord, l'ordre restant stable
        paires.sort(key=lambda p: len(p) < 2 or not (self._domains_of(p[0])
                                                     & self._domains_of(p[1])),
                    reverse=True)
        return paires

    def pattern_page(self, pid: str) -> str:
        p = self.m.patterns[pid]
        occs = [o for o in getattr(self.m, "occurs_valid", []) if o.pattern == pid]
        parts = [f'<p class="crumbs"><a href="../motifs.html">Motifs et analogies</a></p>',
                 '<div class="card">', f"<h1>{e(p.label)}</h1>",
                 f'<p class="sub">{pl(len(p.vars), "variable")}, {pl(len(p.edges), "arête")}, '
                 f"{pl(len(occs), 'occurrence')}</p>",
                 '<p class="lede">Un motif est un petit graphe typé. Deux notions sont analogues '
                 'quand elles occupent la même place dans deux occurrences du même motif — '
                 "c'est une définition vérifiable par machine, pas une impression.</p>",
                 "</div>",
                 f'<div class="diagram">{render_pattern(self.m, pid, None, self.nb)}</div>'
                 + SCROLL_HINT,
                 '<p class="legend">Le motif seul : des emplacements typés, sans contenu.</p>']
        if len(occs) >= 2:
            parts.append("<h2>Le même mécanisme, deux fois</h2>")
            parts.append('<p class="sub">Les deux dessins ont exactement la même forme. '
                         "Ce qui change, c'est seulement ce qui remplit les emplacements. "
                         "Les paires qui traversent deux domaines viennent d'abord : c'est "
                         "là que la ressemblance apprend le plus.</p>")
            for pair in self.pair_occurrences(occs):
                cells = ""
                for o in pair:
                    dom = {self.m.entities[x].domain for x in o.bindings.values()}
                    labels = ", ".join(sorted(
                        self.m.domains[d].label if d in self.m.domains else d for d in dom))
                    cells += (f'<figure><figcaption>{e(labels)}</figcaption>'
                              f'<div class="diagram">'
                              f"{render_pattern(self.m, pid, o.bindings, self.nb, title='')}</div>"
                              "</figure>")
                parts.append(f'<div class="twin">{cells}</div>')
        elif occs:
            for o in occs:
                parts.append(f'<div class="diagram">'
                             f"{render_pattern(self.m, pid, o.bindings, self.nb)}</div>")
            parts.append('<p class="notice gap">Une seule occurrence déclarée : il faut au moins '
                         "deux occurrences pour qu'une analogie existe.</p>")
        else:
            parts.append('<p class="notice gap">Aucune occurrence déclarée : ce motif ne sert '
                         "encore à rien. Déclarez OCCURS pour le faire vivre.</p>")

        aligns = [a for a in self.m.aligns if a.via == pid]
        if aligns:
            parts.append("<h2>Analogies établies par ce motif</h2><ul class='plain'>")
            for a in aligns:
                parts.append(f'<li class="item">{self.link(a.left, 1)} ↔ {self.link(a.right, 1)}'
                             + (f'<span class="ds">{e(a.why)}</span>' if a.why else "") + "</li>")
            parts.append("</ul>")
        return self.page(1, p.label, "\n".join(parts), active="motifs.html")

    def patterns_index(self) -> str:
        rows = []
        for pid, p in sorted(self.m.patterns.items()):
            occs = [o for o in getattr(self.m, "occurs_valid", []) if o.pattern == pid]
            doms = sorted({self.m.entities[x].domain for o in occs for x in o.bindings.values()})
            rows.append(
                f'<li><a class="item" href="m/{e(pid)}.html"><span class="nm">{e(p.label)}</span>'
                f'<span class="ds">{pl(len(occs), "occurrence")}'
                + (f" · {e(', '.join(doms))}" if doms else "")
                + "</span></a></li>")
        ana = [a for a in self.m.aligns if a.kind == "analogous"]
        lines = "".join(
            f'<tr><td>{self.link(a.left, 0)}</td><td>{self.link(a.right, 0)}</td>'
            f'<td>{e(self.m.patterns[a.via].label) if a.via in self.m.patterns else ""}</td>'
            f'<td class="muted">{e(a.why or "")}</td></tr>' for a in ana)
        body = f"""
<div class="card">
  <h1>Motifs et analogies</h1>
  <p class="lede">C'est ici que le projet tient sa promesse : un même mécanisme, reconnu
  d'un domaine à l'autre parce qu'il se dessine exactement pareil.</p>
  <p class="sub">{pl(len(self.m.patterns), "motif")}, {pl(len(ana), "analogie déclarée", "analogies déclarées")}</p>
</div>
<ul class="grid">{"".join(rows)}</ul>
<h2>Analogies</h2>
<table class="data"><thead><tr><th>Notion</th><th>Son analogue</th><th>Par le motif</th>
<th>Pourquoi</th></tr></thead><tbody>{lines or '<tr><td colspan="4">aucune</td></tr>'}</tbody></table>
"""
        return self.page(0, "Motifs et analogies", body, active="motifs.html")

    # ------------------------------------------------------------ automates
    def machine_page(self, mc) -> str:
        rows = "".join(
            f'<tr><td>{e(t["src"])}</td><td>{self.link(t["event"], 1)}</td>'
            f'<td>{e(t["guard"] or "")}</td><td>{e(t["action"] or "")}</td>'
            f'<td>{e(t["dst"])}</td></tr>' for t in mc.transitions)
        body = f"""
<p class="crumbs"><a href="../automates.html">Automates</a></p>
<div class="card">
  <h1>{e(self.nb.name(mc.entity))} — automate</h1>
  <p class="sub">état de départ {e(mc.initial or "?")} ·
     {pl(len(mc.transitions), "transition")} ·
     {"états finaux" if len(mc.finals) > 1 else "état final"} {e(", ".join(mc.finals) or "aucun")}</p>
</div>
<div class="diagram">{render_machine(self.m, mc, self.nb)}</div>{SCROLL_HINT}
<h2>Table des transitions</h2>
<table class="data"><thead><tr><th>Depuis</th><th>Événement</th><th>Garde</th><th>Action</th>
<th>Vers</th></tr></thead><tbody>{rows}</tbody></table>
"""
        return self.page(1, self.nb.name(mc.entity) + " — automate", body)

    def machines_index(self) -> str:
        items = "".join(
            f'<li><a class="item" href="a/{e(mc.id)}.html">'
            f'<span class="nm">{e(self.nb.name(mc.entity))}</span>'
            f'<span class="ds">{pl(len(mc.transitions), "transition")}</span></a></li>'
            for mc in self.m.machines)
        body = f"""
<div class="card"><h1>Automates</h1>
<p class="lede">Une dynamique discrète : des états, des événements, des gardes et des actions.
La dynamique continue reste hors périmètre, et c'est assumé.</p></div>
<ul class="grid">{items or '<li class="muted">aucun automate</li>'}</ul>
"""
        return self.page(0, "Automates", body)

    # ------------------------------------------------------------ cours
    def course_page(self, c) -> str:
        """Le plan du cours, séance par séance : c'est l'écran qui enseigne."""
        taught = set()
        parts = [f'<p class="crumbs"><a href="../cours.html">Cours</a></p>',
                 '<div class="card">', f"<h1>{e(c.title)}</h1>"]
        meta = []
        if c.audience:
            meta.append(e(c.audience))
        if c.level:
            meta.append("niveau " + e(LEVELS_FR.get(c.level, c.level)))
        meta.append(pl(len(c.sessions), "séance"))
        if c.minutes:
            meta.append(f"{c.minutes // 60} h {c.minutes % 60:02d}")
        meta.append(pl(len(set(c.taught)), "notion enseignée", "notions enseignées"))
        parts.append('<p class="sub">' + " · ".join(meta) + "</p>")
        if c.summary:
            parts.append(f'<p class="lede">{e(c.summary)}</p>')
        if c.objectives:
            parts.append("<h3>À la fin, vous saurez</h3><ul>")
            parts += [f"<li>{e(o)}</li>" for o in c.objectives]
            parts.append("</ul>")
        if c.assumed:
            parts.append('<h3>Supposé déjà connu</h3><p class="small">'
                         + ", ".join(self.link(a, 1) for a in c.assumed)
                         + '</p><p class="small muted">Ce cours ne réexplique pas ces notions, '
                           "mais il les mobilise. Le compilateur a vérifié qu'aucune autre "
                           "notion enseignée ne manque d'un prérequis.</p>")
        parts.append('<div class="meter" title="progression"><span data-course-meter="'
                     + e(c.id) + '"></span></div>')
        parts.append('<p class="small muted" data-course-state="' + e(c.id) + '"></p>')
        parts.append("</div>")

        for s in c.sessions:
            parts.append(f'<section class="card seance">')
            head = [f"{s.minutes} min"] if s.minutes else []
            if s.locator:
                head.append(e(s.locator))
            parts.append(f'<h2><span class="num">Séance {s.index}</span> {e(s.title)}</h2>')
            if head:
                parts.append('<p class="sub">' + " · ".join(head) + "</p>")
            if s.summary:
                parts.append(f"<p>{e(s.summary)}</p>")
            if s.objectives:
                parts.append("<h3>Objectifs de la séance</h3><ul>")
                parts += [f"<li>{e(o)}</li>" for o in s.objectives]
                parts.append("</ul>")
            if s.teaches:
                parts.append("<h3>Notions enseignées</h3><ul class=\"grid\">")
                for n in s.teaches:
                    en = self.m.entities[n]
                    parts.append(
                        f'<li><a class="item" href="../n/{e(n)}.html">'
                        f'<span class="nm">{e(self.nb.name(n))}</span>'
                        f'<span class="ds">{e(NATURE_FR.get(en.nature, en.nature or ""))}</span>'
                        f'<span class="ds" data-mastery="{e(n)}"></span></a></li>')
                parts.append("</ul>")
                taught |= set(s.teaches)
            if s.revisits:
                parts.append('<h3>Reprises</h3><p class="small">'
                             + ", ".join(self.link(n, 1) for n in s.revisits) + "</p>")
            for sc in s.scenes:
                parts.append('<section class="scene">')
                parts.append(f'<h3 class="scene-title">Scène {sc.index} — {e(sc.title)}</h3>')
                if sc.question:
                    parts.append(f'<p class="scene-q">{e(sc.question)}</p>')
                if sc.summary:
                    parts.append(f'<p class="small">{e(sc.summary)}</p>')
                parts.append('<p class="small">Notions mobilisées : '
                             + ", ".join(self.link(n, 1) for n in sc.mobilises) + "</p>")
                if sc.locator:
                    parts.append(f'<p class="small muted">{e(sc.locator)}</p>')
                parts.append("</section>")
            ids = ",".join(sorted(set(s.all_notions)))
            if ids:
                parts.append(f'<details class="exos"><summary>S\'exercer sur cette séance'
                             f'</summary><div data-quiz-notions="{e(ids)}"></div></details>')
            parts.append("</section>")
        return self.page(1, c.title, "\n".join(parts),
                         scripts=["exercices.js", "quiz.js", "cours-ui.js"],
                         active="cours.html")

    def courses_index(self) -> str:
        if not self.m.courses:
            body = ('<div class="card"><h1>Cours</h1><p class="notice gap">Aucun cours '
                    "déclaré. Un cours s'écrit en NCKL, comme les notions : voir "
                    "<code>corpus/cours/</code>.</p></div>")
            return self.page(0, "Cours", body, active="cours.html")
        items = []
        for c in self.m.courses.values():
            items.append(
                f'<li><a class="item" href="c/{e(c.id)}.html">'
                f'<span class="nm">{e(c.title)}</span>'
                f'<span class="ds">{e(c.audience or "")} · {pl(len(c.sessions), "séance")} · '
                f'{pl(len(set(c.taught)), "notion")}</span></a></li>')
        body = f"""
<div class="card">
  <h1>Cours</h1>
  <p class="lede">Un cours ne redéfinit rien : il mobilise des notions déjà écrites, dans
  son propre ordre d'exposition. Le compilateur vérifie qu'aucune notion enseignée ne
  demande quelque chose qui n'a été ni vu avant, ni déclaré acquis.</p>
</div>
<ul class="grid">{"".join(items)}</ul>
"""
        return self.page(0, "Cours", body, active="cours.html")

    def courses_ui_js(self) -> str:
        return """/* Écran de cours : progression par séance, et exercices à la demande. */
(function () {
  "use strict";
  var P = window.NCKLProgress, D = window.NCKL_DATA || {};

  function notionsOf(el) {
    return (el.getAttribute("data-quiz-notions") || "").split(",").filter(Boolean);
  }

  document.addEventListener("DOMContentLoaded", function () {
    // Progression du cours : part des notions enseignées qui sont acquises.
    document.querySelectorAll("[data-course-meter]").forEach(function (el) {
      var ids = [];
      document.querySelectorAll("[data-mastery]").forEach(function (m) {
        var id = m.getAttribute("data-mastery");
        if (id && ids.indexOf(id) < 0) ids.push(id);
      });
      var done = ids.filter(function (id) { return P.effective(id).level >= 2; }).length;
      var pct = ids.length ? Math.round((100 * done) / ids.length) : 0;
      el.style.width = pct + "%";
      var state = document.querySelector("[data-course-state]");
      if (state) {
        state.textContent = done + (done > 1 ? " notions acquises" : " notion acquise")
          + " sur " + ids.length + (ids.length > 1 ? " enseignées" : " enseignée")
          + " (" + pct + " %).";
      }
    });

    // Les exercices d'une séance ne se chargent qu'à l'ouverture du volet :
    // on ne fait pas travailler le navigateur pour un volet qui reste fermé.
    document.querySelectorAll("details.exos").forEach(function (d) {
      d.addEventListener("toggle", function () {
        if (!d.open) return;
        var host = d.querySelector("[data-quiz-notions]");
        if (!host || host.dataset.loaded) return;
        host.dataset.loaded = "1";
        var ids = notionsOf(host);
        window.NCKLQuiz.start(host, 8, function (q) {
          return q.notions.some(function (n) { return ids.indexOf(n) >= 0; });
        });
      });
    });
  });
})();
"""

    # ------------------------------------------------------------ parcours
    def path_page(self) -> str:
        from .path import learning_path
        targets = sorted(
            {p.after for p in self.m.prereqs},
            key=lambda i: self.nb.name(i))
        blocks = []
        for t in targets:
            steps = learning_path(self.m, t)
            lis = "".join(
                f'<li><a class="item" href="n/{e(s["id"])}.html">'
                f'<span class="nm">{i}. {e(s["name"])}</span>'
                f'<span class="ds" data-mastery="{e(s["id"])}"></span></a></li>'
                for i, s in enumerate(steps, 1))
            blocks.append(f'<h2>Vers « {e(self.nb.name(t))} »</h2>'
                          f'<p class="sub">{pl(len(steps), "étape")}, dans l\'ordre des prérequis</p>'
                          f'<ul class="grid">{lis}</ul>')
        body = f"""
<div class="card"><h1>Parcours d'apprentissage</h1>
<p class="lede">Chaque parcours est l'ordre topologique des prérequis d'un objectif :
il n'est pas écrit à la main, il est calculé depuis le graphe pédagogique.</p></div>
{"".join(blocks) or '<p class="notice gap">Aucun prérequis déclaré dans le corpus.</p>'}
"""
        return self.page(0, "Parcours", body, active="parcours.html")

    # ------------------------------------------------------------ exercices
    def exercises_page(self) -> str:
        st = exo_stats(self.exercises)
        kinds = "".join(f'<option value="{e(k)}">{e(k)} ({v})</option>'
                        for k, v in st["par_type"].items())
        body = f"""
<div class="card">
  <h1>Exercices</h1>
  <p class="lede">{st["total"]} questions, aucune rédigée à la main : chacune vient
  d'une structure déclarée dans le corpus — une relation, une transition, une occurrence
  de motif, un homonyme, un prérequis.</p>
  <p class="sub">{pl(st["notions_couvertes"], "notion couverte", "notions couvertes")}</p>
  <div class="row">
    <label>Type
      <select id="quiz-kind"><option value="">tous</option>{kinds}</select></label>
    <label>Nombre
      <select id="quiz-count"><option>5</option><option selected>10</option>
      <option>20</option></select></label>
    <button id="quiz-go" class="primary" type="button">Nouvelle série</button>
  </div>
  <p class="small muted">Les questions suivent votre progression : d'abord ce qui est dû,
  puis ce qui est nouveau. Rien dont les prérequis ne sont pas acquis.</p>
</div>
<div id="quiz"></div>
"""
        return self.page(0, "Exercices", body, scripts=["exercices.js", "quiz.js"],
                         active="exercices.html")

    # ------------------------------------------------------------ progression
    def progress_page(self) -> str:
        body = """
<div class="card">
  <h1>Progression</h1>
  <p class="lede">Votre progression est une suite de faits datés, empilés et jamais
  réécrits. Le corpus, lui, reste en lecture seule : il n'y a donc aucun conflit à
  arbitrer quand on synchronise.</p>
  <div id="summary"></div>
</div>
<div class="card">
  <h2>Transfert</h2>
  <p class="sub">Maîtriser une notion donne une avance sur ses analogues, parce qu'elles
  remplissent la même variable du même motif. Cette avance vaut « déjà rencontré »,
  jamais « acquis » : tant qu'il n'y a pas de données d'apprenants, mesurer plus finement
  serait inventer.</p>
  <div id="transfer"></div>
</div>
<div class="card">
  <h2>À revoir maintenant</h2>
  <div id="queue"></div>
</div>
<div class="card">
  <h2>Vos données</h2>
  <p class="sub">Tout reste sur cet appareil. L'export ci-dessous est exactement ce
  qu'un serveur recevrait le jour où la synchronisation existera.</p>
  <div class="row">
    <button id="exp" class="ghost" type="button">Exporter</button>
    <button id="imp" class="ghost" type="button">Importer</button>
    <button id="raz" class="ghost" type="button">Tout effacer</button>
  </div>
  <textarea id="io" rows="6" style="width:100%;margin-top:10px;display:none"></textarea>
</div>
<script src="progression-ui.js"></script>
"""
        return self.page(0, "Progression", body, active="progression.html")

    # ------------------------------------------------------------ comment lire
    def howto_page(self) -> str:
        cards = []
        for nature, desc in SHAPE_LEGEND:
            examples = [i for i, x in self.m.entities.items()
                        if x.nature == nature and x.status != "stub"][:1]
            svg = ""
            if examples:
                svg, legend = render_notion(self.m, examples[0], self.nb)
                svg = f'<div class="diagram">{svg}</div><p class="legend">{e(legend)}</p>'
            cards.append(
                f'<section class="card"><h2><span class="shape-key k-{e(nature)}"></span> '
                f"{e(NATURE_FR.get(nature, nature))}</h2>"
                f'<p class="sub">{e(desc)}</p>'
                + (f'<p class="small muted">Exemple : {self.link(examples[0], 0)}</p>' if examples else "")
                + svg + "</section>")
        body = f"""
<div class="card">
  <h1>Comment lire un schéma</h1>
  <p class="lede">Il y a neuf schémas, pas soixante. Une notion se dessine selon sa
  <b>nature</b> ; la famille n'ajoute que le vocabulaire. Apprendre ces neuf formes une
  fois suffit pour lire toutes les notions, dans tous les domaines.</p>
  <p class="sub">La nature est portée par la forme du dessin et par le mot écrit, jamais
  par la couleur : neuf couleurs ne se distinguent pas de façon fiable, et un schéma doit
  rester lisible en noir et blanc comme pour un œil qui confond les teintes.</p>
</div>
{"".join(cards)}
"""
        return self.page(0, "Comment lire un schéma", body, active="comment-lire.html")

    # ------------------------------------------------------------ accueil
    def index_page(self) -> str:
        st = exo_stats(self.exercises)
        doms = "".join(
            f'<li><a class="item" href="d/{e(d)}.html"><span class="nm">{e(dd.label)}</span>'
            f'<span class="ds">{pl(len(self.by_domain[d]), "notion")}</span></a></li>'
            for d, dd in sorted(self.m.domains.items(), key=lambda kv: kv[1].label))
        gaps = [i for i, x in self.m.entities.items() if x.status == "stub"]
        n_seances = sum(len(c.sessions) for c in self.m.courses.values())
        cours_desc = (f"{pl(len(self.m.courses), 'cours', 'cours')}, "
                      f"{pl(n_seances, 'séance')}, le plan et les exercices"
                      if self.m.courses else "aucun cours déclaré")
        novalid = [i for i, x in self.m.entities.items() if x.status == "validated"]
        body = f"""
<div class="card">
  <h1>Bibliothèque normalisée de notions</h1>
  <p class="lede">Les notions sont écrites une fois, typées et vérifiées, puis toujours
  représentées de la même façon. Les cours ne font que les mobiliser dans des contextes
  différents : c'est cette répétition qui doit rendre les mécanismes reconnaissables.</p>
  <p class="row">
    <span class="tag">{len(self.m.entities)} notions</span>
    <span class="tag">{len(self.m.domains)} domaines</span>
    <span class="tag">{len(self.m.patterns)} motifs</span>
    <span class="tag">{st["total"]} exercices</span>
    <span class="tag">{len(self.m.courses)} cours</span>
    <span class="tag">{pl(len(novalid), "validée", "validées")}</span>
  </p>
</div>
<div class="spread">
  <a class="item" href="cours.html"><span class="nm">Suivre un cours</span>
  <span class="ds">{cours_desc}</span></a>
  <a class="item" href="comment-lire.html"><span class="nm">Commencer par les neuf formes</span>
  <span class="ds">Lire n'importe quelle notion après dix minutes</span></a>
  <a class="item" href="motifs.html"><span class="nm">Voir une analogie</span>
  <span class="ds">Le même mécanisme dans deux domaines, dessiné deux fois pareil</span></a>
  <a class="item" href="exercices.html"><span class="nm">S'exercer</span>
  <span class="ds">{st["total"]} questions engendrées depuis le graphe</span></a>
</div>
<h2>Domaines</h2>
<ul class="grid">{doms}</ul>
<h2>Automates</h2>
<p class="sub"><a href="automates.html">{pl(len(self.m.machines), 'automate')}</a></p>
{f'<p class="notice gap">{pl(len(gaps), "notion est encore une ébauche", "notions sont encore des ébauches")} : '
 f'elles apparaissent dans les schémas mais n\'ont ni définition ni source.</p>' if gaps else ''}
"""
        return self.page(0, "Accueil", body, active="index.html")

    # ------------------------------------------------------------ données
    def data_js(self) -> str:
        notions = [{
            "id": i,
            "name": self.nb.name(i),
            "aliases": list(x.aliases),
            "domain": x.domain,
            "family": x.family,
            "nature": x.nature,
            "level": x.level,
            "status": x.status,
        } for i, x in sorted(self.m.entities.items())]
        labels = {f.id: f.label for f in self.m.families.values()}
        labels.update({d: dd.label for d, dd in self.m.domains.items()})
        payload = {
            "pack": self.pack_version,
            "base": "",
            "notions": notions,
            "names": {i: self.nb.name(i) for i in self.m.entities},
            "labels": labels,
            "prereqs": [{"before": p.before, "after": p.after, "strength": p.strength}
                        for p in self.m.prereqs],
            "aligns": [{"left": a.left, "kind": a.kind, "right": a.right, "via": a.via}
                       for a in self.m.aligns],
        }
        return ("/* Engendré par nckl.site — ne pas modifier à la main. */\n"
                "window.NCKL_DATA = " + json.dumps(payload, ensure_ascii=False, indent=1) + ";\n"
                "// Chemin relatif rétabli par chaque page (les fiches sont un cran plus bas).\n"
                "(function(){var d=document.currentScript;if(!d)return;"
                "var m=d.getAttribute('src')||'';"
                "window.NCKL_DATA.base=m.slice(0,m.length-'data.js'.length);})();\n")

    def exercises_js(self) -> str:
        return ("/* Engendré par nckl.site — ne pas modifier à la main. */\n"
                "window.NCKL_EXERCISES = "
                + json.dumps(self.exercises, ensure_ascii=False, indent=1) + ";\n")

    def progress_ui_js(self) -> str:
        return """/* Écran de progression : lecture seule du journal tenu par progress.js. */
(function () {
  "use strict";
  var P = window.NCKLProgress, D = window.NCKL_DATA || {};
  function el(t, c, x) { var e = document.createElement(t); if (c) e.className = c;
    if (x != null) e.textContent = x; return e; }
  function link(id) { var a = el("a", null, (D.names || {})[id] || id);
    a.href = D.base + "n/" + id + ".html"; return a; }

  function render() {
    var s = P.summary();
    var host = document.getElementById("summary");
    host.innerHTML = "";
    var t = el("table", "data");
    t.innerHTML = "<tbody>"
      + "<tr><th>Notions du corpus</th><td class='num'>" + s.notions + "</td></tr>"
      + "<tr><th>Solides</th><td class='num'>" + s.counts[3] + "</td></tr>"
      + "<tr><th>Acquises</th><td class='num'>" + s.counts[2] + "</td></tr>"
      + "<tr><th>Rencontrées</th><td class='num'>" + s.counts[1] + "</td></tr>"
      + "<tr><th>À découvrir</th><td class='num'>" + s.counts[0] + "</td></tr>"
      + "<tr><th>Réponses données</th><td class='num'>" + s.answers
      + (s.taux === null ? "" : " (" + s.taux + " % justes)") + "</td></tr>"
      + "</tbody>";
    host.appendChild(t);
    var m = el("div", "meter");
    var done = s.counts[2] + s.counts[3];
    m.innerHTML = "<span style='width:" + (s.notions ? (100 * done / s.notions) : 0) + "%'></span>";
    host.appendChild(m);
    host.appendChild(el("p", "small muted",
      done + (done > 1 ? " notions acquises" : " notion acquise")
      + " ou solides sur " + s.notions + "."));

    var tr = document.getElementById("transfer");
    tr.innerHTML = "";
    var rows = [];
    (D.notions || []).forEach(function (n) {
      var e = P.effective(n.id);
      if (e.transferFrom) rows.push([n.id, e.transferFrom.id, e.transferFrom.via]);
    });
    if (!rows.length) {
      tr.appendChild(el("p", "small muted",
        "Aucune avance par analogie pour l'instant : elle apparaîtra dès qu'une notion "
        + "ayant un analogue sera acquise."));
    } else {
      var tt = el("table", "data");
      var tb = el("tbody");
      rows.forEach(function (r) {
        var tr2 = el("tr");
        var a = el("td"); a.appendChild(link(r[0])); tr2.appendChild(a);
        var b = el("td"); b.appendChild(link(r[1])); tr2.appendChild(b);
        tr2.appendChild(el("td", "muted", (D.labels || {})[r[2]] || r[2] || ""));
        tb.appendChild(tr2);
      });
      tt.innerHTML = "<thead><tr><th>Notion</th><th>Avance venue de</th><th>Par le motif</th></tr></thead>";
      tt.appendChild(tb);
      tr.appendChild(tt);
    }

    var q = document.getElementById("queue");
    q.innerHTML = "";
    var list = P.queue().slice(0, 12);
    if (!list.length) { q.appendChild(el("p", "small muted", "Rien à revoir pour le moment.")); }
    else {
      var ul = el("ul", "grid");
      list.forEach(function (id) {
        var li = el("li");
        var a = el("a", "item");
        a.href = D.base + "n/" + id + ".html";
        var nm = el("span", "nm", (D.names || {})[id] || id);
        a.appendChild(nm);
        var ds = el("span", "ds");
        ds.setAttribute("data-mastery", id);
        a.appendChild(ds);
        li.appendChild(a);
        ul.appendChild(li);
      });
      q.appendChild(ul);
    }
    P.paintMeters();
  }

  document.addEventListener("DOMContentLoaded", function () {
    render();
    var io = document.getElementById("io");
    document.getElementById("exp").addEventListener("click", function () {
      io.style.display = "block"; io.value = P.exportJson(); io.select();
    });
    document.getElementById("imp").addEventListener("click", function () {
      if (io.style.display === "none" || !io.value) {
        io.style.display = "block"; io.value = ""; io.placeholder = "Collez ici un export, puis cliquez de nouveau sur Importer.";
        io.focus(); return;
      }
      try { var n = P.importJson(io.value); render();
        alert(n + (n > 1 ? " événements ajoutés." : " événement ajouté.")); }
      catch (e) { alert("Export illisible."); }
    });
    document.getElementById("raz").addEventListener("click", function () {
      if (confirm("Effacer toute votre progression sur cet appareil ?")) { P.reset(); render(); }
    });
  });
})();
"""

    def manifest(self) -> str:
        return json.dumps({
            "name": "NCKL — bibliothèque de notions",
            "short_name": "NCKL",
            "start_url": "./index.html",
            "display": "standalone",
            "background_color": "#ffffff",
            "theme_color": "#257de0",
            "lang": "fr",
            "description": "Les notions fondamentales, écrites une fois et toujours "
                           "représentées de la même façon.",
        }, ensure_ascii=False, indent=1)

    # ------------------------------------------------------------ construction
    def build(self) -> dict:
        if self.out.exists():
            shutil.rmtree(self.out)
        self.out.mkdir(parents=True)

        for name in ("nckl.css", "nckl.js", "progress.js", "quiz.js"):
            shutil.copyfile(ASSETS / name, self.out / name)
        # Le service worker reçoit le numéro du paquet et la liste des fichiers à
        # garder : une nouvelle version du corpus remplace proprement l'ancienne.
        core = ["./", "./index.html", "./nckl.css", "./nckl.js", "./progress.js",
                "./quiz.js", "./data.js", "./exercices.js", "./comment-lire.html",
                "./motifs.html", "./parcours.html", "./exercices.html", "./progression.html",
                "./progression-ui.js", "./automates.html", "./manifest.webmanifest"]
        head = (f"self.NCKL_PACK_VERSION = {json.dumps(self.pack_version)};" + "\n"
                + f"self.NCKL_CORE_FILES = {json.dumps(core, ensure_ascii=False)};" + "\n")
        self.write("sw.js", head + (ASSETS / "sw.js").read_text(encoding="utf-8"))
        self.write("data.js", self.data_js())
        self.write("exercices.js", self.exercises_js())
        self.write("progression-ui.js", self.progress_ui_js())
        self.write("manifest.webmanifest", self.manifest())

        self.write("index.html", self.index_page())
        self.write("cours.html", self.courses_index())
        self.write("cours-ui.js", self.courses_ui_js())
        for cid, c in self.m.courses.items():
            self.write(f"c/{cid}.html", self.course_page(c))
        self.write("comment-lire.html", self.howto_page())
        self.write("motifs.html", self.patterns_index())
        self.write("automates.html", self.machines_index())
        self.write("parcours.html", self.path_page())
        self.write("exercices.html", self.exercises_page())
        self.write("progression.html", self.progress_page())

        for did in self.m.domains:
            self.write(f"d/{did}.html", self.domain_page(did))
        for fid in self.m.families:
            self.write(f"f/{fid}.html", self.family_page(fid))
        for eid in self.m.entities:
            self.write(f"n/{eid}.html", self.notion_page(eid))
        for pid in self.m.patterns:
            self.write(f"m/{pid}.html", self.pattern_page(pid))
        for mc in self.m.machines:
            self.write(f"a/{mc.id}.html", self.machine_page(mc))

        pages = sum(1 for _ in self.out.rglob("*.html"))
        return {"pages": pages, "exercices": len(self.exercises),
                "notions": len(self.m.entities), "dossier": str(self.out)}


def build_site(m: Model, out, pack_version: str = "0") -> dict:
    return Site(m, Path(out), pack_version).build()

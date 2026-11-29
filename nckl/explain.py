"""Gabarit d'explication normalisé : les mêmes rubriques, dans le même ordre.

Deux notions de la même nature se lisent dans le même ordre, avec les mêmes
intitulés. C'est la moitié textuelle de ce que le lot 1 appelle « méthode
d'explication normalisée » ; la moitié visuelle est dans `render.py`.

Aucun texte n'est inventé : chaque rubrique est remplie depuis le graphe ou
depuis les champs déclarés. Une rubrique vide le dit, et dit ce qui manque —
c'est ainsi qu'on voit les trous du corpus.
"""
from __future__ import annotations

from collections import defaultdict

from .model import Model
from .render import Neighbourhood

LEVELS_FR = {
    "introductory": "introductif",
    "intermediate": "intermédiaire",
    "advanced": "avancé",
}
STATUS_FR = {
    "stub": "ébauche",
    "proposed": "proposée, en attente de relecture",
    "validated": "validée",
    "deprecated": "dépréciée",
}
NATURE_FR = {
    "entity": "entité",
    "identifier": "identifiant",
    "datum": "donnée structurée",
    "rule": "règle",
    "operation": "opération",
    "state": "état et mémoire",
    "quantity": "grandeur",
    "event": "événement",
    "role": "rôle",
    "composition": "assemblage",
}

# Rubriques propres à chaque nature : (intitulé, relations sortantes, relations entrantes).
# L'ordre de cette table EST l'ordre de lecture ; il ne doit pas varier d'une
# notion à l'autre, c'est tout l'intérêt.
BY_NATURE: dict[str, list[tuple]] = {
    "identifier": [
        ("Ce qu'il désigne", ["designates"], []),
        ("Où il apparaît", [], ["carries", "has_key", "has_value"]),
    ],
    "entity": [
        ("Comment on la désigne", [], ["designates"]),
        ("Rôles qu'elle peut occuper", ["occupies"], []),
        ("Ce qu'elle utilise", ["uses"], []),
        ("Ses parties", [], ["part_of"]),
    ],
    "datum": [
        ("Ses champs", [], ["part_of"]),
        ("Ce qu'elle porte", ["carries"], []),
        ("Qui la produit", [], ["produces"]),
        ("Qui l'encapsule", [], ["encapsulates"]),
        ("Ce dont elle fait partie", ["part_of"], []),
    ],
    "rule": [
        ("Ce qu'elle encapsule", ["encapsulates"], []),
        ("Ce qu'elle produit", ["produces"], []),
        ("Mécanismes qu'elle met en œuvre", ["implements"], []),
        ("Ce qu'elle utilise", ["uses"], []),
        ("États qu'elle consulte ou met à jour", ["consults", "updates"], []),
    ],
    "operation": [
        ("Ce qu'elle transforme", ["transforms"], []),
        ("Structures consultées", ["consults"], []),
        ("Structures mises à jour", ["updates"], []),
        ("Ce qu'elle produit", ["produces"], []),
        ("Ce qui la déclenche", [], ["triggers"]),
        ("Règles qui la mettent en œuvre", [], ["implements"]),
    ],
    "state": [
        ("Sa clé", ["has_key"], []),
        ("Sa valeur", ["has_value"], []),
        ("Qui l'écrit", [], ["updates"]),
        ("Qui la lit", [], ["consults"]),
    ],
    "quantity": [
        ("Ce qu'elle qualifie", ["qualifies"], []),
        ("Comment on la mesure", ["measured_by"], []),
    ],
    "event": [
        ("Ce qu'il déclenche", ["triggers"], []),
        ("Ce qu'il provoque", ["causes"], []),
        ("Ce qui le provoque", [], ["causes"]),
    ],
    "role": [
        ("Qui peut le tenir", [], ["occupies"]),
    ],
    "composition": [
        ("Ses parties", [], ["part_of"]),
    ],
}

# Ce qu'on conseille d'écrire quand une rubrique est vide. Le message doit dire
# quoi faire, pas seulement constater le vide.
MISSING = {
    "Ce qu'il désigne": "déclarer « designates -> <entité> » : un identifiant qui ne désigne "
                        "rien n'a pas d'identité vérifiable",
    "Ses champs": "déclarer les champs comme des notions de grain « field » reliées par "
                  "« part_of » : c'est ce qui permet de réutiliser un champ d'un protocole à l'autre",
    "Sa clé": "déclarer « has_key -> <identifiant> »",
    "Sa valeur": "déclarer « has_value -> <notion> »",
    "Ce qu'elle encapsule": "déclarer « encapsulates -> <unité de données> »",
    "Ce qu'elle produit": "déclarer « produces -> <unité de données> »",
    "Comment on la mesure": "déclarer « measured_by -> <opération> »",
}


def _run(text: str, refs: list | None = None) -> dict:
    return {"text": text, "refs": refs or []}


class Explainer:
    def __init__(self, m: Model, nb: Neighbourhood | None = None):
        self.m = m
        self.nb = nb or Neighbourhood(m)
        self.prereq_before = defaultdict(list)
        self.prereq_after = defaultdict(list)
        for p in m.prereqs:
            self.prereq_before[p.after].append((p.before, p.why, p.strength))
            self.prereq_after[p.before].append((p.after, p.why, p.strength))
        self.homonyms = defaultdict(list)
        for h in m.homonyms:
            for i in h.ids:
                self.homonyms[i] += [(x, h.hint) for x in h.ids if x != i]
        self.aligns = defaultdict(list)
        for a in m.aligns:
            self.aligns[a.left].append((a.kind, a.right, a.via, a.why))
            inv = {"equivalent": "equivalent", "analogous": "analogous",
                   "specializes": "specialized_by", "uses": "used_by"}[a.kind]
            self.aligns[a.right].append((inv, a.left, a.via, a.why))

    # ---------------------------------------------------------------- rubriques
    def identity_question(self, eid: str) -> str | None:
        e = self.m.entities[eid]
        fam = self.m.families.get(e.family) if e.family else None
        return fam.question if fam else None

    def header(self, eid: str) -> dict:
        e = self.m.entities[eid]
        fam = self.m.families.get(e.family) if e.family else None
        nat = e.nature or e.kind
        bits = []
        if fam:
            bits.append(f"{fam.label} ({NATURE_FR.get(nat, nat)})")
        else:
            bits.append(NATURE_FR.get(nat, nat))
        if e.level:
            bits.append(f"niveau {LEVELS_FR.get(e.level, e.level)}")
        bits.append(STATUS_FR.get(e.status, e.status))
        return {
            "id": eid,
            "name": e.name or eid,
            "aliases": list(e.aliases),
            "domain": e.domain,
            "domain_label": (self.m.domains[e.domain].label
                             if e.domain in self.m.domains else e.domain),
            "family": e.family,
            "family_label": fam.label if fam else None,
            "nature": nat,
            "nature_label": NATURE_FR.get(nat, nat),
            "level": e.level,
            "status": e.status,
            "version": e.version,
            "abstract": e.abstract,
            "tags": list(e.tags),
            "subtitle": " · ".join(bits),
            "question": self.identity_question(eid),
        }

    def _links_block(self, eid: str, title: str, outs: list, ins: list) -> dict:
        items = []
        for rel in outs:
            for t in self.nb.o(eid, rel):
                items.append(_run(self.nb.name(t), [t]))
        for rel in ins:
            for t in self.nb.i(eid, rel):
                items.append(_run(self.nb.name(t), [t]))
        seen, uniq = set(), []
        for it in items:
            k = tuple(it["refs"])
            if k not in seen:
                seen.add(k)
                uniq.append(it)
        return {"title": title, "items": uniq,
                "missing": MISSING.get(title) if not uniq else None}

    def attributes(self, eid: str) -> dict:
        e = self.m.entities[eid]
        fam = self.m.families.get(e.family) if e.family else None
        items = []
        for name, (val, _) in sorted(e.attrs.items()):
            shown = ", ".join(str(x) for x in val) if isinstance(val, list) else str(val)
            items.append(_run(f"{name} : {shown}"))
        missing = None
        if fam and fam.attrs:
            absent = [a for a in fam.attrs if a not in e.attrs]
            if absent:
                missing = "non renseigné : " + ", ".join(sorted(absent))
        return {"title": "Caractéristiques", "items": items, "missing": missing}

    def prerequisites(self, eid: str) -> dict:
        items = []
        for before, why, strength in sorted(self.prereq_before[eid]):
            txt = self.nb.name(before)
            if strength == "recommended":
                txt += " (conseillé)"
            if why:
                txt += f" — {why}"
            items.append(_run(txt, [before]))
        return {"title": "À savoir d'abord", "items": items,
                "missing": "aucun prérequis déclaré" if not items else None}

    def opens_onto(self, eid: str) -> dict:
        items = [_run(self.nb.name(a), [a]) for a, _, _ in sorted(self.prereq_after[eid])]
        return {"title": "Ce que cela ouvre", "items": items, "missing": None}

    def confusions(self, eid: str) -> dict:
        items = []
        for other, hint in self.homonyms[eid]:
            label = self.nb.name(other)
            if hint:
                label += f" — toutes deux appelées « {hint} »"
            items.append(_run(label, [other]))
        e = self.m.entities[eid]
        return {"title": "Ne pas confondre", "items": items,
                "missing": None,
                "note": ("Cette notion partage un libellé avec d'autres : vérifiez toujours "
                         "de laquelle on parle." if items and e.aliases else None)}

    def transfers(self, eid: str) -> dict:
        """Les analogies : la promesse du projet, donc une rubrique à part entière."""
        items = []
        for kind, other, via, why in self.aligns[eid]:
            oe = self.m.entities.get(other)
            dom = (self.m.domains[oe.domain].label
                   if oe and oe.domain in self.m.domains else (oe.domain if oe else ""))
            verb = {
                "analogous": "même mécanisme que",
                "equivalent": "équivalent à",
                "specializes": "cas particulier de",
                "specialized_by": "se spécialise en",
                "uses": "utilise",
                "used_by": "utilisée par",
            }[kind]
            txt = f"{verb} {self.nb.name(other)} ({dom})"
            if via and via in self.m.patterns:
                txt += f", par le motif « {self.m.patterns[via].label} »"
            if why:
                txt += f" — {why}"
            items.append(_run(txt, [other]))
        return {"title": "Le même mécanisme ailleurs", "items": items,
                "missing": ("aucune analogie déclarée : c'est une occasion de transfert "
                            "qui n'est pas encore écrite" if not items else None)}

    def sources(self, eid: str) -> dict:
        e = self.m.entities[eid]
        items = []
        for ref in e.sources:
            s = self.m.sources.get(ref.id)
            if s is None:
                continue
            txt = s.ref or s.id
            if s.title:
                txt += f" — {s.title}"
            if ref.locator:
                txt += f" ({ref.locator})"
            items.append(_run(txt))
        missing = None
        if not items:
            missing = "aucune source : la notion ne peut pas être validée en l'état"
        elif all((self.m.sources[r.id].type or "") == "internal"
                 for r in e.sources if r.id in self.m.sources):
            missing = "source interne seulement : à rattacher à une référence avant validation"
        return {"title": "Sources", "items": items, "missing": missing}

    # ---------------------------------------------------------------- assemblage
    def explain(self, eid: str) -> dict:
        e = self.m.entities[eid]
        nat = e.nature or e.kind
        # Les rubriques de la nature définissent l'ordre de lecture : elles restent
        # TOUJOURS affichées, même vides. Les masquer casserait la normalisation,
        # et l'auteur du corpus ne verrait plus ses trous.
        blocks = []
        for t, o, i in BY_NATURE.get(nat, []):
            b = self._links_block(eid, t, o, i)
            b["always"] = True
            if not b["items"] and not b["missing"]:
                b["missing"] = "non déclaré"
            blocks.append(b)
        blocks.append(self.attributes(eid))
        for b in (self.prerequisites(eid), self.transfers(eid), self.sources(eid)):
            b["always"] = True  # la méthode d'explication les comporte toujours
            blocks.append(b)
        blocks += [self.opens_onto(eid), self.confusions(eid)]
        head = self.header(eid)
        head["definition"] = e.definition
        head["definition_missing"] = (
            None if e.definition else
            "définition absente : obligatoire pour passer la notion en « validated » (règle R12)")
        return {"head": head,
                "blocks": [b for b in blocks
                           if b.get("always") or b["items"] or b.get("missing") or b.get("note")]}

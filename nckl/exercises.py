"""Exercices engendrés depuis le graphe typé (lot 3).

Aucune question n'est rédigée à la main : chaque exercice naît d'une structure
déjà déclarée — une relation, une transition d'automate, une occurrence de
motif, un alignement, un homonyme, un prérequis. Ajouter une notion correcte au
corpus ajoute donc des exercices, sans rien écrire de plus.

Chaque exercice porte les notions qu'il met en jeu (`notions`) : c'est ce qui
permet au modèle de l'apprenant de mesurer quelque chose, et au transfert de
s'appuyer sur les alignements.

La génération est déterministe : même corpus, même liste, dans le même ordre.
Sans cela le fichier produit changerait à chaque construction et le dépôt
serait illisible.
"""
from __future__ import annotations

import hashlib
from collections import defaultdict

from .explain import NATURE_FR
from .model import Model
from .render import Neighbourhood

MAX_CHOICES = 4


def _rank(seed: str, items: list) -> list:
    """Mélange déterministe : dépend du corpus, jamais de l'exécution."""
    return sorted(items, key=lambda x: hashlib.sha256(f"{seed}|{x}".encode()).hexdigest())


def _eid(*parts) -> str:
    return "x" + hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:12]


class Generator:
    def __init__(self, m: Model, nb: Neighbourhood | None = None):
        self.m = m
        self.nb = nb or Neighbourhood(m)
        self.by_nature = defaultdict(list)
        for eid, e in m.entities.items():
            if not e.broken and not e.abstract and e.status != "stub":
                self.by_nature[e.nature].append(eid)
        self.by_family = defaultdict(list)
        for eid, e in m.entities.items():
            if e.family and e.status != "stub":
                self.by_family[e.family].append(eid)

    # ------------------------------------------------------------ outillage
    def name(self, eid: str) -> str:
        return self.nb.name(eid)

    def distractors(self, correct: str, pool: list, n: int, seed: str, exclude=()) -> list:
        bad = {correct, *exclude}
        pool = [p for p in pool if p not in bad]
        return _rank(seed, pool)[: n]

    def mcq(self, kind, prompt, correct, pool, notions, why="", seed="", hint="", exclude=()):
        """Question à choix unique. Rend None s'il n'y a pas de quoi tromper."""
        others = self.distractors(correct, pool, MAX_CHOICES - 1, seed or prompt, exclude)
        if len(others) < 2:
            return None  # deux leurres au minimum, sinon la question est offerte
        options = _rank("opt|" + (seed or prompt), [correct] + others)
        qid = _eid(kind, prompt, correct)
        return {
            "id": qid,
            "kind": kind,
            "prompt": prompt,
            "hint": hint,
            "choices": self.labelled(options, correct),
            "answer": correct,
            "why": why,
            "notions": sorted(set(notions)),
        }

    def labelled(self, options: list, correct: str) -> list:
        """Étiquette les choix, en levant les homonymes entre domaines.

        « Résolution de nom » existe en réseau et en programmation : deux choix
        portant le même texte rendent la question insoluble, même pour qui sait
        la réponse. Quand un libellé revient, chacun reçoit son domaine.
        """
        names = [self.name(o) if o in self.m.entities else str(o) for o in options]
        doubles = {n for n in names if names.count(n) > 1}
        out = []
        for o, n in zip(options, names):
            if n in doubles and o in self.m.entities:
                dom = self.m.entities[o].domain
                label = self.m.domains[dom].label if dom in self.m.domains else dom
                n = f"{n} ({label})"
            out.append({"text": n, "value": o, "correct": o == correct})
        return out

    # ------------------------------------------------------------ par nature
    def g_nature(self):
        """Reconnaître la nature d'une notion : l'exercice le plus transférable."""
        out = []
        natures = list(self.m.natures)
        for eid, e in sorted(self.m.entities.items()):
            if e.status == "stub" or e.kind == "composition" or not e.nature:
                continue
            fam = self.m.families.get(e.family)
            pool = [n for n in natures]
            others = self.distractors(e.nature, pool, MAX_CHOICES - 1, "nat|" + eid)
            if len(others) < 2:
                continue
            options = _rank("natopt|" + eid, [e.nature] + others)
            out.append({
                "id": _eid("nature", eid),
                "kind": "nature",
                "prompt": f"De quelle nature est « {self.name(eid)} » ?",
                "hint": fam.question if fam else "",
                "choices": [{"text": NATURE_FR.get(o, o), "value": o, "correct": o == e.nature}
                            for o in options],
                "answer": e.nature,
                "why": (f"« {self.name(eid)} » appartient à la famille « {fam.label} », "
                        f"qui spécialise la nature {NATURE_FR.get(e.nature, e.nature)}."
                        if fam else ""),
                "notions": [eid],
            })
        return out

    # ------------------------------------------------------------ par relation
    REL_Q = {
        "designates": ("Que désigne « {a} » ?", "Un identifiant désigne toujours quelque chose."),
        "has_key": ("Quelle est la clé de « {a} » ?", "Une structure se lit par sa clé."),
        "has_value": ("Que trouve-t-on comme valeur dans « {a} » ?", ""),
        "encapsulates": ("Qu'encapsule « {a} » ?", ""),
        "produces": ("Que produit « {a} » ?", ""),
        "consults": ("Quelle structure « {a} » consulte-t-elle ?", ""),
        "updates": ("Quelle structure « {a} » met-elle à jour ?", ""),
        "implements": ("Quel mécanisme « {a} » met-elle en œuvre ?", ""),
        "carries": ("Que porte le champ « {a} » ?", ""),
        "occupies": ("Quel rôle « {a} » peut-elle occuper ?", ""),
        "qualifies": ("Que qualifie « {a} » ?", ""),
        "triggers": ("Que déclenche « {a} » ?", ""),
    }

    def g_relations(self):
        out = []
        for l in sorted(self.m.links, key=lambda l: (l.src, l.rel, l.dst)):
            if l.rel not in self.REL_Q:
                continue
            src, dst = self.m.entities.get(l.src), self.m.entities.get(l.dst)
            if not src or not dst or src.status == "stub" or dst.status == "stub":
                continue
            # Les leurres sont de la même nature que la bonne réponse : sinon la
            # question se résout par élimination sans rien savoir du réseau.
            pool = self.by_nature.get(dst.nature, [])
            tmpl, hint = self.REL_Q[l.rel]
            rel_label = self.m.relations[l.rel].label if l.rel in self.m.relations else l.rel
            q = self.mcq(
                "relation", tmpl.format(a=self.name(l.src)), l.dst, pool, [l.src, l.dst],
                why=f"Le corpus déclare « {self.name(l.src)} {rel_label} {self.name(l.dst)} ».",
                seed=f"rel|{l.src}|{l.rel}|{l.dst}", hint=hint)
            if q:
                out.append(q)
        return out

    # ------------------------------------------------------------ automates
    def g_machines(self):
        out = []
        for mc in self.m.machines:
            states = sorted({t["src"] for t in mc.transitions} | {t["dst"] for t in mc.transitions})
            by_src = defaultdict(list)
            for t in mc.transitions:
                by_src[t["src"]].append(t)
            for t in sorted(mc.transitions, key=lambda t: (t["src"], t["event"], t["dst"])):
                if len(by_src[t["src"]]) and len(states) >= 4:
                    others = self.distractors(t["dst"], states, MAX_CHOICES - 1,
                                              f"mc|{mc.id}|{t['src']}|{t['event']}")
                    if len(others) < 2:
                        continue
                    options = _rank(f"mcopt|{mc.id}|{t['src']}|{t['event']}", [t["dst"]] + others)
                    guard = f" (garde : {t['guard']})" if t["guard"] else ""
                    out.append({
                        "id": _eid("machine", mc.id, t["src"], t["event"], t["dst"]),
                        "kind": "automate",
                        "prompt": (f"{self.name(mc.entity)} est dans l'état {t['src']}. "
                                   f"Survient « {self.name(t['event'])} »{guard}. "
                                   f"Dans quel état passe-t-elle ?"),
                        "hint": "Suivez la transition, pas votre souvenir du cours.",
                        "choices": [{"text": o, "value": o, "correct": o == t["dst"]}
                                    for o in options],
                        "answer": t["dst"],
                        "why": (f"{t['src']} --{self.name(t['event'])}--> {t['dst']}"
                                + (f", action : {t['action']}" if t["action"] else "")),
                        "notions": [mc.entity, t["event"]],
                    })
            # « Cet événement fait-il changer d'état ? », en oui ET en non.
            # Les deux formulations sont de même longueur, et les deux réponses
            # arrivent : sinon la question se réussit sans rien savoir, en
            # répondant toujours pareil ou en prenant le choix le plus détaillé.
            declared = {(t["src"], t["event"]) for t in mc.transitions}
            events = sorted({t["event"] for t in mc.transitions})
            for st in states:
                for answer, pool in (("non", [x for x in events if (st, x) not in declared]),
                                     ("oui", [x for x in events if (st, x) in declared])):
                    if not pool:
                        continue
                    ev = _rank(f"vf|{answer}|{mc.id}|{st}", pool)[0]
                    oui = {"text": "Oui, une transition est déclarée", "value": "oui",
                           "correct": answer == "oui"}
                    non = {"text": "Non, aucune transition n'est déclarée", "value": "non",
                           "correct": answer == "non"}
                    why = (f"{st} --{self.name(ev)}--> "
                           + (next(t["dst"] for t in mc.transitions
                                   if t["src"] == st and t["event"] == ev) if answer == "oui"
                              else "rien : un événement sans transition depuis l'état courant "
                                   "est ignoré, l'automate reste où il est."))
                    out.append({
                        "id": _eid("machine-vf", mc.id, st, ev, answer),
                        "kind": "automate",
                        "prompt": (f"{self.name(mc.entity)} est dans l'état {st}. "
                                   f"L'événement « {self.name(ev)} » la fait-il changer d'état ?"),
                        "hint": "",
                        "choices": [oui, non],
                        "answer": answer,
                        "why": why,
                        "notions": [mc.entity, ev],
                    })
        return out

    # ------------------------------------------------------------ motifs
    def g_patterns(self):
        """Occurrence à trou : l'exercice qui entraîne le transfert, identique d'un domaine à l'autre."""
        out = []
        for o in sorted(getattr(self.m, "occurs_valid", []), key=lambda o: (o.pattern, str(o.bindings))):
            p = self.m.patterns[o.pattern]
            for hole, eid in sorted(o.bindings.items()):
                known = [f"{v} = « {self.name(x)} »" for v, x in sorted(o.bindings.items()) if v != hole]
                if not known:
                    continue
                pool = self.by_nature.get(self.nb.nature(eid), [])
                edges = "; ".join(f"{a} {self.m.relations[r].label} {b}" for a, r, b, _ in p.edges)
                q = self.mcq(
                    "motif",
                    (f"Motif « {p.label} » : {', '.join(known)}. Que vaut {hole} ?"),
                    eid, pool, list(o.bindings.values()),
                    why=f"Le motif impose : {edges}.",
                    seed=f"pat|{o.pattern}|{hole}|{sorted(o.bindings.items())}",
                    hint=f"{hole} doit être de nature {NATURE_FR.get(p.vars[hole], p.vars[hole])}.",
                    exclude=[x for v, x in o.bindings.items() if v != hole])
                if q:
                    out.append(q)
        return out

    # ------------------------------------------------------------ analogies
    def g_analogies(self):
        """Le transfert, interrogé directement : la même place dans le même motif, ailleurs."""
        out = []
        for a in sorted(self.m.aligns, key=lambda a: (a.left, a.kind, a.right)):
            if a.kind != "analogous" or a.via not in self.m.patterns:
                continue
            for src, dst in ((a.left, a.right), (a.right, a.left)):
                de = self.m.entities.get(dst)
                se = self.m.entities.get(src)
                if not de or not se:
                    continue
                dom = (self.m.domains[de.domain].label
                       if de.domain in self.m.domains else de.domain)
                # Les leurres restent dans le domaine que l'énoncé nomme : une notion
                # d'un autre domaine serait écartée sans rien savoir du mécanisme.
                same = [x for x in self.by_nature.get(de.nature, [])
                        if x.startswith(de.domain + ".")]
                if len(same) < 3:
                    same = [x for x, e2 in self.m.entities.items()
                            if e2.domain == de.domain and e2.status != "stub" and not e2.abstract]
                q = self.mcq(
                    "analogie",
                    (f"« {self.name(src)} » joue un rôle. Quelle notion de « {dom} » "
                     f"joue le même, par le motif « {self.m.patterns[a.via].label} » ?"),
                    dst, same, [src, dst],
                    why=(a.why or "") + (" " if a.why else "") +
                        f"Les deux remplissent la même variable du motif « {self.m.patterns[a.via].label} ».",
                    seed=f"ana|{src}|{dst}",
                    hint="Cherchez la même place dans le motif, pas le même mot.",
                    exclude=[src])
                if q:
                    out.append(q)
        return out

    # ------------------------------------------------------------ homonymes
    def g_homonyms(self):
        out = []
        for h in self.m.homonyms:
            ids = [i for i in h.ids if i in self.m.entities]
            if len(ids) < 3:
                continue
            for target in sorted(ids):
                e = self.m.entities[target]
                fam = self.m.families.get(e.family)
                if not fam:
                    continue
                options = _rank(f"hom|{h.hint}|{target}", ids)
                out.append({
                    "id": _eid("homonym", h.hint or "", target),
                    "kind": "homonyme",
                    "prompt": (f"« {h.hint or 'ce mot'} » désigne plusieurs choses. "
                               f"Laquelle appartient à « {fam.label} » ?"),
                    "hint": "Le mot ne suffit pas : c'est la famille qui tranche.",
                    "choices": self.labelled(options, target),
                    "answer": target,
                    "why": (f"« {self.name(target)} » est de la famille « {fam.label} ». "
                            "Les autres portent le même libellé dans une autre famille."),
                    "notions": ids,
                })
        return out

    # ------------------------------------------------------------ champs
    def g_fields(self):
        out = []
        for eid, e in sorted(self.m.entities.items()):
            fields = self.nb.fields_of(eid)
            if len(fields) < 3:
                continue
            for f in fields:
                carried = self.nb.o(f, "carries")
                if not carried:
                    continue
                q = self.mcq(
                    "champ",
                    f"Dans « {self.name(eid)} », quel champ porte « {self.name(carried[0])} » ?",
                    f, fields, [eid, f, carried[0]],
                    why=f"Le champ « {self.name(f)} » porte « {self.name(carried[0])} ».",
                    seed=f"field|{eid}|{f}",
                    hint="Lisez l'unité de données de gauche à droite.",
                    exclude=[eid, carried[0]])
                if q:
                    out.append(q)
        return out

    # ------------------------------------------------------------ prérequis
    def g_prereqs(self):
        out = []
        pool = [e for e, x in self.m.entities.items() if x.status != "stub"]
        for p in sorted(self.m.prereqs, key=lambda p: (p.after, p.before)):
            if p.before not in self.m.entities or p.after not in self.m.entities:
                continue
            if self.m.entities[p.before].status == "stub":
                continue
            q = self.mcq(
                "prérequis",
                f"Que faut-il comprendre avant d'aborder « {self.name(p.after)} » ?",
                p.before, pool, [p.before, p.after],
                why=(p.why or f"Le corpus déclare « {self.name(p.before)} » comme prérequis."),
                seed=f"pre|{p.before}|{p.after}", exclude=[p.after])
            if q:
                out.append(q)
        return out

    # ------------------------------------------------------------ tout
    def all(self) -> list:
        out = []
        for fn in (self.g_nature, self.g_relations, self.g_fields, self.g_machines,
                   self.g_patterns, self.g_analogies, self.g_homonyms, self.g_prereqs):
            out += fn()
        seen, uniq = set(), []
        for q in out:
            if q["id"] in seen:
                continue
            seen.add(q["id"])
            uniq.append(q)
        uniq.sort(key=lambda q: (q["kind"], q["prompt"], q["id"]))
        return uniq


def build_exercises(m: Model, nb: Neighbourhood | None = None) -> list:
    return Generator(m, nb).all()


def stats(exos: list) -> dict:
    per_kind = defaultdict(int)
    per_notion = defaultdict(int)
    for q in exos:
        per_kind[q["kind"]] += 1
        for n in q["notions"]:
            per_notion[n] += 1
    return {"total": len(exos), "par_type": dict(sorted(per_kind.items())),
            "notions_couvertes": len(per_notion)}

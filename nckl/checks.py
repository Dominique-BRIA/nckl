"""Vérifications du compilateur : tout ce que SHACL ne sait pas (ou mal) exprimer."""
from __future__ import annotations

import difflib
import re
import unicodedata
from collections import defaultdict, deque

from .diag import Diags
from .model import ANY, COMPOSITION, Model

RESERVED_FAMILY_WORDS = {"security", "securite", "layer", "couche"}


def norm_label(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[\s\-_']+", " ", s.casefold()).strip()
    return s


def suggest(word: str, pool) -> str:
    near = difflib.get_close_matches(word, list(pool), n=1)
    return f" Vouliez-vous dire « {near[0]} » ?" if near else ""


def find_cycle(adj: dict) -> list | None:
    """Retourne un cycle (liste de nœuds, premier == dernier) ou None."""
    color: dict = {}
    for start in list(adj):
        if color.get(start):
            continue
        stack = [(start, iter(adj.get(start, ())))]
        path = [start]
        color[start] = 1
        while stack:
            node, it = stack[-1]
            for nxt in it:
                c = color.get(nxt, 0)
                if c == 0:
                    color[nxt] = 1
                    path.append(nxt)
                    stack.append((nxt, iter(adj.get(nxt, ()))))
                    break
                if c == 1:
                    i = path.index(nxt)
                    return path[i:] + [nxt]
            else:
                color[node] = 2
                path.pop()
                stack.pop()
    return None


def check_all(m: Model, diags: Diags) -> None:
    resolve_links(m, diags)
    check_families(m, diags)
    check_relation_defs(m, diags)
    check_sources(m, diags)
    check_attrs(m, diags)
    check_same_family(m, diags)
    check_acyclic(m, diags)
    check_prereqs(m, diags)
    check_patterns(m, diags)
    check_occurs(m, diags)
    check_aligns(m, diags)
    check_machines(m, diags)
    check_labels(m, diags)
    check_chain(m, diags)
    check_courses(m, diags)
    lints(m, diags)


# ------------------------------------------------------------------ résolution
def _unknown_entity(m, eid, file, line, ctx, diags, who=None):
    diags.err("E100", f"référence inconnue « {eid} » ({ctx})." + suggest(eid, m.entities),
              file, line, who)


def resolve_links(m: Model, diags: Diags) -> None:
    good = []
    for l in m.links:
        ok = True
        for end in (l.src, l.dst):
            if end not in m.entities:
                _unknown_entity(m, end, l.file, l.line, f"relation « {l.written_as or l.rel} »", diags,
                                l.src if l.src in m.entities else None)
                ok = False
                break
        if ok:
            good.append(l)
    m.links = good


def check_families(m: Model, diags: Diags) -> None:
    for f in m.families.values():
        local = f.id.split(".", 1)[-1]
        if local in RESERVED_FAMILY_WORDS:
            diags.err("R11.family",
                      f"« {local} » est une étiquette transversale, jamais une famille : "
                      "utiliser TAGS et le champ « tags ».", f.file, f.line, f.id)


def check_relation_defs(m: Model, diags: Diags) -> None:
    allowed = set(m.natures) | {ANY, COMPOSITION}
    for r in m.relations.values():
        if r.is_inverse:
            continue
        for side, lst in (("from", r.from_), ("to", r.to)):
            for n in lst:
                if n not in allowed:
                    diags.err("E212", f"nature inconnue « {n} » dans « {side} » de la relation « {r.id} »."
                              + suggest(n, allowed), r.file, r.line, r.id)


def check_sources(m: Model, diags: Diags) -> None:
    for e in m.entities.values():
        for s in e.sources:
            if s.id not in m.sources:
                diags.err("E100", f"source inconnue « {s.id} » (déclarer SOURCE)." + suggest(s.id, m.sources),
                          e.file, e.lines.get("source", e.line), e.id)


# ------------------------------------------------------------------ attributs (R4)
def check_attrs(m: Model, diags: Diags) -> None:
    rels = [r for r in m.relations.values() if not r.is_inverse]
    for e in m.entities.values():
        fam = m.families.get(e.family) if e.family else None
        if fam is None:
            continue
        for name, (val, ln) in e.attrs.items():
            if name in fam.attrs:
                if isinstance(val, dict) or not isinstance(val, (str, int, bool, list)):
                    diags.err("E208", f"valeur non supportée pour l'attribut « {name} ».", e.file, ln, e.id)
                    continue
                is_list_type = fam.attrs[name][0] == "list"
                if isinstance(val, list) and not is_list_type:
                    diags.err("R4.value", f"l'attribut « {name} » prend une valeur unique, pas une liste.",
                              e.file, ln, e.id)
                elif not isinstance(val, list) and is_list_type:
                    diags.err("R4.value", f"l'attribut « {name} » prend une liste entre crochets, "
                              f"par exemple [{val}].", e.file, ln, e.id)
                continue
            msg = f"« {name} » n'est pas un attribut de la famille « {fam.id} »"
            hint = ""
            cands = [x for x in m.entities.values()
                     if x.id.split(".", 1)[-1] == name and x.id != e.id]
            if cands:
                c = cands[0]
                ok_rels = [r.id for r in sorted(rels, key=lambda r: len(r.from_) + len(r.to))
                           if (ANY in r.from_ or e.nature in r.from_) and (ANY in r.to or c.nature in r.to)
                           and r.id not in ("is_a", "part_of")]
                if ok_rels:
                    hint = (f" Il existe une notion « {c.id} » : une valeur qui désigne une notion s'écrit "
                            f"comme une relation, par exemple « {ok_rels[0]} -> {c.id} ».")
                else:
                    hint = f" Il existe une notion « {c.id} » : il faut une relation, pas un attribut."
            else:
                hint = suggest(name, fam.attrs)
                if not hint and fam.attrs:
                    hint = " Attributs permis : " + ", ".join(fam.attrs) + "."
            diags.err("R4.unknown_attr", msg + "." + hint, e.file, ln, e.id)


# ------------------------------------------------------------------ relations (R3 hors SHACL, R5)
def check_same_family(m: Model, diags: Diags) -> None:
    for l in m.links:
        r = m.relations.get(l.rel)
        if not r or not r.same_family:
            continue
        a, b = m.entities[l.src], m.entities[l.dst]
        if a.broken or b.broken:
            continue
        if a.family != b.family:
            fa = a.family or "composition"
            fb = b.family or "composition"
            diags.err("R3.same_family",
                      f"« {l.rel} » relie deux notions de la même famille ; {a.id} est de « {fa} » et "
                      f"{b.id} de « {fb} ».", l.file, l.line, a.id)


def check_acyclic(m: Model, diags: Diags) -> None:
    for r in m.relations.values():
        if r.is_inverse or not r.acyclic:
            continue
        adj = defaultdict(list)
        line_of = {}
        for l in m.links:
            if l.rel == r.id:
                adj[l.src].append(l.dst)
                line_of[(l.src, l.dst)] = (l.file, l.line)
        cyc = find_cycle(adj)
        if cyc:
            f, ln = line_of.get((cyc[-2], cyc[-1]), ("?", 0))
            diags.err("R5.acyclic", f"cycle dans la relation « {r.id} » : " + " → ".join(cyc) + ".", f, ln, cyc[0])


def check_prereqs(m: Model, diags: Diags) -> None:
    adj = defaultdict(list)
    line_of = {}
    seen = {}
    for p in m.prereqs:
        bad = False
        for end in (p.before, p.after):
            if end not in m.entities:
                _unknown_entity(m, end, p.file, p.line, "PREREQ", diags)
                bad = True
        if bad:
            continue
        if p.before == p.after:
            diags.err("R5.self", f"« {p.before} » ne peut pas être son propre prérequis.", p.file, p.line, p.before)
            continue
        key = (p.before, p.after)
        if key in seen:
            diags.warn("W501", f"prérequis {p.before} -> {p.after} déjà déclaré ({seen[key]}).", p.file, p.line)
            continue
        seen[key] = f"{p.file}:{p.line}"
        adj[p.before].append(p.after)
        line_of[key] = (p.file, p.line)
    cyc = find_cycle(adj)
    if cyc:
        f, ln = line_of.get((cyc[-2], cyc[-1]), ("?", 0))
        diags.err("R5.cycle", "prérequis circulaires : " + " → ".join(cyc) + ".", f, ln, cyc[0])


# ------------------------------------------------------------------ motifs et alignements (R6)
def _sig_ok(r, na, nb):
    return (ANY in r.from_ or na in r.from_ or na == ANY) and (ANY in r.to or nb in r.to or nb == ANY)


def check_patterns(m: Model, diags: Diags) -> None:
    allowed = set(m.natures) | {ANY, COMPOSITION}
    m.broken_patterns = set()
    for p in m.patterns.values():
        bad = False
        for v, n in p.vars.items():
            if n not in allowed:
                bad = True
                diags.err("R6.pattern_nature", f"nature inconnue « {n} » pour la variable {v}." + suggest(n, allowed),
                          p.file, p.line, p.id)
        if bad:  # pas de cascade : le motif est inanalysable
            m.broken_patterns.add(p.id)
            continue
        norm = []
        for (a, rel, b, ln) in p.edges:
            r = m.relations.get(rel)
            if r is None:
                diags.err("E101", f"relation inconnue « {rel} »." + suggest(rel, m.relations), p.file, ln, p.id)
                continue
            if a not in p.vars or b not in p.vars:
                miss = a if a not in p.vars else b
                diags.err("R6.pattern_var", f"variable {miss} non déclarée dans « vars ».", p.file, ln, p.id)
                continue
            if r.is_inverse:
                a, b, rel = b, a, r.canon
            rr = m.relations[rel]
            if not _sig_ok(rr, p.vars[a], p.vars[b]):
                diags.err("R6.pattern_signature",
                          f"« {rel} » n'accepte pas {p.vars[a]} → {p.vars[b]} "
                          f"(source : {', '.join(rr.from_)} ; cible : {', '.join(rr.to)}).", p.file, ln, p.id)
                continue
            norm.append((a, rel, b, ln))
        p.edges = norm
        if len(norm) < 2:
            diags.err("R6.trivial", "un motif a au moins deux arêtes : avec une seule il s'applique à "
                      "n'importe quoi et ne permet aucune analogie utile.", p.file, p.line, p.id)
            continue
        # connexité
        und = defaultdict(set)
        for a, _, b, _ in norm:
            und[a].add(b)
            und[b].add(a)
        used = set(und)
        for v in p.vars:
            if v not in used:
                diags.warn("W601", f"variable {v} inutilisée dans les arêtes du motif.", p.file, p.line, p.id)
        if used:
            seen = {next(iter(used))}
            dq = deque(seen)
            while dq:
                x = dq.popleft()
                for y in und[x] - seen:
                    seen.add(y)
                    dq.append(y)
            if seen != used:
                diags.err("R6.pattern_disconnected", "le motif doit former un seul graphe connexe.",
                          p.file, p.line, p.id)


def check_occurs(m: Model, diags: Diags) -> None:
    valid = []
    seen_occ: dict = {}
    for o in m.occurs:
        p = m.patterns.get(o.pattern)
        if p is None:
            diags.err("E100", f"motif inconnu « {o.pattern} »." + suggest(o.pattern, m.patterns),
                      o.file, o.line)
            continue
        if o.pattern in getattr(m, "broken_patterns", ()):
            continue
        missing = [v for v in p.vars if v not in o.bindings]
        extra = [v for v in o.bindings if v not in p.vars]
        if missing or extra:
            diags.err("R6.occurs_vars",
                      f"les liaisons doivent couvrir exactement les variables du motif "
                      f"(manquantes : {missing or '-'} ; en trop : {extra or '-'}).", o.file, o.line, o.pattern)
            continue
        ok = True
        for v, eid in o.bindings.items():
            e = m.entities.get(eid)
            if e is None:
                _unknown_entity(m, eid, o.file, o.line, f"liaison {v}", diags, o.pattern)
                ok = False
                continue
            want = p.vars[v]
            if e.broken:
                ok = False
                continue
            if want != ANY and e.nature != want:
                diags.err("R6.occurs_nature",
                          f"{v} attend la nature « {want} » ; {eid} est de nature « {e.nature} ».",
                          o.file, o.line, o.pattern)
                ok = False
        if not ok:
            continue
        missing = []
        for (a, rel, b, _) in p.edges:
            src, dst = o.bindings[a], o.bindings[b]
            if not any(l.src == src and l.rel == rel and l.dst == dst for l in m.links):
                missing.append(f"{src} {rel} -> {dst}")
        if missing:
            diags.err("R6.occurs_edge",
                      "arête(s) du motif absente(s) de la base, à déclarer : " + " ; ".join(missing) + ".",
                      o.file, o.line, o.pattern)
            ok = False
        if ok:
            # La même occurrence déclarée deux fois dédouble tout ce qui en
            # découle : schémas, exercices, analogies. On la signale et on ne
            # la garde qu'une fois.
            key = (o.pattern, tuple(sorted(o.bindings.items())))
            if key in seen_occ:
                diags.warn("W604", f"occurrence déjà déclarée ({seen_occ[key]}).",
                           o.file, o.line, o.pattern)
                continue
            seen_occ[key] = f"{o.file}:{o.line}"
            valid.append(o)
    m.occurs_valid = valid


def check_aligns(m: Model, diags: Diags) -> None:
    spec_adj = defaultdict(list)
    spec_line = {}
    seen = set()
    for a in m.aligns:
        bad = False
        for end in (a.left, a.right):
            if end not in m.entities:
                _unknown_entity(m, end, a.file, a.line, "ALIGN", diags)
                bad = True
        if bad:
            continue
        if a.left == a.right:
            diags.err("R6.align_self", "un alignement relie deux notions distinctes.", a.file, a.line, a.left)
            continue
        key = (a.left, a.kind, a.right)
        if key in seen:
            diags.warn("W603", "alignement déjà déclaré.", a.file, a.line, a.left)
        seen.add(key)
        L, R = m.entities[a.left], m.entities[a.right]
        if a.kind == "analogous":
            if not a.via:
                diags.err("R6.analogous_pattern", "un alignement « analogous » exige « via <motif> ».",
                          a.file, a.line, a.left)
                continue
            if a.via not in m.patterns:
                diags.err("E100", f"motif inconnu « {a.via} »." + suggest(a.via, m.patterns),
                          a.file, a.line, a.left)
                continue
            p = m.patterns[a.via]
            occs = [o for o in getattr(m, "occurs_valid", []) if o.pattern == a.via]
            found = False
            for v in p.vars:
                lo = [o for o in occs if o.bindings.get(v) == a.left]
                ro = [o for o in occs if o.bindings.get(v) == a.right]
                if lo and ro:
                    found = True
                    break
            if not found:
                diags.err("R6.analogous_occurrence",
                          f"« {a.left} » et « {a.right} » doivent remplir la même variable du motif "
                          f"« {a.via} » dans deux occurrences déclarées (OCCURS).", a.file, a.line, a.left)
        elif a.kind == "equivalent":
            if L.nature != R.nature:
                diags.err("R6.equivalent_nature",
                          f"deux notions équivalentes ont la même nature ; {a.left} est « {L.nature} » et "
                          f"{a.right} « {R.nature} ».", a.file, a.line, a.left)
            else:
                diags.warn("W602", "si deux notions sont vraiment équivalentes, les fusionner en une notion "
                           "partagée vaut mieux qu'un alignement (la maîtrise y serait commune).",
                           a.file, a.line, a.left)
        elif a.kind == "specializes":
            if L.nature != R.nature:
                diags.err("R6.specializes_nature",
                          f"une spécialisation garde la nature ; {a.left} est « {L.nature} » et "
                          f"{a.right} « {R.nature} ».", a.file, a.line, a.left)
            spec_adj[a.left].append(a.right)
            spec_line[(a.left, a.right)] = (a.file, a.line)
    cyc = find_cycle(spec_adj)
    if cyc:
        f, ln = spec_line.get((cyc[-2], cyc[-1]), ("?", 0))
        diags.err("R5.acyclic", "cycle de spécialisations : " + " → ".join(cyc) + ".", f, ln, cyc[0])


# ------------------------------------------------------------------ automates (R7)
def check_machines(m: Model, diags: Diags) -> None:
    for mc in m.machines:
        if mc.entity not in m.entities:
            _unknown_entity(m, mc.entity, mc.file, mc.line, "MACHINE for", diags, mc.id)
            continue
        if not mc.transitions:
            diags.err("R7.empty", "un automate a au moins une transition.", mc.file, mc.line, mc.id)
            continue
        states = {mc.initial} if mc.initial else set()
        for t in mc.transitions:
            states |= {t["src"], t["dst"]}
        for f in mc.finals:
            if f not in states:
                diags.err("R7.final_unknown", f"état final « {f} » absent de l'automate.", mc.file, mc.line, mc.id)
        by_key = defaultdict(list)
        for t in mc.transitions:
            ev = m.entities.get(t["event"])
            if ev is None:
                _unknown_entity(m, t["event"], mc.file, t["line"], "événement de transition", diags, mc.id)
            elif ev.nature != "event":
                diags.err("R7.event_nature",
                          f"« {t['event']} » est de nature « {ev.nature} » : un événement de transition doit "
                          "être une notion de nature event.", mc.file, t["line"], mc.id)
            by_key[(t["src"], t["event"])].append(t)
        for (s, ev), ts in by_key.items():
            if len(ts) > 1:
                unguarded = [t for t in ts if not t["guard"]]
                lines = ", ".join(str(t["line"]) for t in ts)
                if unguarded:
                    diags.err("R7.nondeterministic",
                              f"depuis {s}, l'événement « {ev} » mène à plusieurs états sans garde "
                              f"disjointe (lignes {lines}).", mc.file, ts[-1]["line"], mc.id)
                else:
                    diags.warn("W701", f"depuis {s}, « {ev} » a plusieurs transitions gardées (lignes "
                               f"{lines}) : disjonction des gardes non vérifiable.", mc.file, ts[-1]["line"], mc.id)
        # accessibilité
        out = defaultdict(list)
        for t in mc.transitions:
            out[t["src"]].append(t["dst"])
        reach = set()
        if mc.initial:
            reach = {mc.initial}
            dq = deque([mc.initial])
            while dq:
                x = dq.popleft()
                for y in out[x]:
                    if y not in reach:
                        reach.add(y)
                        dq.append(y)
        for s in sorted(states - reach):
            diags.warn("W702", f"état « {s} » inaccessible depuis l'état initial.", mc.file, mc.line, mc.id)
        for s in sorted(states):
            if not out[s] and s not in mc.finals:
                diags.warn("W703", f"état « {s} » sans transition sortante et non final.", mc.file, mc.line, mc.id)


# ------------------------------------------------------------------ libellés et homonymes (R10)
def check_labels(m: Model, diags: Diags) -> None:
    per_domain = defaultdict(lambda: defaultdict(set))
    name_owner: dict = {}
    name_clash: set = set()
    for e in m.entities.values():
        if e.name is None:
            continue
        nn = norm_label(e.name)
        key = (e.domain, nn)
        if key in name_owner:
            prev = m.entities[name_owner[key]]
            diags.err("R10.name", f"le nom « {e.name} » est déjà celui de {prev.id} ; les noms canoniques sont "
                      "uniques par domaine.", e.file, e.lines.get("name", e.line), e.id)
            name_clash.add(key)
        else:
            name_owner[key] = e.id
        per_domain[e.domain][nn].add(e.id)
        for al in e.aliases:
            per_domain[e.domain][norm_label(al)].add(e.id)
    groups = [set(h.ids) for h in m.homonyms]
    for dom, labels in per_domain.items():
        for lab, ids in sorted(labels.items()):
            if len(ids) < 2 or (dom, lab) in name_clash:
                continue
            if any(ids <= g for g in groups):
                continue
            ordered = sorted(ids, key=lambda i: (m.entities[i].file, m.entities[i].line))
            last = m.entities[ordered[-1]]
            diags.err("R10.alias",
                      f"le libellé « {lab} » désigne plusieurs notions ({', '.join(ordered)}) ; "
                      f"déclarer HOMONYM [{', '.join(ordered)}] pour que la désambiguïsation soit explicite.",
                      last.file, last.lines.get("alias", last.line), last.id)
    for h in m.homonyms:
        bad = [i for i in h.ids if i not in m.entities]
        for i in bad:
            _unknown_entity(m, i, h.file, h.line, "HOMONYM", diags)
        ok = [i for i in h.ids if i in m.entities]
        if len(h.ids) < 2:
            diags.err("R10.homonym_size", "un groupe HOMONYM compte au moins deux notions.", h.file, h.line)
            continue
        if h.hint:
            nh = norm_label(h.hint)
            carriers = [i for i in ok if nh in {norm_label(m.entities[i].name or "")}
                        | {norm_label(a) for a in m.entities[i].aliases}]
            if len(carriers) < 2:
                diags.warn("W1001", f"le libellé « {h.hint} » n'est partagé que par {len(carriers)} notion(s) "
                           "du groupe.", h.file, h.line)
        else:
            shared = None
            for i in ok:
                labs = {norm_label(m.entities[i].name or "")} | {norm_label(a) for a in m.entities[i].aliases}
                shared = labs if shared is None else shared & labs
            if ok and not shared:
                diags.warn("W1002", "ce groupe HOMONYM ne partage aucun libellé.", h.file, h.line)


# ------------------------------------------------------------------ chaîne d'encapsulation (R13)
def _ancestors(m: Model, eid: str) -> set:
    out = {eid}
    stack = [eid]
    while stack:
        x = stack.pop()
        for l in m.links:
            if l.src == x and l.rel == "is_a" and l.dst not in out:
                out.add(l.dst)
                stack.append(l.dst)
    return out


def check_chain(m: Model, diags: Diags) -> None:
    for p in m.entities.values():
        enc = [l for l in m.links if l.src == p.id and l.rel == "encapsulates"]
        prod = [l for l in m.links if l.src == p.id and l.rel == "produces"]
        for u in enc:
            for v in prod:
                V = m.entities[v.dst]
                fields = [l.src for l in m.links if l.dst == V.id and l.rel == "part_of"
                          and m.entities[l.src].nature == "datum"]
                sup = _ancestors(m, u.dst)
                if not fields:
                    if V.status != "stub":
                        diags.warn("W1301", f"{p.id} encapsule {u.dst} et produit {V.id}, mais aucun champ de "
                                   f"{V.id} n'est déclaré : la chaîne n'est pas vérifiable.", v.file, v.line, p.id)
                    continue
                carried = {l.dst for l in m.links if l.src in fields and l.rel == "carries"}
                if not (carried & sup):
                    diags.err("R13.chain",
                              f"{p.id} encapsule {u.dst} et produit {V.id}, mais aucun champ de {V.id} ne porte "
                              f"{u.dst} (ni un de ses supertypes).", v.file, v.line, p.id)


# ------------------------------------------------------------------ avertissements
def lints(m: Model, diags: Diags) -> None:
    internal = {s.id for s in m.sources.values() if (s.type or "") == "internal"}
    for e in m.entities.values():
        if e.status == "stub":
            diags.info("I901", "notion en attente (stub) : à définir.", e.file, e.line, e.id)
        if any(s.id in internal for s in e.sources):
            diags.warn("W801", "source interne : à documenter avant validation.", e.file,
                       e.lines.get("source", e.line), e.id)


# ------------------------------------------------------------------ cours (R14)
def check_courses(m: Model, diags: Diags) -> None:
    """Un cours mobilise des notions ; R14 vérifie que son ordre tient debout.

    Le principe : l'ordre d'exposition appartient au cours, pas au graphe des
    prérequis. Mais une notion enseignée dont un prérequis essentiel n'est ni
    enseigné plus tôt, ni déclaré supposé connu, laisse l'apprenant devant un
    trou. C'est la seule contrainte, et elle est vérifiable.
    """
    essential = defaultdict(set)
    for p in m.prereqs:
        if p.strength == "essential" and p.before in m.entities and p.after in m.entities:
            essential[p.after].add(p.before)

    def closure(seed: set) -> set:
        """Supposer une notion connue, c'est supposer connus ses prérequis."""
        out, stack = set(seed), list(seed)
        while stack:
            x = stack.pop()
            for b in essential.get(x, ()):
                if b not in out:
                    out.add(b)
                    stack.append(b)
        return out

    for c in m.courses.values():
        # --- les notions citées existent-elles ?
        def known_notions(ids, line, what):
            good = []
            for i in ids:
                if i not in m.entities:
                    diags.err("E100", f"référence inconnue « {i} » ({what})."
                              + suggest(i, m.entities), c.file, line, c.id)
                else:
                    good.append(i)
            return good

        ligne_acquis = c.line_of.get("acquis_supposes", c.line)
        c.assumed = known_notions(c.assumed, ligne_acquis, "acquis supposés")
        for s in c.sessions:
            s.teaches = known_notions(s.teaches, s.line_of.get("enseigne", s.line),
                                      f"séance « {s.title} », enseigne")
            s.revisits = known_notions(s.revisits, s.line_of.get("revoit", s.line),
                                       f"séance « {s.title} », revoit")
            for sc in s.scenes:
                sc.mobilises = known_notions(
                    sc.mobilises, sc.line_of.get("mobilise", sc.line),
                    f"scène « {sc.title} », mobilise")

        if not c.sessions:
            diags.err("R14.empty", "un cours a au moins une séance.", c.file, c.line, c.id)
            continue
        if not c.objectives:
            diags.warn("W1401", "aucun objectif déclaré : on ne pourra pas dire ce que ce "
                       "cours promet.", c.file, c.line, c.id)

        assumed = closure(set(c.assumed))
        seen = set(assumed)
        first_taught: dict = {}

        for s in c.sessions:
            if not s.all_notions:
                diags.err("R14.session_empty",
                          f"la séance « {s.title} » ne met aucune notion en jeu : "
                          "déclarer « enseigne -> … » ou une scène qui mobilise.",
                          c.file, s.line, c.id)
            if s.minutes is not None and s.minutes <= 0:
                diags.err("R14.duration",
                          f"la séance « {s.title} » a une durée de {s.minutes} minutes.",
                          c.file, s.line, c.id)

            # --- ce que la séance expose pour la première fois
            ligne_e = s.line_of.get("enseigne", s.line)
            ligne_r = s.line_of.get("revoit", s.line)
            for n in s.teaches:
                if n in assumed:
                    diags.err("R14.assumed_taught",
                              f"« {m.entities[n].name or n} » est à la fois déclarée acquise "
                              f"et enseignée en séance {s.index} : il faut choisir.",
                              c.file, ligne_e, c.id)
                    continue
                if n in first_taught:
                    diags.warn("W1402",
                               f"« {m.entities[n].name or n} » est enseignée deux fois "
                               f"(séances {first_taught[n]} et {s.index}) ; pour une reprise, "
                               "utiliser « revoit ».", c.file, ligne_e, c.id)
                else:
                    first_taught[n] = s.index
                if m.entities[n].status == "stub":
                    diags.err("R14.stub",
                              f"« {n} » est une ébauche : il n'y a rien à enseigner.",
                              c.file, ligne_e, c.id)
                if (c.level == "introductory" and m.entities[n].level == "advanced"):
                    diags.warn("W1403",
                               f"cours de niveau introductif, mais « {m.entities[n].name or n} » "
                               "est de niveau avancé.", c.file, ligne_e, c.id)

            # --- une reprise porte sur quelque chose de déjà vu
            for n in s.revisits:
                if n not in seen:
                    diags.err("R14.revisit",
                              f"la séance {s.index} revoit « {m.entities[n].name or n} », "
                              "qui n'a pas encore été enseignée ni déclarée acquise.",
                              c.file, ligne_r, c.id)

            # --- une scène ne mobilise que ce qui est disponible à cet instant
            dispo = seen | set(s.teaches)
            for sc in s.scenes:
                if not sc.mobilises:
                    diags.err("R14.scene_empty",
                              f"la scène « {sc.title} » ne mobilise aucune notion.",
                              c.file, sc.line, c.id)
                for n in sc.mobilises:
                    if n not in dispo:
                        diags.err("R14.scene_order",
                                  f"la scène « {sc.title} » mobilise "
                                  f"« {m.entities[n].name or n} », qui n'est ni enseignée dans "
                                  "cette séance, ni vue avant, ni déclarée acquise.",
                                  c.file, sc.line_of.get("mobilise", sc.line), c.id)

            # --- le point central : les prérequis essentiels de ce qu'on enseigne
            for n in s.teaches:
                for need in sorted(essential.get(n, ())):
                    if need in seen or need in s.teaches:
                        continue
                    diags.err("R14.prereq",
                              f"séance {s.index} : « {m.entities[n].name or n} » demande "
                              f"« {m.entities[need].name or need} », qui n'est enseignée ni "
                              "avant ni dans cette séance. L'enseigner plus tôt, ou la "
                              "déclarer dans « acquis_supposes ».",
                              c.file, ligne_e, c.id)
            seen |= set(s.teaches)

        # --- une notion acquise jamais mobilisée ne sert à rien
        mobilised = set()
        for s in c.sessions:
            mobilised |= set(s.all_notions)
        for n in sorted(set(c.assumed) - mobilised):
            diags.warn("W1404",
                       f"« {m.entities[n].name or n} » est déclarée acquise mais le cours ne "
                       "la mobilise jamais : l'acquis est inutile.",
                       c.file, ligne_acquis, c.id)

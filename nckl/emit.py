"""Génération RDF (graphe scientifique + graphes annexes) à partir du modèle, avec table des lignes."""
from __future__ import annotations

from rdflib import BNode, Dataset, Graph, Literal, Namespace, URIRef
from rdflib.collection import Collection
from rdflib.namespace import DCTERMS, OWL, PROV, RDF, RDFS, SKOS, XSD

from .ast import SRef
from .model import COMPOSITION, Model

BASE = "https://dominique-bria.github.io/nckl/"  # espace de noms stable : ne plus changer
# Les identifiants ci-dessous sont des noms, pas des adresses à joindre : rien n'a besoin
# d'être publié pour que la compilation, SHACL et le paquet hors ligne fonctionnent.
# Changer BASE renomme toutes les notions et invalide les instantanés R9.
NCL = Namespace(BASE + "ns#")
NID = Namespace(BASE + "id/")
NNAT = Namespace(BASE + "nature/")
NFAM = Namespace(BASE + "family/")
NREL = Namespace(BASE + "rel/")
NATT = Namespace(BASE + "attr/")
NDOM = Namespace(BASE + "domain/")
NTAG = Namespace(BASE + "tag/")
NSTA = Namespace(BASE + "status/")
NLVL = Namespace(BASE + "level/")
NSRC = Namespace(BASE + "source/")
NPAT = Namespace(BASE + "pattern/")
NMAC = Namespace(BASE + "machine/")
G_SCI = URIRef(BASE + "graph/sci")
G_PED = URIRef(BASE + "graph/ped")
G_PAT = URIRef(BASE + "graph/pat")
G_ALI = URIRef(BASE + "graph/align")
G_DYN = URIRef(BASE + "graph/dyn")


def nature_class(n: str) -> URIRef:
    return NCL.Composition if n == COMPOSITION else NNAT[n]


class LineMap:
    def __init__(self):
        self.t: dict = {}
        self.sp: dict = {}
        self.s: dict = {}

    def add(self, s, p, o, file, line):
        self.t.setdefault((s, p, o), (file, line))
        self.sp.setdefault((s, p), (file, line))
        self.s.setdefault(s, (file, line))


def _add(g: Graph, lm: LineMap | None, s, p, o, file=None, line=None):
    g.add((s, p, o))
    if lm is not None and file is not None:
        lm.add(s, p, o, file, line)


def lit_of(v):
    if isinstance(v, bool):
        return Literal(v, datatype=XSD.boolean)
    if type(v) is int:
        return Literal(v, datatype=XSD.integer)
    return Literal(str(v), datatype=XSD.string)


def build_graphs(m: Model):
    """Retourne (sci, lm, dataset)."""
    sci = Graph()
    lm = LineMap()
    for pfx, ns in (("ncl", NCL), ("id", NID), ("nat", NNAT), ("fam", NFAM), ("rel", NREL), ("attr", NATT),
                    ("skos", SKOS), ("owl", OWL), ("prov", PROV), ("dct", DCTERMS)):
        sci.bind(pfx, ns)

    # --- schéma
    _add(sci, None, NCL.Entity, RDF.type, OWL.Class)
    _add(sci, None, NCL.Composition, RDF.type, OWL.Class)
    _add(sci, None, NCL.Composition, RDFS.subClassOf, NCL.Entity)
    nat_nodes = []
    for n, d in m.natures.items():
        _add(sci, lm, NNAT[n], RDF.type, OWL.Class, d.file, d.line)
        _add(sci, lm, NNAT[n], RDFS.label, Literal(d.label, lang="fr"), d.file, d.line)
        nat_nodes.append(NNAT[n])
    if len(nat_nodes) > 1:  # natures deux à deux disjointes (documentaire : aucun raisonneur n'est lancé)
        adc = BNode()
        _add(sci, None, adc, RDF.type, OWL.AllDisjointClasses)
        lst = BNode()
        Collection(sci, lst, nat_nodes)
        _add(sci, None, adc, OWL.members, lst)
    for dom, d in m.domains.items():
        _add(sci, lm, NDOM[dom], RDF.type, SKOS.ConceptScheme, d.file, d.line)
        _add(sci, lm, NDOM[dom], SKOS.prefLabel, Literal(d.label, lang="fr"), d.file, d.line)
    for f in m.families.values():
        _add(sci, lm, NFAM[f.id], RDF.type, OWL.Class, f.file, f.line)
        _add(sci, lm, NFAM[f.id], RDFS.subClassOf, NNAT[f.nature], f.file, f.line)
        _add(sci, lm, NFAM[f.id], RDFS.label, Literal(f.label, lang="fr"), f.file, f.line)
        if f.question:
            _add(sci, lm, NFAM[f.id], NCL.identityQuestion, Literal(f.question, lang="fr"), f.file, f.line)
    for r in m.relations.values():
        if r.is_inverse:
            continue
        _add(sci, lm, NREL[r.id], RDF.type, OWL.ObjectProperty, r.file, r.line)
        _add(sci, lm, NREL[r.id], RDFS.label, Literal(r.label, lang="fr"), r.file, r.line)
        if r.inverse:
            _add(sci, lm, NREL[r.id], OWL.inverseOf, NREL[r.inverse], r.file, r.line)
            _add(sci, lm, NREL[r.inverse], RDF.type, OWL.ObjectProperty, r.file, r.line)
    for t, (file, line) in m.tags.items():
        _add(sci, lm, NTAG[t], RDF.type, NCL.Tag, file, line)

    # --- sources
    for s in m.sources.values():
        _add(sci, lm, NSRC[s.id], RDF.type, NCL.Source, s.file, s.line)
        if s.type:
            _add(sci, lm, NSRC[s.id], NCL.sourceType, Literal(s.type), s.file, s.line)
        if s.ref:
            _add(sci, lm, NSRC[s.id], NCL.reference, Literal(s.ref), s.file, s.line)
        if s.title:
            _add(sci, lm, NSRC[s.id], DCTERMS.title, Literal(s.title), s.file, s.line)

    # --- entités
    for e in m.entities.values():
        if e.broken:
            continue
        s = NID[e.id]
        F, L = e.file, e.line
        _add(sci, lm, s, RDF.type, NCL.Composition if e.kind == "composition" else NFAM[e.family], F, L)
        _add(sci, lm, s, RDF.type, NCL.Entity, F, L)
        _add(sci, lm, s, RDF.type, SKOS.Concept, F, L)
        _add(sci, lm, s, SKOS.inScheme, NDOM[e.domain], F, L)
        if e.name:
            _add(sci, lm, s, SKOS.prefLabel, Literal(e.name, lang="fr"), F, e.lines.get("name", L))
        for al in e.aliases:
            _add(sci, lm, s, SKOS.altLabel, Literal(al, lang="fr"), F, e.lines.get("alias", L))
        if e.definition:
            _add(sci, lm, s, SKOS.definition, Literal(e.definition, lang="fr"), F, e.lines.get("definition", L))
        if e.level:
            _add(sci, lm, s, NCL.level, NLVL[e.level], F, e.lines.get("level", L))
        _add(sci, lm, s, NCL.status, NSTA[e.status], F, e.lines.get("status", L))
        _add(sci, lm, s, NCL.version, Literal(e.version, datatype=XSD.integer), F, e.lines.get("version", L))
        if e.abstract:
            _add(sci, lm, s, NCL.abstract, Literal(True, datatype=XSD.boolean), F, e.lines.get("abstract", L))
        if e.reviewed_by:
            _add(sci, lm, s, NCL.reviewedBy, Literal(e.reviewed_by), F, e.lines.get("reviewed_by", L))
        for t in e.tags:
            _add(sci, lm, s, NCL.tag, NTAG[t], F, e.lines.get("tags", L))
        for ref in e.sources:
            b = BNode()
            if ref.id in m.sources:
                _add(sci, None, b, NCL.src, NSRC[ref.id])
            if ref.locator:
                _add(sci, None, b, NCL.locator, Literal(ref.locator))
            _add(sci, lm, s, NCL.sourceRef, b, F, e.lines.get("source", L))
        for name, (val, ln) in e.attrs.items():
            vals = val if isinstance(val, list) else [val]
            for v in vals:
                if isinstance(v, (str, int, bool)):
                    _add(sci, lm, s, NATT[name], lit_of(v), F, ln)
    for l in m.links:
        if m.entities[l.src].broken or m.entities[l.dst].broken:
            continue
        _add(sci, lm, NID[l.src], NREL[l.rel], NID[l.dst], l.file, l.line)

    # --- graphes annexes
    ds = Dataset()
    gp = ds.graph(G_PED)
    for i, p in enumerate(m.prereqs):
        if p.before in m.entities and p.after in m.entities and p.before != p.after:
            b = BNode()
            gp.add((b, RDF.type, NCL.Prerequisite))
            gp.add((b, NCL.before, NID[p.before]))
            gp.add((b, NCL.after, NID[p.after]))
            gp.add((b, NCL.strength, Literal(p.strength)))
            if p.why:
                gp.add((b, NCL.why, Literal(p.why, lang="fr")))
    gq = ds.graph(G_PAT)
    for p in m.patterns.values():
        gq.add((NPAT[p.id], RDF.type, NCL.Pattern))
        gq.add((NPAT[p.id], RDFS.label, Literal(p.label, lang="fr")))
        for v, n in p.vars.items():
            b = BNode()
            gq.add((NPAT[p.id], NCL.var, b))
            gq.add((b, NCL.varName, Literal(v)))
            gq.add((b, NCL.varNature, Literal(n)))
        for (a, rel, b_, _) in p.edges:
            b = BNode()
            gq.add((NPAT[p.id], NCL.edge, b))
            gq.add((b, NCL.from_, Literal(a)))
            gq.add((b, NCL.rel, NREL[rel]))
            gq.add((b, NCL.to, Literal(b_)))
    for o in getattr(m, "occurs_valid", []):
        b = BNode()
        gq.add((b, RDF.type, NCL.Occurrence))
        gq.add((b, NCL.ofPattern, NPAT[o.pattern]))
        for v, eid in o.bindings.items():
            bb = BNode()
            gq.add((b, NCL.binding, bb))
            gq.add((bb, NCL.varName, Literal(v)))
            gq.add((bb, NCL.value, NID[eid]))
    ga = ds.graph(G_ALI)
    skos_map = {"equivalent": SKOS.exactMatch, "specializes": SKOS.broadMatch}
    for a in m.aligns:
        if a.left in m.entities and a.right in m.entities and a.left != a.right:
            b = BNode()
            ga.add((b, RDF.type, NCL.Alignment))
            ga.add((b, NCL.left, NID[a.left]))
            ga.add((b, NCL.right, NID[a.right]))
            ga.add((b, NCL.kind, NCL[a.kind]))
            if a.via in m.patterns:
                ga.add((b, NCL.viaPattern, NPAT[a.via]))
            if a.kind in skos_map:
                ga.add((NID[a.left], skos_map[a.kind], NID[a.right]))
    gd = ds.graph(G_DYN)
    for mc in m.machines:
        mi = NMAC[mc.id]
        gd.add((mi, RDF.type, NCL.Machine))
        gd.add((mi, NCL.forEntity, NID[mc.entity]))
        if mc.initial:
            gd.add((mi, NCL.initial, Literal(mc.initial)))
        for f in mc.finals:
            gd.add((mi, NCL.final, Literal(f)))
        for t in mc.transitions:
            b = BNode()
            gd.add((mi, NCL.transition, b))
            gd.add((b, NCL.from_, Literal(t["src"])))
            gd.add((b, NCL.to, Literal(t["dst"])))
            gd.add((b, NCL.onEvent, NID[t["event"]]))
            if t["guard"]:
                gd.add((b, NCL.guard, Literal(t["guard"], lang="fr")))
            if t["action"]:
                gd.add((b, NCL.action, Literal(t["action"], lang="fr")))
    gs = ds.graph(G_SCI)
    for t in sci:
        gs.add(t)
    return sci, lm, ds

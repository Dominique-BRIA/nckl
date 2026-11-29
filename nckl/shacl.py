"""Génération des formes SHACL depuis la signature, exécution (pyshacl), erreurs ramenées aux lignes NCKL."""
from __future__ import annotations

from rdflib import BNode, Graph, Literal, Namespace, URIRef
from rdflib.collection import Collection
from rdflib.namespace import RDF, SKOS, XSD

from .diag import Diags
from .emit import (BASE, NATT, NCL, NID, NLVL, NNAT, NREL, NSTA, NTAG, LineMap, nature_class)
from .model import ANY, Model

SH = Namespace("http://www.w3.org/ns/shacl#")
SHP = Namespace(BASE + "shape/")


def _list(g: Graph, items) -> BNode | URIRef:
    items = list(items)
    if not items:
        return RDF.nil
    head = BNode()
    Collection(g, head, items)
    return head


def _or_class(g: Graph, classes) -> BNode | URIRef:
    nodes = []
    for c in classes:
        b = BNode()
        g.add((b, SH["class"], c))
        nodes.append(b)
    return _list(g, nodes)


def _type_constraints(g: Graph, prop, t) -> bool:
    """Ajoute datatype / in à une forme de propriété ; renvoie True si la valeur est multiple."""
    multi = False
    if t[0] == "list":
        multi = True
        t = t[1]
    if t[0] == "bool":
        g.add((prop, SH.datatype, XSD.boolean))
    elif t[0] == "int":
        g.add((prop, SH.datatype, XSD.integer))
    elif t[0] == "string":
        g.add((prop, SH.datatype, XSD.string))
    elif t[0] == "enum":
        g.add((prop, SH.datatype, XSD.string))
        g.add((prop, SH["in"], _list(g, [Literal(x, datatype=XSD.string) for x in t[1]])))
    return multi


def type_desc(t) -> str:
    if t[0] == "list":
        return "liste de " + type_desc(t[1])
    if t[0] == "enum":
        return "l'un de : " + ", ".join(t[1])
    return {"bool": "true ou false", "int": "un entier", "string": "du texte"}[t[0]]


def build_shapes(m: Model):
    g = Graph()
    g.bind("sh", SH)
    info: dict = {}

    # R3 : signatures de relations (au niveau des natures)
    for r in m.relations.values():
        if r.is_inverse:
            continue
        if ANY not in r.from_:
            s = SHP["rel-src/" + r.id]
            g.add((s, RDF.type, SH.NodeShape))
            g.add((s, SH.targetSubjectsOf, NREL[r.id]))
            g.add((s, SH["or"], _or_class(g, [nature_class(n) for n in r.from_ if n in m.natures or n == "composition"])))
            info[s] = ("R3.source", r.id)
        if ANY not in r.to:
            s = SHP["rel-dst/" + r.id]
            p = SHP["rel-dst/" + r.id + "/path"]
            g.add((s, RDF.type, SH.NodeShape))
            g.add((s, SH.targetSubjectsOf, NREL[r.id]))
            g.add((s, SH.property, p))
            g.add((p, RDF.type, SH.PropertyShape))
            g.add((p, SH.path, NREL[r.id]))
            g.add((p, SH["or"], _or_class(g, [nature_class(n) for n in r.to if n in m.natures or n == "composition"])))
            info[p] = ("R3.target", r.id)

    # R4 : valeurs d'attributs par famille
    for f in m.families.values():
        for name, t in f.attrs.items():
            s = SHP[f"attr/{f.id}/{name}"]
            p = SHP[f"attr/{f.id}/{name}/path"]
            g.add((s, RDF.type, SH.NodeShape))
            g.add((s, SH.targetClass, URIRef(BASE + "family/" + f.id)))
            g.add((s, SH.property, p))
            g.add((p, RDF.type, SH.PropertyShape))
            g.add((p, SH.path, NATT[name]))
            multi = _type_constraints(g, p, t)
            if not multi:
                g.add((p, SH.maxCount, Literal(1)))
            info[p] = ("R4.value", (f.id, name, t))

    # R8 / R12 : cohérence statut, source, validation, définition, niveau
    def cond_shape(sid, code, exempt_statuses, prop_pred, minc=1):
        s = SHP[sid]
        g.add((s, RDF.type, SH.NodeShape))
        g.add((s, SH.targetClass, NCL.Entity))
        exempt = BNode()
        ep = BNode()
        g.add((exempt, SH.property, ep))
        g.add((ep, SH.path, NCL.status))
        g.add((ep, SH["in"], _list(g, [NSTA[x] for x in exempt_statuses])))
        needs = BNode()
        np_ = BNode()
        g.add((needs, SH.property, np_))
        g.add((np_, SH.path, prop_pred))
        g.add((np_, SH.minCount, Literal(minc)))
        g.add((s, SH["or"], _list(g, [exempt, needs])))
        info[s] = (code, None)

    cond_shape("r8-source", "R8.source", ["stub", "deprecated"], NCL.sourceRef)
    cond_shape("r8-review", "R8.review", ["stub", "proposed", "deprecated"], NCL.reviewedBy)
    cond_shape("r12-definition", "R12.definition", ["stub", "proposed", "deprecated"], SKOS.definition)
    cond_shape("r12-level", "R12.level", ["stub", "proposed", "deprecated"], NCL.level)

    # R11 : étiquettes déclarées
    s = SHP["r11-tags"]
    p = SHP["r11-tags/path"]
    g.add((s, RDF.type, SH.NodeShape))
    g.add((s, SH.targetClass, NCL.Entity))
    g.add((s, SH.property, p))
    g.add((p, RDF.type, SH.PropertyShape))
    g.add((p, SH.path, NCL.tag))
    g.add((p, SH["in"], _list(g, [NTAG[t] for t in m.tags])))
    info[p] = ("R11.tag", None)
    return g, info


def _local(uri, ns) -> str:
    return str(uri)[len(str(ns)):]


def run_shacl(m: Model, data: Graph, lm: LineMap, diags: Diags):
    import pyshacl

    shapes, info = build_shapes(m)
    conforms, rg, _ = pyshacl.validate(
        data, shacl_graph=shapes, inference="none", abort_on_first=False,
        meta_shacl=False, advanced=False, js=False, debug=False,
    )
    seen = set()
    for res in rg.subjects(RDF.type, SH.ValidationResult):
        focus = rg.value(res, SH.focusNode)
        path = rg.value(res, SH.resultPath)
        value = rg.value(res, SH.value)
        shape = rg.value(res, SH.sourceShape)
        key = (focus, shape, value)
        if key in seen:
            continue
        seen.add(key)
        code, extra = info.get(shape, ("R0.shacl", None))
        eid = _local(focus, NID) if str(focus).startswith(str(NID)) else str(focus)
        e = m.entities.get(eid)
        nat = lambda x: (m.nature_of(x) or "?")
        file, line = lm.s.get(focus, ("?", 0))
        msg = f"contrainte non respectée ({code})."
        if code == "R3.source" and e is not None:
            r = m.relations[extra]
            file, line = lm.sp.get((focus, NREL[extra]), (file, line))
            msg = (f"« {extra} » attend en source : {', '.join(r.from_)} ; {eid} est de nature « {nat(eid)} »"
                   f" (famille « {e.family or 'composition'} »).")
        elif code == "R3.target" and value is not None:
            r = m.relations[extra]
            vid = _local(value, NID)
            file, line = lm.t.get((focus, NREL[extra], value), lm.sp.get((focus, NREL[extra]), (file, line)))
            msg = (f"« {extra} » attend en cible : {', '.join(r.to)} ; {vid} est de nature « {nat(vid)} ».")
        elif code == "R4.value" and e is not None:
            fam, name, t = extra
            file, line = lm.sp.get((focus, NATT[name]), (file, line))
            got = rg.value(res, SH.value)
            shown = f" (valeur : {got})" if got is not None else ""
            msg = f"valeur invalide pour l'attribut « {name} »{shown} : attendu {type_desc(t)}."
        elif code == "R8.source" and e is not None:
            file, line = lm.sp.get((focus, NCL.status), (file, line))
            msg = f"statut « {e.status} » : au moins une source est obligatoire (champ « source »)."
        elif code == "R8.review" and e is not None:
            file, line = lm.sp.get((focus, NCL.status), (file, line))
            msg = "statut « validated » : le champ « reviewed_by » est obligatoire (revue humaine)."
        elif code == "R12.definition" and e is not None:
            file, line = lm.sp.get((focus, NCL.status), (file, line))
            msg = "statut « validated » : la définition est obligatoire."
        elif code == "R12.level" and e is not None:
            file, line = lm.sp.get((focus, NCL.status), (file, line))
            msg = "statut « validated » : le niveau est obligatoire (introductory, intermediate, advanced)."
        elif code == "R11.tag" and value is not None:
            file, line = lm.t.get((focus, NCL.tag, value), (file, line))
            msg = (f"étiquette inconnue « {_local(value, NTAG)} » ; étiquettes déclarées : "
                   f"{', '.join(m.tags) or 'aucune'} (TAGS).")
        diags.err(code, msg, file, line, eid)
    return conforms

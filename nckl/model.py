"""Modèle sémantique NCKL : construit depuis les Decl, valide la forme des champs."""
from __future__ import annotations

import difflib
from dataclasses import dataclass, field
from typing import Any

from .ast import Call, Decl, Ident, SRef, State, Str
from .diag import Diags

STATUSES = ("stub", "proposed", "validated", "deprecated")
LEVELS = ("introductory", "intermediate", "advanced")
STRENGTHS = ("essential", "recommended")
ANY = "any"
COMPOSITION = "composition"


# ------------------------------------------------------------------ structures
@dataclass
class Family:
    id: str
    nature: str
    label: str
    question: str | None
    attrs: dict
    domain: str
    line: int
    file: str


@dataclass
class RelDef:
    id: str
    label: str
    from_: list
    to: list
    inverse: str | None
    acyclic: bool
    same_family: bool
    canon: str
    is_inverse: bool
    line: int
    file: str
    inverse_label: str | None = None
    definition: str | None = None


@dataclass
class Link:
    src: str
    rel: str  # relation canonique
    dst: str
    line: int
    file: str
    written_as: str | None = None


@dataclass
class Entity:
    id: str
    kind: str  # notion | composition
    family: str | None
    domain: str
    name: str | None
    aliases: list
    definition: str | None
    level: str | None
    sources: list
    status: str
    reviewed_by: str | None
    version: int
    abstract: bool
    tags: list
    attrs: dict  # nom -> (valeur, ligne)
    parts: dict  # rôle -> id
    line: int
    file: str
    lines: dict = field(default_factory=dict)  # champ -> ligne
    nature: str | None = None
    broken: bool = False


@dataclass
class SourceDef:
    id: str
    type: str | None
    ref: str | None
    title: str | None
    line: int
    file: str


@dataclass
class Prereq:
    before: str
    after: str
    strength: str
    why: str | None
    line: int
    file: str


@dataclass
class Pattern:
    id: str
    label: str
    vars: dict
    edges: list  # (a, rel, b, ligne)
    line: int
    file: str


@dataclass
class Occurrence:
    pattern: str
    bindings: dict
    line: int
    file: str


@dataclass
class Align:
    left: str
    kind: str
    right: str
    via: str | None
    why: str | None
    line: int
    file: str


@dataclass
class Machine:
    id: str
    entity: str
    initial: str | None
    finals: list
    transitions: list  # dict(src,event,guard,action,dst,line)
    line: int
    file: str


@dataclass
class Homonym:
    ids: list
    hint: str | None
    line: int
    file: str


@dataclass
class Scene:
    """Une situation concrète qui mobilise des notions déjà écrites.

    « Un PC envoie une page web à un serveur » mobilise l'adresse IP, le port,
    le segment TCP et la retransmission. La scène ne redéfinit rien : elle
    renvoie aux notions. C'est le grain où le cours enseigne vraiment.
    """
    title: str
    index: int
    mobilises: list
    question: str | None      # la question que la scène pose à l'apprenant
    summary: str | None
    locator: str | None
    line: int
    file: str
    line_of: dict = field(default_factory=dict)   # « mobilise » -> sa ligne


@dataclass
class Session:
    """Une séance : l'unité d'emploi du temps. Elle contient des scènes."""
    title: str
    index: int                # rang dans le cours, à partir de 1
    minutes: int | None
    objectives: list
    summary: str | None
    teaches: list             # notions exposées pour la première fois
    revisits: list            # notions reprises, déjà vues
    scenes: list
    locator: str | None       # où la trouver dans le support (pages, section)
    line: int
    file: str
    line_of: dict = field(default_factory=dict)   # « enseigne »/« revoit » -> leur ligne

    @property
    def all_notions(self) -> list:
        """Tout ce que la séance met en jeu : son programme et celui de ses scènes."""
        out = list(self.teaches) + list(self.revisits)
        for sc in self.scenes:
            out += sc.mobilises
        return out


@dataclass
class Course:
    """Un cours : des notions déjà écrites, mobilisées dans un ordre choisi.

    L'ordre d'exposition appartient au cours, pas au graphe des prérequis : un
    enseignant part souvent d'un exemple avant de généraliser. Le compilateur
    vérifie que cet ordre est tenable (R14), il ne le dicte pas.
    """
    id: str
    title: str
    audience: str | None
    level: str | None
    objectives: list
    summary: str | None
    assumed: list             # acquis supposés : ce que le cours ne réexplique pas
    sessions: list
    sources: list
    status: str
    reviewed_by: str | None
    line: int
    file: str
    lines: dict = field(default_factory=dict)
    line_of: dict = field(default_factory=dict)   # « acquis_supposes » -> sa ligne

    @property
    def taught(self) -> list:
        out = []
        for s in self.sessions:
            out += s.teaches
        return out

    @property
    def minutes(self) -> int:
        return sum(s.minutes or 0 for s in self.sessions)


class Model:
    def __init__(self):
        self.natures: dict[str, Decl] = {}
        self.domains: dict[str, Decl] = {}
        self.families: dict[str, Family] = {}
        self.relations: dict[str, RelDef] = {}
        self.entities: dict[str, Entity] = {}
        self.sources: dict[str, SourceDef] = {}
        self.prereqs: list[Prereq] = []
        self.patterns: dict[str, Pattern] = {}
        self.occurs: list[Occurrence] = []
        self.aligns: list[Align] = []
        self.machines: list[Machine] = []
        self.homonyms: list[Homonym] = []
        self.courses: dict[str, Course] = {}
        self.tags: dict[str, tuple] = {}
        self.links: list[Link] = []
        self.registry: dict[tuple, Decl] = {}

    # accès pratiques
    def nature_of(self, eid: str) -> str | None:
        e = self.entities.get(eid)
        if e is None:
            return None
        if e.kind == "composition":
            return COMPOSITION
        fam = self.families.get(e.family)
        return fam.nature if fam else None

    def links_from(self, eid: str, rel: str | None = None):
        return [l for l in self.links if l.src == eid and (rel is None or l.rel == rel)]


# ------------------------------------------------------------------ validateurs
def v_str(v):
    if isinstance(v, Str):
        return str(v)
    raise ValueError("attendu une chaîne entre guillemets")


def v_ident(v):
    if isinstance(v, Ident):
        return str(v)
    raise ValueError("attendu un identifiant (minuscules, sans guillemets)")


def v_word(v):
    if isinstance(v, (Ident, Str)):
        return str(v)
    raise ValueError("attendu un mot ou une chaîne")


def v_int(v):
    if type(v) is int:
        return v
    raise ValueError("attendu un entier")


def v_bool(v):
    if isinstance(v, bool):
        return v
    raise ValueError("attendu true ou false")


def v_state(v):
    if isinstance(v, State):
        return str(v)
    raise ValueError("attendu un nom d'état en MAJUSCULES")


def v_list_of(inner, what):
    def f(v):
        if not isinstance(v, list):
            raise ValueError(f"attendu une liste entre crochets de {what}")
        return [inner(x) for x in v]

    return f


v_list_str = v_list_of(v_str, "chaînes")
v_list_ident = v_list_of(v_ident, "identifiants")
v_list_state = v_list_of(v_state, "états en MAJUSCULES")


def v_nonempty_idents(v):
    out = v_list_ident(v)
    if not out:
        raise ValueError("liste vide")
    return out


def v_enum(*choices):
    def f(v):
        if isinstance(v, (Ident, Str)) and str(v) in choices:
            return str(v)
        raise ValueError("attendu l'un de : " + ", ".join(choices))

    return f


def v_sources(v):
    if not isinstance(v, list):
        raise ValueError("attendu une liste entre crochets de sources")
    out = []
    for x in v:
        if isinstance(x, SRef):
            out.append(x)
        elif isinstance(x, Ident):
            out.append(SRef(str(x), None))
        else:
            raise ValueError("une source est un identifiant, éventuellement suivi de @\"passage\"")
    return out


def v_map_ident(v):
    if not isinstance(v, dict):
        raise ValueError("attendu une table { nom: identifiant, … }")
    out = {}
    for k, x in v.items():
        out[str(k)] = v_ident(x)
    return out


def parse_type(v):
    """bool | int | string | enum(a,b) | list(<type>)"""
    if isinstance(v, Ident) and str(v) in ("bool", "int", "string"):
        return (str(v),)
    if isinstance(v, Call):
        if v.name == "enum" and v.args and all(isinstance(a, (Ident, Str)) for a in v.args):
            return ("enum", tuple(str(a) for a in v.args))
        if v.name == "list" and len(v.args) == 1:
            inner = parse_type(v.args[0])
            if inner[0] != "list":
                return ("list", inner)
    raise ValueError("type attendu : bool, int, string, enum(a, b) ou list(<type>)")


def v_attrs(v):
    if not isinstance(v, dict):
        raise ValueError("attendu une table { attribut: type, … }")
    return {str(k): parse_type(x) for k, x in v.items()}


def v_vars(v):
    if not isinstance(v, dict):
        raise ValueError("attendu une table { VARIABLE: nature, … }")
    return {str(k): v_ident(x) for k, x in v.items()}


ENTITY_SPEC = {
    "name": v_str, "alias": v_list_str, "definition": v_str, "level": v_enum(*LEVELS),
    "source": v_sources, "status": v_enum(*STATUSES), "reviewed_by": v_str, "version": v_int,
    "abstract": v_bool, "tags": v_list_ident,
}
COMPOSITION_SPEC = {**ENTITY_SPEC, "parts": v_map_ident}
FAMILY_SPEC = {"question": v_str, "attrs": v_attrs, "definition": v_str}
RELATION_SPEC = {
    "from": v_nonempty_idents, "to": v_nonempty_idents, "inverse": v_ident, "inverse_label": v_str,
    "acyclic": v_bool, "same_family": v_bool, "definition": v_str, "style": v_str,
}
SOURCE_SPEC = {"type": v_word, "ref": v_str, "title": v_str}
PREREQ_SPEC = {"strength": v_enum(*STRENGTHS), "why": v_str}
PATTERN_SPEC = {"vars": v_vars, "definition": v_str}
ALIGN_SPEC = {"why": v_str}
MACHINE_SPEC = {"initial": v_state, "final": v_list_state, "definition": v_str}
HOMONYM_SPEC = {"hint": v_str}
# Couche pédagogique : champs en français, comme ses mots-clés. Elle s'adresse
# aux enseignants, pas aux outils RDF.
COURSE_SPEC = {
    "public": v_str, "niveau": v_enum(*LEVELS), "objectif": v_list_str,
    "resume": v_str, "source": v_sources, "status": v_enum(*STATUSES),
    "reviewed_by": v_str,
}
SESSION_SPEC = {
    "duree": v_int, "objectif": v_list_str, "resume": v_str, "support": v_str,
}
SCENE_SPEC = {"question": v_str, "resume": v_str, "support": v_str}
COURSE_LINKS = {"acquis_supposes"}
SESSION_LINKS = {"enseigne", "revoit"}
SCENE_LINKS = {"mobilise"}


def read_fields(decl: Decl, spec: dict, diags: Diags, what: str) -> dict:
    out: dict[str, tuple] = {}
    invalid: set[str] = set()
    for it in decl.items:
        if it.kind != "field":
            continue
        if it.name not in spec:
            sug = difflib.get_close_matches(it.name, list(spec), n=1)
            hint = f" Vouliez-vous dire « {sug[0]} » ?" if sug else ""
            diags.err("E202", f"champ inconnu « {it.name} » dans {what}.{hint}", decl.file, it.line, decl.id)
            continue
        if it.name in out:
            diags.err("E206", f"champ « {it.name} » répété.", decl.file, it.line, decl.id)
            continue
        try:
            out[it.name] = (spec[it.name](it.value), it.line)
        except ValueError as e:
            diags.err("E203", f"valeur invalide pour « {it.name} » : {e}.", decl.file, it.line, decl.id)
            invalid.add(it.name)
    decl.extra["invalid_fields"] = invalid
    return out


def _first(fields, name, default=None):
    return fields[name][0] if name in fields else default


def _domain_of(eid: str) -> str:
    return eid.split(".", 1)[0]


# ------------------------------------------------------------------ construction
def build_model(decls: list[Decl], diags: Diags) -> Model:
    m = Model()

    def register(klass: str, d: Decl, key: str | None = None) -> bool:
        key = key or d.id
        k = (klass, key)
        if k in m.registry:
            prev = m.registry[k]
            diags.err("R1.duplicate",
                      f"identifiant « {key} » déjà déclaré ({prev.file}:{prev.line}) ; "
                      "un identifiant est unique et stable.", d.file, d.line, key)
            return False
        m.registry[k] = d
        return True

    # passe 1 : natures, domaines, relations, étiquettes, sources
    for d in decls:
        if d.kind == "nature":
            if register("nature", d):
                m.natures[d.id] = d
        elif d.kind == "domain":
            if register("domain", d):
                m.domains[d.id] = d
        elif d.kind == "tags":
            for t in d.extra["tags"]:
                m.tags.setdefault(t, (d.file, d.line))
        elif d.kind == "source":
            if register("source", d):
                f = read_fields(d, SOURCE_SPEC, diags, "SOURCE")
                m.sources[d.id] = SourceDef(d.id, _first(f, "type"), _first(f, "ref"),
                                            _first(f, "title"), d.line, d.file)
        elif d.kind == "relation":
            _build_relation(m, d, diags, register)

    # passe 2 : familles
    for d in decls:
        if d.kind != "family":
            continue
        if not register("family", d):
            continue
        for it in d.items:
            if it.kind in ("attr", "link"):
                diags.err("E207", "attribut ou lien non permis dans FAMILY (utiliser « attrs: { … } »).",
                          d.file, it.line, d.id)
        f = read_fields(d, FAMILY_SPEC, diags, "FAMILY")
        dom = _domain_of(d.id)
        if "." not in d.id or dom not in m.domains:
            diags.err("E210", f"le domaine « {dom} » de la famille « {d.id} » n'est pas déclaré (DOMAIN).",
                      d.file, d.line, d.id)
        if d.parent not in m.natures:
            diags.err("E211", f"nature inconnue « {d.parent} » pour la famille « {d.id} ».",
                      d.file, d.line, d.id)
            continue
        m.families[d.id] = Family(d.id, d.parent, d.label, _first(f, "question"),
                                  _first(f, "attrs", {}), dom, d.line, d.file)

    # passe 3 : entités
    for d in decls:
        if d.kind in ("notion", "composition"):
            _build_entity(m, d, diags, register)

    # passe 4 : le reste
    for d in decls:
        if d.kind == "prereq":
            f = read_fields(d, PREREQ_SPEC, diags, "PREREQ")
            m.prereqs.append(Prereq(d.extra["before"], d.extra["after"],
                                    _first(f, "strength", "essential"), _first(f, "why"), d.line, d.file))
        elif d.kind == "pattern":
            if not register("pattern", d):
                continue
            f = read_fields(d, PATTERN_SPEC, diags, "PATTERN")
            if "vars" not in f:
                diags.err("E201", "PATTERN sans champ « vars ».", d.file, d.line, d.id)
                continue
            edges = [(it.value[0], it.name, it.value[1], it.line) for it in d.items if it.kind == "edge"]
            m.patterns[d.id] = Pattern(d.id, d.label, f["vars"][0], edges, d.line, d.file)
        elif d.kind == "occurs":
            b = {}
            for it in d.items:
                if it.name in b:
                    diags.err("E206", f"variable « {it.name} » liée deux fois.", d.file, it.line)
                b[it.name] = it.value
            m.occurs.append(Occurrence(d.extra["pattern"], b, d.line, d.file))
        elif d.kind == "align":
            f = read_fields(d, ALIGN_SPEC, diags, "ALIGN")
            x = d.extra
            m.aligns.append(Align(x["left"], x["kind"], x["right"], x["via"], _first(f, "why"),
                                  d.line, d.file))
        elif d.kind == "machine":
            if not register("machine", d):
                continue
            f = read_fields(d, MACHINE_SPEC, diags, "MACHINE")
            trans = []
            for it in d.items:
                if it.kind == "transition":
                    trans.append({**it.value, "line": it.line})
            m.machines.append(Machine(d.id, d.extra["for"], _first(f, "initial"),
                                      _first(f, "final", []), trans, d.line, d.file))
            if "initial" not in f:
                diags.err("E201", "MACHINE sans état « initial ».", d.file, d.line, d.id)
        elif d.kind == "homonym":
            f = read_fields(d, HOMONYM_SPEC, diags, "HOMONYM")
            m.homonyms.append(Homonym(d.extra["ids"], _first(f, "hint"), d.line, d.file))
        elif d.kind == "course":
            _build_course(m, d, diags, register)

    return m


def _build_relation(m: Model, d: Decl, diags: Diags, register):
    if not register("relation", d):
        return
    f = read_fields(d, RELATION_SPEC, diags, "RELATION")
    for need in ("from", "to"):
        if need not in f:
            diags.err("E201", f"RELATION sans champ « {need} ».", d.file, d.line, d.id)
            return
    rd = RelDef(d.id, d.label, f["from"][0], f["to"][0], _first(f, "inverse"),
                _first(f, "acyclic", False), _first(f, "same_family", False), d.id, False,
                d.line, d.file, _first(f, "inverse_label"), _first(f, "definition"))
    m.relations[d.id] = rd
    if rd.inverse:
        inv = RelDef(rd.inverse, rd.inverse_label or f"inverse de « {rd.label} »", rd.to, rd.from_,
                     rd.id, rd.acyclic, rd.same_family, rd.id, True, d.line, d.file)
        if register("relation", d, rd.inverse):
            m.relations[rd.inverse] = inv


def _build_entity(m: Model, d: Decl, diags: Diags, register):
    if not register("entity", d):
        return
    comp = d.kind == "composition"
    f = read_fields(d, COMPOSITION_SPEC if comp else ENTITY_SPEC, diags,
                    "COMPOSITION" if comp else "NOTION")
    fam_id = None
    if comp:
        dom = _domain_of(d.id)
        if "." not in d.id or dom not in m.domains:
            diags.err("R2.domain", f"le domaine « {dom} » de « {d.id} » n'est pas déclaré (DOMAIN).",
                      d.file, d.line, d.id)
    else:
        fam_id = d.parent
        fam = m.families.get(fam_id)
        if fam is None:
            near = difflib.get_close_matches(fam_id, list(m.families), n=1)
            hint = f" Vouliez-vous dire « {near[0]} » ?" if near else ""
            diags.err("R2.family", f"famille inconnue « {fam_id} ».{hint}", d.file, d.line, d.id)
            dom = _domain_of(d.id)
        else:
            dom = fam.domain
            if not d.id.startswith(dom + "."):
                diags.err("R2.domain",
                          f"l'identifiant « {d.id} » doit commencer par « {dom}. » "
                          f"(domaine de la famille « {fam_id} »).", d.file, d.line, d.id)
    if "name" not in f and "name" not in d.extra.get("invalid_fields", ()):
        diags.err("E201", "nom (« name ») obligatoire.", d.file, d.line, d.id)

    attrs: dict[str, tuple] = {}
    for it in d.items:
        if it.kind == "attr":
            if it.name in attrs:
                diags.err("E206", f"attribut « {it.name} » répété.", d.file, it.line, d.id)
            attrs[it.name] = (it.value, it.line)
    if comp and attrs:
        for n, (_, ln) in attrs.items():
            diags.err("R4.unknown_attr", f"une composition n'a pas d'attributs (« {n} »).", d.file, ln, d.id)

    status = _first(f, "status", "proposed")
    e = Entity(
        id=d.id, kind=d.kind, family=fam_id, domain=dom, name=_first(f, "name"),
        aliases=_first(f, "alias", []), definition=_first(f, "definition"), level=_first(f, "level"),
        sources=_first(f, "source", []), status=status, reviewed_by=_first(f, "reviewed_by"),
        version=_first(f, "version", 1), abstract=_first(f, "abstract", False), tags=_first(f, "tags", []),
        attrs=attrs, parts=_first(f, "parts", {}), line=d.line, file=d.file,
        lines={k: v[1] for k, v in f.items()},
    )
    e.lines["_decl"] = d.line
    e.broken = (not comp) and (fam_id not in m.families)
    if not comp and fam_id in m.families:
        e.nature = m.families[fam_id].nature
    elif comp:
        e.nature = COMPOSITION
    m.entities[d.id] = e

    # liens (normalisés vers la relation canonique)
    for it in d.items:
        if it.kind != "link":
            continue
        rd = m.relations.get(it.name)
        if rd is None:
            near = difflib.get_close_matches(it.name, list(m.relations), n=1)
            hint = f" Vouliez-vous dire « {near[0]} » ?" if near else ""
            diags.err("E101", f"relation inconnue « {it.name} ».{hint}", d.file, it.line, d.id)
            continue
        for tgt in it.value:
            if rd.is_inverse:
                m.links.append(Link(tgt, rd.canon, d.id, it.line, d.file, written_as=it.name))
            else:
                m.links.append(Link(d.id, rd.canon, tgt, it.line, d.file, written_as=it.name))
    # parties d'une composition -> liens part_of
    if comp:
        for role, pid in e.parts.items():
            m.links.append(Link(pid, "part_of", d.id, e.lines.get("parts", d.line), d.file,
                                written_as=f"parts.{role}"))


def _read_links(decl: Decl, allowed: set, diags: Diags, what: str) -> dict:
    """Lit les listes de notions d'un cours ou d'une séance.

    Ces flèches ne sont pas des relations du graphe scientifique : « enseigne »
    ne dit rien sur le réseau, il dit ce qu'une séance met au programme. On ne
    les cherche donc pas dans les RELATION déclarées.
    """
    out: dict[str, list] = {}
    for it in decl.items:
        if it.kind != "link":
            continue
        if it.name not in allowed:
            sug = difflib.get_close_matches(it.name, list(allowed), n=1)
            hint = f" Vouliez-vous dire « {sug[0]} » ?" if sug else ""
            diags.err("E213", f"« {it.name} » n'est pas une liste de {what} ; "
                      f"attendu : {', '.join(sorted(allowed))}.{hint}",
                      decl.file, it.line, decl.id)
            continue
        out.setdefault(it.name, [])
        out[it.name] += [str(x) for x in it.value]
        out.setdefault("_lines", {})
        out["_lines"][it.name] = it.line
    return out


def _build_course(m: Model, d: Decl, diags: Diags, register) -> None:
    if not register("course", d):
        return
    f = read_fields(d, COURSE_SPEC, diags, "COURS")
    for it in d.items:
        if it.kind == "attr":
            diags.err("E207", "un cours n'a pas d'attributs : il mobilise des notions, "
                      "il ne les décrit pas.", d.file, it.line, d.id)
    links = _read_links(d, COURSE_LINKS, diags, "notions du cours")

    sessions = []
    for i, sd in enumerate(d.extra.get("seances", []), 1):
        sd.id = d.id  # pour que les diagnostics portent le cours
        sf = read_fields(sd, SESSION_SPEC, diags, "SEANCE")
        for it in sd.items:
            if it.kind == "attr":
                diags.err("E207", "une séance n'a pas d'attributs.", sd.file, it.line, d.id)
        sl = _read_links(sd, SESSION_LINKS, diags, "notions de la séance")
        scenes = []
        for j, cd in enumerate(sd.extra.get("scenes", []), 1):
            cd.id = d.id
            cf = read_fields(cd, SCENE_SPEC, diags, "SCENE")
            cl = _read_links(cd, SCENE_LINKS, diags, "notions de la scène")
            scenes.append(Scene(
                title=cd.label, index=j, mobilises=cl.get("mobilise", []),
                question=_first(cf, "question"), summary=_first(cf, "resume"),
                locator=_first(cf, "support"), line=cd.line, file=cd.file,
                line_of=cl.get("_lines", {})))
        sessions.append(Session(
            title=sd.label, index=i, minutes=_first(sf, "duree"),
            objectives=_first(sf, "objectif", []), summary=_first(sf, "resume"),
            teaches=sl.get("enseigne", []), revisits=sl.get("revoit", []),
            scenes=scenes, locator=_first(sf, "support"), line=sd.line, file=sd.file,
            line_of=sl.get("_lines", {})))

    m.courses[d.id] = Course(
        id=d.id, title=d.label, audience=_first(f, "public"), level=_first(f, "niveau"),
        objectives=_first(f, "objectif", []), summary=_first(f, "resume"),
        assumed=links.get("acquis_supposes", []), sessions=sessions,
        sources=_first(f, "source", []), status=_first(f, "status", "proposed"),
        reviewed_by=_first(f, "reviewed_by"), line=d.line, file=d.file,
        lines={k: v[1] for k, v in f.items()},
        line_of=links.get("_lines", {}))

"""R9 : versionnement. Une notion validée est immuable tant que sa version n'augmente pas."""
from __future__ import annotations

import hashlib
import json

from .diag import Diags
from .model import Model


def content_hash(m: Model, e) -> str:
    out = sorted((l.rel, l.dst) for l in m.links if l.src == e.id)
    payload = {
        "family": e.family, "name": e.name, "aliases": sorted(e.aliases), "definition": e.definition,
        "level": e.level, "abstract": e.abstract, "tags": sorted(e.tags),
        "attrs": {k: repr(v[0]) for k, v in sorted(e.attrs.items())},
        "parts": dict(sorted(e.parts.items())), "links": out,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def snapshot(m: Model) -> dict:
    return {e.id: {"version": e.version, "hash": content_hash(m, e), "status": e.status}
            for e in m.entities.values() if e.status == "validated" and not e.broken}


def check_versions(m: Model, old: dict, diags: Diags) -> None:
    for eid, o in old.items():
        e = m.entities.get(eid)
        if e is None:
            diags.err("R9.removed", f"« {eid} » était validée (v{o['version']}) : la passer en "
                      f"« deprecated » au lieu de la supprimer.", "<instantané>", 0, eid)
            continue
        if e.status in ("stub", "proposed"):
            diags.err("R9.regress", f"« {eid} » était validée et redevient « {e.status} ».", e.file, e.line, eid)
            continue
        if e.version < o["version"]:
            diags.err("R9.version", f"la version de « {eid} » diminue ({o['version']} → {e.version}).",
                      e.file, e.line, eid)
        elif content_hash(m, e) != o["hash"] and e.version == o["version"] and e.status == "validated":
            diags.err("R9.bump", f"« {eid} » validée a changé de contenu sans augmenter sa version "
                      f"(v{e.version}).", e.file, e.line, eid)

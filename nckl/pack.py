"""Paquet de connaissances : SQLite en lecture seule pour l'appli hors ligne."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .model import Model

SCHEMA = """
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE family(id TEXT PRIMARY KEY, domain TEXT, nature TEXT, label TEXT, question TEXT);
CREATE TABLE notion(id TEXT PRIMARY KEY, family TEXT, domain TEXT, kind TEXT, name TEXT, definition TEXT,
  level TEXT, status TEXT, version INTEGER, abstract INTEGER, attrs TEXT, tags TEXT);
CREATE TABLE alias(label TEXT, notion TEXT);
CREATE INDEX alias_label ON alias(label);
CREATE TABLE link(src TEXT, rel TEXT, dst TEXT);
CREATE INDEX link_src ON link(src); CREATE INDEX link_dst ON link(dst);
CREATE TABLE prereq(before TEXT, after TEXT, strength TEXT);
CREATE TABLE pattern(id TEXT PRIMARY KEY, label TEXT, spec TEXT);
CREATE TABLE occurrence(pattern TEXT, bindings TEXT);
CREATE TABLE align(left TEXT, kind TEXT, right TEXT, via TEXT, why TEXT);
CREATE TABLE machine(id TEXT PRIMARY KEY, notion TEXT, initial TEXT, finals TEXT, transitions TEXT);
CREATE TABLE source(id TEXT PRIMARY KEY, type TEXT, ref TEXT, title TEXT);
CREATE TABLE notion_source(notion TEXT, source TEXT);
"""


def build_pack(m: Model, path: Path, version: str = "0") -> None:
    path = Path(path)
    if path.exists():
        path.unlink()
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    db.execute("INSERT INTO meta VALUES('pack_version',?)", (version,))
    for f in m.families.values():
        db.execute("INSERT INTO family VALUES(?,?,?,?,?)",
                   (f.id, f.domain, f.nature, getattr(f, "label", None), getattr(f, "question", None)))
    for e in m.entities.values():
        if e.broken:
            continue
        db.execute("INSERT INTO notion VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                   (e.id, e.family, e.domain, e.kind, e.name, e.definition, e.level, e.status, e.version,
                    int(e.abstract), json.dumps({k: repr(v[0]) for k, v in e.attrs.items()}, ensure_ascii=False),
                    json.dumps(e.tags)))
        for a in [e.name, *e.aliases]:
            if a:
                db.execute("INSERT INTO alias VALUES(?,?)", (a, e.id))
        for s in e.sources:
            db.execute("INSERT INTO notion_source VALUES(?,?)", (e.id, str(getattr(s, "id", s))))
    for l in m.links:
        db.execute("INSERT INTO link VALUES(?,?,?)", (l.src, l.rel, l.dst))
    for p in m.prereqs:
        db.execute("INSERT INTO prereq VALUES(?,?,?)", (p.before, p.after, p.strength))
    for p in m.patterns.values():
        db.execute("INSERT INTO pattern VALUES(?,?,?)",
                   (p.id, p.label, json.dumps({"vars": p.vars, "edges": [[a, r, b] for a, r, b, _ in p.edges]})))
    for o in m.occurs:
        db.execute("INSERT INTO occurrence VALUES(?,?)", (o.pattern, json.dumps(o.bindings)))
    for a in m.aligns:
        db.execute("INSERT INTO align VALUES(?,?,?,?,?)", (a.left, a.kind, a.right, a.via, a.why))
    for mc in m.machines:
        db.execute("INSERT INTO machine VALUES(?,?,?,?,?)",
                   (mc.id, mc.entity, mc.initial, json.dumps(mc.finals),
                    json.dumps(mc.transitions, default=str, ensure_ascii=False)))
    for s in m.sources.values():
        db.execute("INSERT INTO source VALUES(?,?,?,?)", (s.id, s.type, s.ref, s.title))
    db.commit()
    db.close()

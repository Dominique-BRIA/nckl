"""Parcours d'apprentissage : ordre topologique de la fermeture des prérequis d'un objectif."""
from __future__ import annotations

from collections import defaultdict

from .model import Model


def learning_path(m: Model, goal: str, known: set | None = None) -> list[dict]:
    known = known or set()
    before = defaultdict(list)
    for p in m.prereqs:
        before[p.after].append(p.before)
    need, stack = set(), [goal]
    while stack:
        x = stack.pop()
        if x in need or x in known:
            continue
        need.add(x)
        stack += before.get(x, [])
    indeg = {x: len([b for b in before.get(x, []) if b in need]) for x in need}
    after = defaultdict(list)
    for x in need:
        for b in before.get(x, []):
            if b in need:
                after[b].append(x)
    ready, order = sorted(x for x, d in indeg.items() if d == 0), []
    while ready:
        x = ready.pop(0)
        e = m.entities.get(x)
        order.append({"id": x, "name": e.name if e else x, "status": e.status if e else "?",
                      "stub": bool(e and e.status == "stub")})
        for y in sorted(after[x]):
            indeg[y] -= 1
            if indeg[y] == 0:
                ready.append(y)
        ready.sort()
    return order

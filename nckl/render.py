"""Grammaire visuelle : un schéma normalisé par nature, engendré depuis le graphe.

Principe (lot 1 du plan) : neuf schémas, pas soixante. Deux notions de la même
nature se dessinent de la même façon ; la famille n'ajoute que le vocabulaire et
la couleur. Ce qui n'est pas déclaré dans le graphe n'apparaît pas — c'est ce
qui force le corpus à être complet.

Le SVG ne contient aucune couleur : tout passe par des classes CSS, pour que le
même dessin tienne en thème clair comme en thème sombre.
"""
from __future__ import annotations

import html
from collections import defaultdict

from .model import Model

# Géométrie. Unités SVG, repère en pixels.
W = 760                 # largeur utile
BOX_W = 170
BOX_H = 54
GAP_Y = 18
FONT = 13
CHAR = 0.56 * FONT      # largeur moyenne d'un caractère, suffisante pour couper les textes


# ------------------------------------------------------------------ utilitaires
def esc(s) -> str:
    return html.escape(str(s), quote=True)


def wrap(text: str, width_px: float, max_lines: int = 2) -> list[str]:
    """Coupe un texte en lignes qui tiennent dans width_px, avec élision."""
    if not text:
        return []
    per_line = max(4, int(width_px / CHAR))
    words, lines, cur = str(text).split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if len(trial) <= per_line:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
            if len(lines) == max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    if len(lines) == max_lines and (len(words) > sum(len(l.split()) for l in lines)):
        last = lines[-1]
        lines[-1] = (last[: per_line - 1] + "…") if len(last) > per_line - 1 else last + "…"
    return lines


class Svg:
    """Petit constructeur de SVG : des boîtes, des flèches, du texte."""

    def __init__(self, width: int = W):
        self.width = width
        self.parts: list[str] = []
        self.bottom = 0

    def _grow(self, y: float) -> None:
        self.bottom = max(self.bottom, y)

    def box(self, x, y, w, h, label, kind="", sub="", title="", shape="rect") -> None:
        cls = f"n-box {kind}".strip()
        self.parts.append(f'<g class="{cls}">')
        if title:
            self.parts.append(f"<title>{esc(title)}</title>")
        if shape == "tag":  # identifiant : étiquette à encoche
            p = (f"M{x + 12},{y} L{x + w},{y} L{x + w},{y + h} L{x + 12},{y + h} "
                 f"L{x},{y + h / 2} Z")
            self.parts.append(f'<path class="n-shape" d="{p}"/>')
            tx = x + 12
        elif shape == "round":  # opération : coins arrondis
            self.parts.append(f'<rect class="n-shape" x="{x}" y="{y}" width="{w}" height="{h}" rx="14"/>')
            tx = x
        elif shape == "hex":  # événement : hexagone aplati
            k = 14
            p = (f"M{x + k},{y} L{x + w - k},{y} L{x + w},{y + h / 2} L{x + w - k},{y + h} "
                 f"L{x + k},{y + h} L{x},{y + h / 2} Z")
            self.parts.append(f'<path class="n-shape" d="{p}"/>')
            tx = x + k
        elif shape == "slot":  # rôle : emplacement en pointillés
            self.parts.append(f'<rect class="n-shape n-dashed" x="{x}" y="{y}" width="{w}" '
                              f'height="{h}" rx="6"/>')
            tx = x
        else:
            self.parts.append(f'<rect class="n-shape" x="{x}" y="{y}" width="{w}" height="{h}" rx="4"/>')
            tx = x
        inner = w - (tx - x) - 16
        lines = wrap(label, inner, 2)
        total = len(lines) + (1 if sub else 0)
        y0 = y + h / 2 - (total - 1) * 7.5
        for i, ln in enumerate(lines):
            self.parts.append(f'<text class="n-label" x="{tx + 8}" y="{y0 + i * 15 + 4}">{esc(ln)}</text>')
        if sub:
            self.parts.append(f'<text class="n-sub" x="{tx + 8}" y="{y0 + len(lines) * 15 + 3}">'
                              f"{esc(' · '.join(wrap(sub, inner, 1)))}</text>")
        self.parts.append("</g>")
        self._grow(y + h)

    def arrow(self, x1, y1, x2, y2, label="", dashed=False, curve=0.0) -> None:
        cls = "n-edge" + (" n-dashed" if dashed else "")
        if curve:
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2 + curve
            d = f"M{x1},{y1} Q{mx},{my} {x2},{y2}"
            lx, ly = mx, my - 6
        else:
            d = f"M{x1},{y1} L{x2},{y2}"
            lx, ly = (x1 + x2) / 2, (y1 + y2) / 2 - 6
        self.parts.append(f'<path class="{cls}" d="{d}" marker-end="url(#n-arrow)"/>')
        if label:
            self.parts.append(f'<text class="n-edge-label" x="{lx}" y="{ly}" '
                              f'text-anchor="middle">{esc(label)}</text>')
        self._grow(max(y1, y2) + abs(curve))

    def caption(self, x, y, text, anchor="start", cls="n-caption") -> None:
        self.parts.append(f'<text class="{cls}" x="{x}" y="{y}" text-anchor="{anchor}">{esc(text)}</text>')
        self._grow(y)

    def note(self, x, y, text) -> None:
        self.caption(x, y, text, cls="n-note")

    def render(self, title: str = "") -> str:
        h = int(self.bottom + 16)
        defs = ('<defs><marker id="n-arrow" viewBox="0 0 10 10" refX="9" refY="5" '
                'markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
                '<path class="n-arrowhead" d="M0,0 L10,5 L0,10 z"/></marker></defs>')
        t = f"<title>{esc(title)}</title>" if title else ""
        return (f'<svg class="n-svg" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.width} {h}" '
                f'width="100%" role="img" aria-label="{esc(title)}">{t}{defs}'
                + "".join(self.parts) + "</svg>")


# ------------------------------------------------------------------ accès au graphe
class Neighbourhood:
    """Index des relations autour des notions, construit une fois par base."""

    def __init__(self, m: Model):
        self.m = m
        self.out: dict = defaultdict(lambda: defaultdict(list))
        self.inc: dict = defaultdict(lambda: defaultdict(list))
        for l in m.links:
            self.out[l.src][l.rel].append(l.dst)
            self.inc[l.dst][l.rel].append(l.src)

    def o(self, eid: str, rel: str) -> list:
        return sorted(self.out[eid].get(rel, []))

    def i(self, eid: str, rel: str) -> list:
        return sorted(self.inc[eid].get(rel, []))

    def name(self, eid: str) -> str:
        e = self.m.entities.get(eid)
        return (e.name if e and e.name else eid)

    def nature(self, eid: str) -> str:
        e = self.m.entities.get(eid)
        return (e.nature or "?") if e else "?"

    def attr(self, eid: str, name: str):
        e = self.m.entities.get(eid)
        if not e:
            return None
        v = e.attrs.get(name)
        return v[0] if v else None

    def fields_of(self, eid: str) -> list:
        """Champs d'une unité de données : parties de nature datum, dans l'ordre du fichier."""
        srcs = self.i(eid, "part_of")
        out = [s for s in srcs if self.nature(s) == "datum"]
        return sorted(out, key=lambda s: (self.m.entities[s].file, self.m.entities[s].line))


def _sub_identifier(nb: Neighbourhood, eid: str) -> str:
    bits = nb.attr(eid, "size_bits")
    scope = nb.attr(eid, "scope")
    out = []
    if bits:
        out.append(f"{bits} bits")
    if scope:
        out.append(f"portée {scope}")
    return ", ".join(out)


def _layer(nb: Neighbourhood, eid: str) -> str:
    v = nb.attr(eid, "layer")
    if not v:
        return ""
    v = v if isinstance(v, list) else [v]
    return "couche " + ", ".join(str(x) for x in v)


# ------------------------------------------------------------------ les 9 gabarits
# Chaque gabarit reçoit (svg, nb, eid) et dessine la notion au centre de sa
# propre grammaire. Il ne dessine que ce que le graphe contient.

def _center_x(w=BOX_W):
    return (W - w) / 2


def t_identifier(s: Svg, nb: Neighbourhood, eid: str) -> str:
    """Étiquette → ce qu'elle désigne. Au-dessus : les données qui la portent."""
    y = 10
    carriers = nb.i(eid, "carries")[:3]
    if carriers:
        s.caption(16, y + 12, "portée par")
        y += 22
        for i, c in enumerate(carriers):
            s.box(16 + i * (BOX_W + 14), y, BOX_W, 38, nb.name(c), "n-datum")
        y += 38 + GAP_Y
    cx = 16
    s.box(cx, y, BOX_W + 20, BOX_H, nb.name(eid), "n-identifier n-focus",
          sub=_sub_identifier(nb, eid), shape="tag")
    targets = nb.o(eid, "designates")
    if targets:
        for i, t in enumerate(targets[:2]):
            ty = y + i * (BOX_H + 10)
            s.arrow(cx + BOX_W + 20, y + BOX_H / 2, W - BOX_W - 16, ty + BOX_H / 2, "désigne")
            s.box(W - BOX_W - 16, ty, BOX_W, BOX_H, nb.name(t), f"n-{nb.nature(t)}")
    else:
        s.note(cx + BOX_W + 44, y + BOX_H / 2 + 4, "ce qu'il désigne n'est pas déclaré")
    y = s.bottom + GAP_Y
    tables = nb.i(eid, "has_key") + nb.i(eid, "has_value")
    if tables:
        s.caption(16, y + 12, "apparaît dans : " + ", ".join(nb.name(t) for t in sorted(set(tables))[:3]))
    return "Un identifiant désigne quelque chose : l'étiquette à gauche, ce qu'elle désigne à droite."


def t_entity(s: Svg, nb: Neighbourhood, eid: str) -> str:
    """L'entité au centre ; ses identifiants à gauche, ses rôles à droite, ses parties en dessous."""
    y = 10
    ids = nb.i(eid, "designates")[:3]
    roles = nb.o(eid, "occupies")[:3]
    cx = _center_x()
    top = y + 6
    s.box(cx, top, BOX_W, BOX_H, nb.name(eid), "n-entity n-focus", sub=_layer(nb, eid))
    for i, idf in enumerate(ids):
        iy = y + i * (42 + 8)
        s.box(16, iy, BOX_W - 10, 42, nb.name(idf), "n-identifier", shape="tag")
        s.arrow(16 + BOX_W - 10, iy + 21, cx, top + BOX_H / 2, "désigne" if i == 0 else "")
    for i, r in enumerate(roles):
        ry = y + i * (42 + 8)
        s.box(W - BOX_W + 10 - 16, ry, BOX_W - 10, 42, nb.name(r), "n-role", shape="slot")
        s.arrow(cx + BOX_W, top + BOX_H / 2, W - BOX_W + 10 - 16, ry + 21, "occupe" if i == 0 else "")
    y = s.bottom + GAP_Y
    parts = [p for p in nb.i(eid, "part_of")][:4]
    if parts:
        s.caption(16, y + 12, "parties")
        y += 22
        for i, p in enumerate(parts):
            s.box(16 + i * (BOX_W + 12), y, BOX_W, 38, nb.name(p), f"n-{nb.nature(p)}")
    return "Une entité agit : qui la désigne à gauche, quel rôle elle occupe à droite."


def t_datum(s: Svg, nb: Neighbourhood, eid: str) -> str:
    """Unité de données : un bandeau découpé en champs, chaque champ montrant ce qu'il porte."""
    y = 10
    producers = nb.i(eid, "produces") + nb.i(eid, "encapsulates")
    if producers:
        s.caption(16, y + 12, "produite ou encapsulée par : "
                  + ", ".join(nb.name(p) for p in sorted(set(producers))[:3]))
        y += 24
    fields = nb.fields_of(eid)
    s.caption(16, y + 12, nb.name(eid) + (f" — {_layer(nb, eid)}" if _layer(nb, eid) else ""))
    y += 20
    if fields:
        n = min(len(fields), 6)
        fw = (W - 32) / n
        for i, f in enumerate(fields[:n]):
            bits = nb.attr(f, "size_bits")
            s.box(16 + i * fw, y, fw - 4, 50, nb.name(f), "n-field",
                  sub=(f"{bits} bits" if bits else ""), title=nb.name(f))
        y = s.bottom + 8
        for i, f in enumerate(fields[:n]):
            carried = nb.o(f, "carries")
            if carried:
                s.arrow(16 + i * fw + (fw - 4) / 2, y, 16 + i * fw + (fw - 4) / 2, y + 30, "")
                s.box(16 + i * fw, y + 32, fw - 4, 40, nb.name(carried[0]),
                      f"n-{nb.nature(carried[0])}",
                      shape="tag" if nb.nature(carried[0]) == "identifier" else "rect")
        if len(fields) > n:
            s.note(16, s.bottom + 16, f"et {len(fields) - n} autre(s) champ(s)")
    else:
        s.box(16, y, W - 32, 50, nb.name(eid), "n-datum n-focus", sub=_layer(nb, eid))
        s.note(16, s.bottom + 16, "aucun champ déclaré : la composition de cette unité reste à écrire")
    inner = nb.o(eid, "part_of")
    if inner:
        s.note(16, s.bottom + 16, "fait partie de : " + ", ".join(nb.name(i) for i in inner[:3]))
    return "Une unité de données se lit de gauche à droite, champ par champ ; sous chaque champ, ce qu'il porte."


def t_rule(s: Svg, nb: Neighbourhood, eid: str) -> str:
    """Règle : ce qu'elle encapsule entre à gauche, ce qu'elle produit sort à droite."""
    y = 24
    cx = _center_x(BOX_W + 30)
    inb = nb.o(eid, "encapsulates")[:2]
    outb = nb.o(eid, "produces")[:2]
    s.box(cx, y, BOX_W + 30, BOX_H + 12, nb.name(eid), "n-rule n-focus", sub=_layer(nb, eid))
    mid = y + (BOX_H + 12) / 2
    for i, d in enumerate(inb):
        dy = y + i * (46 + 8)
        s.box(16, dy, BOX_W - 20, 46, nb.name(d), "n-datum")
        s.arrow(16 + BOX_W - 20, dy + 23, cx, mid, "encapsule" if i == 0 else "")
    for i, d in enumerate(outb):
        dy = y + i * (46 + 8)
        s.box(W - BOX_W - 16 + 20, dy, BOX_W - 20, 46, nb.name(d), "n-datum")
        s.arrow(cx + BOX_W + 30, mid, W - BOX_W - 16 + 20, dy + 23, "produit" if i == 0 else "")
    y = s.bottom + GAP_Y
    ops = nb.o(eid, "implements")[:4]
    if ops:
        s.caption(16, y + 12, "met en œuvre")
        y += 22
        wi = (W - 32) / max(1, min(len(ops), 4))
        for i, o in enumerate(ops[:4]):
            s.box(16 + i * wi, y, wi - 8, 44, nb.name(o), "n-operation", shape="round")
    st = nb.o(eid, "uses")
    if st:
        s.note(16, s.bottom + 16, "utilise : " + ", ".join(nb.name(x) for x in st[:4]))
    if not inb and not outb:
        s.note(16, s.bottom + 16, "ni encapsulation ni production déclarée : le rôle de cette règle "
                                  "dans la chaîne n'est pas vérifiable")
    return "Une règle encapsule ce qui entre et produit ce qui sort ; dessous, les mécanismes qu'elle met en œuvre."


def t_operation(s: Svg, nb: Neighbourhood, eid: str) -> str:
    """Opération : entrée à gauche, état consulté au-dessus, sortie à droite, état mis à jour dessous."""
    y = 10
    cx = _center_x(BOX_W + 20)
    consulted = nb.o(eid, "consults")[:2]
    if consulted:
        for i, c in enumerate(consulted):
            s.box(cx + i * 20, y, BOX_W + 20, 40, nb.name(c), "n-state")
        y = s.bottom + 26
    body = y
    s.box(cx, body, BOX_W + 20, BOX_H, nb.name(eid), "n-operation n-focus",
          sub=_layer(nb, eid), shape="round")
    mid = body + BOX_H / 2
    if consulted:
        s.arrow(cx + (BOX_W + 20) / 2, body - 20, cx + (BOX_W + 20) / 2, body, "consulte")
    src = nb.o(eid, "transforms")[:1] + nb.i(eid, "uses")[:1]
    if src:
        s.box(16, body, BOX_W - 20, BOX_H, nb.name(src[0]), f"n-{nb.nature(src[0])}")
        s.arrow(16 + BOX_W - 20, mid, cx, mid, "transforme")
    prod = nb.o(eid, "produces")[:1]
    if prod:
        s.box(W - BOX_W + 4, body, BOX_W - 20, BOX_H, nb.name(prod[0]), "n-datum")
        s.arrow(cx + BOX_W + 20, mid, W - BOX_W + 4, mid, "produit")
    updated = nb.o(eid, "updates")[:2]
    if updated:
        y2 = body + BOX_H + 26
        for i, u in enumerate(updated):
            s.box(cx + i * 20, y2, BOX_W + 20, 40, nb.name(u), "n-state")
        s.arrow(cx + (BOX_W + 20) / 2, body + BOX_H, cx + (BOX_W + 20) / 2, y2, "met à jour")
    trig = nb.i(eid, "triggers")[:3]
    if trig:
        s.note(16, s.bottom + 18, "déclenchée par : " + ", ".join(nb.name(t) for t in trig))
    return ("Un mécanisme se lit toujours pareil : ce qui entre à gauche, la structure consultée "
            "au-dessus, ce qui sort à droite, ce qui est modifié dessous.")


def t_state(s: Svg, nb: Neighbourhood, eid: str) -> str:
    """État : une table à deux colonnes, clé et valeur."""
    y = 10
    s.caption(16, y + 12, nb.name(eid) + (f" — {_layer(nb, eid)}" if _layer(nb, eid) else ""))
    y += 22
    keys = nb.o(eid, "has_key")
    vals = nb.o(eid, "has_value")
    colw = (W - 48) / 2
    s.box(16, y, colw, 34, "clé", "n-th n-state n-focus")
    s.box(32 + colw, y, colw, 34, "valeur", "n-th n-state n-focus")
    y += 34
    rows = max(len(keys), len(vals), 1)
    for r in range(min(rows, 4)):
        k = keys[r] if r < len(keys) else None
        v = vals[r] if r < len(vals) else None
        s.box(16, y, colw, 44, nb.name(k) if k else "—",
              f"n-{nb.nature(k)}" if k else "n-empty",
              shape="tag" if k and nb.nature(k) == "identifier" else "rect")
        s.box(32 + colw, y, colw, 44, nb.name(v) if v else "—",
              f"n-{nb.nature(v)}" if v else "n-empty",
              shape="tag" if v and nb.nature(v) == "identifier" else "rect")
        y += 44
    if not keys or not vals:
        s.note(16, y + 16, "clé ou valeur non déclarée : c'est ce qui empêche de reconnaître le motif "
                           "clé-valeur, et donc de transférer vers un autre domaine")
        y = s.bottom + 4
    writers = nb.i(eid, "updates")
    readers = nb.i(eid, "consults")
    if writers:
        s.note(16, s.bottom + 18, "écrite par : " + ", ".join(nb.name(w) for w in writers[:4]))
    if readers:
        s.note(16, s.bottom + 18, "lue par : " + ", ".join(nb.name(r) for r in readers[:4]))
    return "Une structure se lit comme une table : la clé à gauche, la valeur à droite, qui l'écrit et qui la lit dessous."


def t_quantity(s: Svg, nb: Neighbourhood, eid: str) -> str:
    """Grandeur : une échelle graduée portant l'unité ; ce qu'elle qualifie, comment on la mesure."""
    y = 20
    unit = nb.attr(eid, "unit")
    s.box(16, y, BOX_W + 40, BOX_H, nb.name(eid), "n-quantity n-focus",
          sub=(f"en {unit}" if unit else "unité non déclarée"))
    bx = 16 + BOX_W + 40 + 30
    s.parts.append(f'<line class="n-axis" x1="{bx}" y1="{y + BOX_H / 2}" x2="{W - 24}" '
                   f'y2="{y + BOX_H / 2}" marker-end="url(#n-arrow)"/>')
    for i in range(5):
        gx = bx + i * ((W - 24 - bx) / 5)
        s.parts.append(f'<line class="n-tick" x1="{gx}" y1="{y + BOX_H / 2 - 6}" x2="{gx}" '
                       f'y2="{y + BOX_H / 2 + 6}"/>')
    s.caption(W - 24, y + BOX_H / 2 + 24, unit or "?", anchor="end")
    y = s.bottom + GAP_Y + 10
    q = nb.o(eid, "qualifies")[:3]
    if q:
        s.caption(16, y + 12, "qualifie")
        y += 22
        wi = (W - 32) / max(1, len(q))
        for i, x in enumerate(q):
            s.box(16 + i * wi, y, wi - 8, 44, nb.name(x), f"n-{nb.nature(x)}")
        y = s.bottom + GAP_Y
    meas = nb.o(eid, "measured_by")[:3]
    if meas:
        s.caption(16, y + 12, "se mesure avec : " + ", ".join(nb.name(x) for x in meas))
    else:
        s.note(16, y + 12, "aucune opération de mesure déclarée")
    return "Une grandeur porte une unité et une échelle ; dessous, ce qu'elle qualifie et comment on la mesure."


def t_event(s: Svg, nb: Neighbourhood, eid: str) -> str:
    """Événement : il arrive de l'extérieur, et déclenche quelque chose."""
    y = 24
    cx = 16
    s.arrow(cx, y - 14, cx + 40, y + 22, "")
    s.box(cx + 44, y, BOX_W + 20, 48, nb.name(eid), "n-event n-focus", shape="hex")
    mid = y + 24
    trig = nb.o(eid, "triggers")[:3]
    for i, t in enumerate(trig):
        ty = y + i * (46 + 8)
        s.box(W - BOX_W - 16, ty, BOX_W, 46, nb.name(t), f"n-{nb.nature(t)}",
              shape="round" if nb.nature(t) == "operation" else "hex")
        s.arrow(cx + 44 + BOX_W + 20, mid, W - BOX_W - 16, ty + 23, "déclenche" if i == 0 else "")
    y = s.bottom + GAP_Y
    causes = nb.o(eid, "causes")[:3]
    if causes:
        s.caption(16, y + 12, "provoque : " + ", ".join(nb.name(c) for c in causes))
        y = s.bottom + GAP_Y
    caused = nb.i(eid, "causes")[:3]
    if caused:
        s.caption(16, y + 12, "provoqué par : " + ", ".join(nb.name(c) for c in caused))
    if not trig and not causes:
        s.note(16, s.bottom + 18, "cet événement ne déclenche rien de déclaré : son effet reste à écrire")
    return "Un événement arrive de l'extérieur, à gauche, et déclenche ce qui est à droite."


def t_role(s: Svg, nb: Neighbourhood, eid: str) -> str:
    """Rôle : une position dans un échange, tenue par des entités."""
    y = 16
    slot_w = BOX_W + 20
    left = 16
    right = W - slot_w - 16
    s.box(left, y, slot_w, BOX_H, nb.name(eid), "n-role n-focus", shape="slot")
    s.box(right, y, slot_w, BOX_H, "l'autre position", "n-role n-faint", shape="slot")
    s.arrow(left + slot_w, y + BOX_H / 2 - 8, right, y + BOX_H / 2 - 8, "échange", curve=-18)
    s.arrow(right, y + BOX_H / 2 + 8, left + slot_w, y + BOX_H / 2 + 8, "", curve=18)
    y = s.bottom + GAP_Y + 10
    holders = nb.i(eid, "occupies")[:4]
    if holders:
        s.caption(16, y + 12, "tenue par")
        y += 22
        wi = (W - 32) / max(1, len(holders))
        for i, h in enumerate(holders):
            s.box(16 + i * wi, y, wi - 8, 44, nb.name(h), f"n-{nb.nature(h)}")
    else:
        s.note(16, y + 12, "aucune entité déclarée dans ce rôle")
    return "Un rôle est une position dans un échange, pas une chose : dessous, qui peut la tenir."


TEMPLATES = {
    "identifier": t_identifier,
    "entity": t_entity,
    "datum": t_datum,
    "rule": t_rule,
    "operation": t_operation,
    "state": t_state,
    "quantity": t_quantity,
    "event": t_event,
    "role": t_role,
}


def t_composition(s: Svg, nb: Neighbourhood, eid: str) -> str:
    """Composition : un assemblage, ses parties nommées par leur rôle."""
    e = nb.m.entities[eid]
    s.caption(16, 22, nb.name(eid))
    parts = list(e.parts.items()) or [(None, p) for p in nb.i(eid, "part_of")]
    y = 32
    wi = (W - 32) / max(1, min(len(parts), 4))
    for i, (role, pid) in enumerate(parts[:4]):
        s.box(16 + i * wi, y, wi - 8, 52, nb.name(pid), f"n-{nb.nature(pid)}",
              sub=(role or ""))
    if len(parts) > 4:
        s.note(16, s.bottom + 18, f"et {len(parts) - 4} autre(s) partie(s)")
    if not parts:
        s.note(16, y + 16, "aucune partie déclarée")
    return "Une composition montre ses parties, chacune sous le nom de son rôle dans l'assemblage."


def render_notion(m: Model, eid: str, nb: Neighbourhood | None = None) -> tuple[str, str]:
    """Rend le schéma normalisé d'une notion. Retourne (svg, légende de lecture)."""
    nb = nb or Neighbourhood(m)
    e = m.entities.get(eid)
    if e is None:
        raise KeyError(eid)
    s = Svg()
    fn = t_composition if e.kind == "composition" else TEMPLATES.get(e.nature or "")
    nat = e.nature or e.kind
    if fn is None:
        s.box(_center_x(), 16, BOX_W, BOX_H, nb.name(eid), f"n-{nat} n-focus")
        return s.render(nb.name(eid)), ""
    legend = fn(s, nb, eid)
    # Le dessin entier porte la nature de la notion : c'est ce qui permet à la
    # feuille de style de donner la même couleur à toutes les notions d'une nature,
    # et de reconnaître une nature au premier regard.
    s.parts.insert(0, f'<g class="n-diagram n-{nat}">')
    s.parts.append("</g>")
    return s.render(f"{nb.name(eid)} — schéma de {nat}"), legend


# ------------------------------------------------------------------ motifs et occurrences
def _pattern_positions(p) -> dict:
    """Place les variables d'un motif sur une grille déterministe (ordre de déclaration)."""
    vs = list(p.vars)
    pos = {}
    cols = 2 if len(vs) <= 2 else 3
    for i, v in enumerate(vs):
        r, c = divmod(i, cols)
        cw = (W - 32) / cols
        pos[v] = (16 + c * cw, 24 + r * (BOX_H + 44), cw - 20)
    return pos


def render_pattern(m: Model, pid: str, bindings: dict | None = None,
                   nb: Neighbourhood | None = None, title: str | None = None) -> str:
    """Dessine un motif. Avec des liaisons, dessine la MÊME forme remplie par des notions.

    C'est la clé du transfert : deux occurrences du même motif doivent produire
    deux dessins superposables, variable par variable.
    """
    nb = nb or Neighbourhood(m)
    p = m.patterns[pid]
    s = Svg()
    pos = _pattern_positions(p)
    s.caption(16, 14, title if title is not None else p.label)
    for v, (x, y, w) in pos.items():
        if bindings and v in bindings:
            eid = bindings[v]
            s.box(x, y, w, BOX_H, nb.name(eid), f"n-{nb.nature(eid)} n-bound",
                  sub=f"{v} · {p.vars[v]}",
                  shape="tag" if nb.nature(eid) == "identifier" else "rect")
        else:
            s.box(x, y, w, BOX_H, v, f"n-{p.vars[v]} n-var", sub=p.vars[v], shape="slot")
    for (a, rel, b, _) in p.edges:
        if a not in pos or b not in pos:
            continue
        ax, ay, aw = pos[a]
        bx, by, bw = pos[b]
        label = m.relations[rel].label if rel in m.relations else rel
        if abs(ay - by) < 1:  # même rangée : flèche horizontale
            if ax < bx:
                s.arrow(ax + aw, ay + BOX_H / 2, bx, by + BOX_H / 2, label)
            else:
                s.arrow(ax, ay + BOX_H / 2, bx + bw, by + BOX_H / 2, label)
        else:
            s.arrow(ax + aw / 2, ay + BOX_H, bx + bw / 2, by, label, curve=10)
    return s.render(f"motif {p.label}")


def render_machine(m: Model, machine, nb: Neighbourhood | None = None) -> str:
    """Automate : états en colonnes selon leur distance à l'état initial."""
    nb = nb or Neighbourhood(m)
    out = defaultdict(list)
    states = []
    for t in machine.transitions:
        out[t["src"]].append(t)
        for k in ("src", "dst"):
            if t[k] not in states:
                states.append(t[k])
    if machine.initial and machine.initial not in states:
        states.insert(0, machine.initial)
    # profondeur depuis l'état initial, par parcours en largeur
    depth = {machine.initial: 0} if machine.initial else {}
    frontier = [machine.initial] if machine.initial else []
    while frontier:
        nxt = []
        for x in frontier:
            for t in out[x]:
                if t["dst"] not in depth:
                    depth[t["dst"]] = depth[x] + 1
                    nxt.append(t["dst"])
        frontier = nxt
    for st in states:
        depth.setdefault(st, max(depth.values(), default=0) + 1)
    rows = defaultdict(list)
    for st in states:
        rows[depth[st]].append(st)
    s = Svg()
    pos = {}
    y = 24
    for d in sorted(rows):
        line = rows[d]
        cw = (W - 32) / len(line)
        for i, st in enumerate(line):
            x = 16 + i * cw
            w = min(cw - 12, 150)
            cls = "n-state n-focus" if st == machine.initial else "n-state"
            if st in machine.finals:
                cls += " n-final"
            s.box(x, y, w, 40, st, cls)
            pos[st] = (x, y, w)
        y += 40 + 52
    for t in machine.transitions:
        if t["src"] not in pos or t["dst"] not in pos:
            continue
        ax, ay, aw = pos[t["src"]]
        bx, by, bw = pos[t["dst"]]
        lbl = nb.name(t["event"])
        if t["guard"]:
            lbl += f" [{t['guard']}]"
        if t["action"]:
            lbl += f" / {t['action']}"
        if ay == by:
            s.arrow(ax + aw, ay + 20, bx, by + 20, lbl, curve=-24)
        elif by > ay:
            s.arrow(ax + aw / 2, ay + 40, bx + bw / 2, by, lbl)
        else:  # retour en arrière : courbe marquée
            s.arrow(ax + aw / 2, ay, bx + bw / 2, by + 40, lbl, dashed=True, curve=-30)
    return s.render(f"automate {machine.id}")

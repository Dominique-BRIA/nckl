"""Analyse lexicale et syntaxique de NCKL -> liste de Decl (avec numéros de ligne)."""
from __future__ import annotations

from pathlib import Path

from lark import Lark, Token, Tree
from lark.exceptions import UnexpectedCharacters, UnexpectedEOF, UnexpectedInput, UnexpectedToken

from .ast import Call, Decl, Ident, Item, SRef, State, Str
from .diag import Diags

_GRAMMAR = (Path(__file__).parent / "grammar.lark").read_text(encoding="utf-8")
_LARK = Lark(_GRAMMAR, parser="lalr", propagate_positions=True, maybe_placeholders=False)

_TOKEN_NAMES = {
    "ID": "un identifiant",
    "STATE": "un nom en MAJUSCULES",
    "STRING": "une chaîne entre guillemets",
    "INT": "un entier",
    "KIND": "un type d'alignement (~analogous, ~equivalent, ~specializes, ~uses)",
    "LBRACE": "« { »",
    "RBRACE": "« } »",
    "COLON": "« : »",
    "EQUAL": "« = »",
    "RSQB": "« ] »",
    "RPAR": "« ) »",
    "COMMA": "« , »",
}


def _line(node) -> int:
    meta = getattr(node, "meta", None)
    if meta is not None and not getattr(meta, "empty", True):
        return meta.line
    if isinstance(node, Token):
        return node.line or 0
    return 0


def _unescape(raw: str) -> str:
    s = raw[1:-1]
    return s.replace('\\"', '"').replace("\\n", "\n").replace("\\\\", "\\")


def _val(n):
    if isinstance(n, Token):
        if n.type == "ID":
            return Ident(str(n))
        if n.type == "STATE":
            return State(str(n))
        if n.type == "STRING":
            return Str(_unescape(str(n)))
        if n.type == "INT":
            return int(n)
        return str(n)
    t = str(n.data)
    c = n.children
    if t == "v_str":
        return Str(_unescape(str(c[0])))
    if t == "v_int":
        return int(c[0])
    if t == "v_true":
        return True
    if t == "v_false":
        return False
    if t == "v_id":
        return Ident(str(c[0]))
    if t == "v_state":
        return State(str(c[0]))
    if t == "v_sref":
        return SRef(str(c[0]), _unescape(str(c[1])))
    if t == "v_call":
        return Call(str(c[0]), tuple(_val(x) for x in c[1:]))
    if t == "list":
        return [_val(x) for x in c]
    if t == "map":
        return {str(e.children[0]): _val(e.children[1]) for e in c}
    if t == "id_list":
        return [Ident(str(x)) for x in c]
    raise ValueError(f"nœud de valeur inattendu : {t}")


def _item(n) -> Item:
    t = str(n.data)
    c = n.children
    ln = _line(n)
    if t == "field":
        return Item("field", str(c[0]), _val(c[1]), ln)
    if t == "attr_assign":
        return Item("attr", str(c[0]), _val(c[1]), ln)
    if t == "link":
        return Item("link", str(c[0]), [str(x) for x in c[1].children], ln)
    if t == "edge":
        return Item("edge", str(c[1]), (str(c[0]), str(c[2])), ln)
    if t == "binding":
        return Item("binding", str(c[0]), str(c[1]), ln)
    if t == "transition":
        guard = action = None
        for x in c[2:-1]:
            if isinstance(x, Tree) and str(x.data) == "guard":
                guard = _unescape(str(x.children[0]))
            elif isinstance(x, Tree) and str(x.data) == "action":
                action = _unescape(str(x.children[0]))
        return Item(
            "transition",
            None,
            {"src": str(c[0]), "event": str(c[1]), "guard": guard, "action": action, "dst": str(c[-1])},
            ln,
        )
    raise ValueError(f"élément inattendu : {t}")


def _decl(n, file: str) -> Decl:
    t = str(n.data)
    c = n.children
    ln = _line(n)
    if t in ("nature_decl", "domain_decl"):
        return Decl(t[:-5], str(c[0]), ln, file, label=_val(c[1]))
    if t == "family_decl":
        return Decl("family", str(c[0]), ln, file, label=_val(c[2]), parent=str(c[1]),
                    items=[_item(x) for x in c[3:]])
    if t == "relation_decl":
        return Decl("relation", str(c[0]), ln, file, label=_val(c[1]), items=[_item(x) for x in c[2:]])
    if t == "notion_decl":
        return Decl("notion", str(c[0]), ln, file, parent=str(c[1]), items=[_item(x) for x in c[2:]])
    if t == "composition_decl":
        return Decl("composition", str(c[0]), ln, file, items=[_item(x) for x in c[1:]])
    if t == "source_decl":
        return Decl("source", str(c[0]), ln, file, items=[_item(x) for x in c[1:]])
    if t == "prereq_decl":
        return Decl("prereq", None, ln, file, extra={"before": str(c[0]), "after": str(c[1])},
                    items=[_item(x) for x in c[2:]])
    if t == "pattern_decl":
        return Decl("pattern", str(c[0]), ln, file, label=_val(c[1]), items=[_item(x) for x in c[2:]])
    if t == "occurs_decl":
        return Decl("occurs", None, ln, file, extra={"pattern": str(c[0])},
                    items=[_item(x) for x in c[1:]])
    if t == "align_decl":
        kind = str(c[1])[1:]
        rest = c[3:]
        via = None
        fields = []
        for x in rest:
            if isinstance(x, Token):
                via = str(x)
            else:
                fields.append(_item(x))
        return Decl("align", None, ln, file, extra={"left": str(c[0]), "kind": kind,
                                                       "right": str(c[2]), "via": via}, items=fields)
    if t == "machine_decl":
        return Decl("machine", str(c[0]), ln, file, extra={"for": str(c[1])},
                    items=[_item(x) for x in c[2:]])
    if t == "homonym_decl":
        return Decl("homonym", None, ln, file, extra={"ids": [str(x) for x in c[0].children]},
                    items=[_item(x) for x in c[1:]])
    if t == "tags_decl":
        return Decl("tags", None, ln, file, extra={"tags": [str(x) for x in c[0].children]})
    if t == "course_decl":
        # Les séances sont des sous-déclarations : on les sort des items pour que
        # le modèle garde l'ordre d'exposition, qui est l'information principale
        # d'un cours.
        items, seances = [], []
        for x in c[2:]:
            if isinstance(x, Tree) and str(x.data) == "session_decl":
                seances.append(_session(x, file))
            else:
                items.append(_item(x))
        return Decl("course", str(c[0]), ln, file, label=_val(c[1]),
                    items=items, extra={"seances": seances})
    raise ValueError(f"déclaration inattendue : {t}")


def _session(n, file: str) -> Decl:
    c = n.children
    items, scenes = [], []
    for x in c[1:]:
        if isinstance(x, Tree) and str(x.data) == "scene_decl":
            sc = x.children
            scenes.append(Decl("scene", None, _line(x), file, label=_val(sc[0]),
                               items=[_item(y) for y in sc[1:]]))
        else:
            items.append(_item(x))
    return Decl("session", None, _line(n), file, label=_val(c[0]),
                items=items, extra={"scenes": scenes})


def _expected_msg(expected) -> str:
    names = []
    for e in sorted(expected):
        names.append(_TOKEN_NAMES.get(e, e.strip('"') if e.startswith("__") else e))
    shown = ", ".join(names[:6]) + (" …" if len(names) > 6 else "")
    return shown


def parse_text(text: str, file: str, diags: Diags) -> list[Decl]:
    try:
        tree = _LARK.parse(text)
    except UnexpectedCharacters as e:
        diags.err("E001", f"caractère inattendu « {e.char} » (colonne {e.column}).", file, e.line)
        return []
    except UnexpectedToken as e:
        tok = e.token
        got = "fin de fichier" if tok.type == "$END" else f"« {tok} »"
        diags.err("E001", f"syntaxe invalide : {got} inattendu ; attendu : {_expected_msg(e.expected)}.",
                  file, tok.line or 0)
        return []
    except UnexpectedEOF:
        diags.err("E001", "fin de fichier inattendue (accolade ou crochet non fermé ?).", file,
                  text.count("\n") + 1)
        return []
    except UnexpectedInput as e:  # filet de sécurité
        diags.err("E001", f"syntaxe invalide : {e}", file, getattr(e, "line", 0))
        return []
    return [_decl(n, file) for n in tree.children]


def parse_file(path: Path, diags: Diags) -> list[Decl]:
    return parse_text(Path(path).read_text(encoding="utf-8"), str(path), diags)

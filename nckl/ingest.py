"""Ingestion d'un cours : du PDF aux notions proposées (lot 5).

La chaîne va du moins cher au plus cher, et s'arrête dès qu'elle a compris :

1. extraction du texte et de sa structure — gratuit ;
2. appariement lexical sur les noms et alias déjà dans la base. Plus le corpus
   grandit, plus cette étape suffit seule : c'est le cliquet qui fait baisser la
   facture d'IA au fil du temps ;
3. règles d'écriture : quelques dizaines de tournures couvrent l'essentiel d'un
   cours de réseau ;
4. IA **seulement** sur ce que les étapes précédentes n'ont pas tranché, derrière
   une interface de fournisseur et sous plafond d'appels (voir `nckl/ai.py`) ;
5. validation automatique : une proposition qui ne compile pas n'est pas proposée ;
6. relecture humaine : l'écran produit par `--revue`.

Rien de ce qui sort d'ici n'est `validated` : une IA, comme une règle, ne produit
que du `proposed` (décision D8). La validation reste un geste humain.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from .checks import norm_label
from .compiler import collect, compile_files
from .model import Model

LAYERS = {
    "physique": "physical", "liaison": "link", "réseau": "network", "reseau": "network",
    "transport": "transport", "application": "application",
}
# Une famille par indice textuel. Le domaine est donné en ligne de commande ;
# la famille se déduit du mot qui qualifie la notion dans la phrase.
FAMILY_HINTS = [
    (r"\b(protocole|norme|standard)\b", "protocol"),
    (r"\b(adresse|identifiant|num[ée]ro de port)\b", "identifier"),
    (r"\b(trame|paquet|segment|datagramme|message|en-?t[êe]te|unit[ée] de donn[ée]es|pdu)\b",
     "data_unit"),
    (r"\b(table|cache|file d'attente|tampon|m[ée]moire|base)\b", "structure"),
    (r"\b(m[ée]canisme|algorithme|proc[ée]dure|op[ée]ration|calcul)\b", "mechanism"),
    (r"\b(d[ée]bit|latence|gigue|taux|bande passante|temps|grandeur|mesure|taille|"
     r"dur[ée]e|puissance|longueur|nombre de)\b", "property"),
    (r"\b(panne|perte|collision|congestion|erreur|expiration|incident)\b", "event"),
    (r"\b(client|serveur|[ée]metteur|r[ée]cepteur|initiateur|r[ôo]le|agent|"
     r"g[ée]rant|manager|position)\b", "role"),
    (r"\b(commutateur|routeur|[ée]quipement|h[ôo]te|machine|interface|carte|"
     r"personne|ordinateur|station|outil|logiciel|collecteur|centre|sonde|"
     r"plateforme|entit[ée])\b", "actor"),
    # --- vocabulaire de l'administration réseau (support 4GI 2026). Les règles
    # d'un domaine se règlent par domaine : c'est prévu, et c'est ce qui fait
    # baisser le recours à l'IA cours après cours.
    (r"\b(technique|m[ée]thode|action|analyse|approche|proc[ée]d[ée]|processus|"
     r"d[ée]marche)\b", "mechanism"),
    (r"\b(principe|politique|obligation|exigence|r[èe]gle)\b", "policy"),
    (r"\b(langage|notation|sp[ée]cification|brique|jeu de)\b", "protocol"),
    (r"\b(architecture|cadre|infrastructure|mod[èe]le)\b", "architecture"),
    (r"\b(consortium|organisme|association|comit[ée])\b", "organisation"),
    (r"\b(pratique|usage|discipline|posture)\b", "practice"),
    (r"\b(co[ûu]t|compteur|indicateur|m[ée]trique|signal)\b", "property"),
    (r"\b(domaine|p[ée]rim[èe]tre|zone)\b", "network"),
]


# ------------------------------------------------------------------ extraction
def extract_text(path: Path) -> list[tuple[int, str]]:
    """Retourne [(page, texte)]. PDF via pypdf ; sinon le fichier est lu tel quel."""
    path = Path(path)
    if path.suffix.lower() != ".pdf":
        return [(1, path.read_text(encoding="utf-8", errors="replace"))]
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - dépend de l'environnement
        raise SystemExit(
            "Lire un PDF demande pypdf : pip install pypdf (ou donnez un .txt)") from exc
    reader = PdfReader(str(path))
    return [(i, (p.extract_text() or "")) for i, p in enumerate(reader.pages, 1)]


def clean(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = text.replace("­", "").replace("ﬁ", "fi").replace("ﬂ", "fl")
    text = re.sub(r"-\n(?=[a-zà-ÿ])", "", text)      # césures de fin de ligne
    text = re.sub(r"[ \t]*\n[ \t]*", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


SENT = re.compile(r"(?<=[.;:!?])\s+(?=[A-ZÀ-Ý0-9])")
ENDS_SENTENCE = re.compile(r"[.;:!?»)]\s*$")
STARTS_UPPER = re.compile(r"^[A-ZÀ-Ý0-9]")


def paragraphs(text: str) -> list[str]:
    """Recolle les lignes en paragraphes.

    Un PDF ne donne pas de ligne vide entre les paragraphes : il donne une ligne
    par ligne imprimée. Sans ce recollage, le titre du chapitre reste collé à la
    première phrase et aucune définition n'est plus reconnue.

    La règle : on continue le paragraphe tant que la ligne suivante commence en
    minuscule et que la précédente ne se termine pas par une ponctuation de fin.
    Une ligne qui commence par une majuscule après une ligne sans ponctuation
    est un titre ou une nouvelle phrase, donc une coupure. Quand le doute
    subsiste, on coupe : un passage trop court fait perdre une proposition,
    un passage mal collé en fabrique une fausse.
    """
    out, cur = [], []
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            if cur:
                out.append(" ".join(cur))
                cur = []
            continue
        if cur and not ENDS_SENTENCE.search(cur[-1]) and not STARTS_UPPER.match(line):
            cur.append(line)
            continue
        if cur:
            out.append(" ".join(cur))
        cur = [line]
    if cur:
        out.append(" ".join(cur))
    return out


def passages(pages: list[tuple[int, str]]) -> list[dict]:
    """Découpe en phrases, en gardant la page : c'est le localisateur de la source."""
    out = []
    for page, raw in pages:
        for block in paragraphs(clean(raw)):
            block = " ".join(block.split())
            if len(block) < 25:
                continue
            for s in SENT.split(block):
                s = s.strip()
                if 25 <= len(s) <= 400:
                    out.append({"page": page, "text": s})
    return out


# ------------------------------------------------------------------ propositions
@dataclass
class Proposal:
    kind: str                  # notion | relation | attribut | mention
    nckl: str                  # ce qui serait écrit dans le fichier
    label: str                 # nom lisible
    why: str                   # la règle qui a décidé
    page: int
    quote: str
    confidence: str            # haute | moyenne | basse
    nid: str = ""
    accepted: bool = True
    rejected_reason: str = ""
    tags: list = field(default_factory=list)


#  NFKD ne décompose pas les ligatures : « Nœud » donnerait « n_ud ».
LIGATURES = {"œ": "oe", "Œ": "OE", "æ": "ae", "Æ": "AE", "ß": "ss", "ﬀ": "ff"}


def slug(label: str) -> str:
    s = "".join(LIGATURES.get(c, c) for c in label)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_").lower()
    return re.sub(r"_+", "_", s)[:40] or "notion"


class Ingestor:
    def __init__(self, m: Model, domain: str, source: str):
        self.m = m
        self.domain = domain
        self.source = source
        self.families = {f.id.split(".", 1)[1]: f for f in m.families.values()
                         if f.domain == domain}
        # index lexical des notions déjà connues : nom et alias
        self.known: dict[str, str] = {}
        for eid, e in m.entities.items():
            for lab in [e.name] + list(e.aliases):
                if lab:
                    self.known.setdefault(norm_label(lab), eid)
        self.seen_new: dict[str, str] = {}

    # -------------------------------------------------------------- étape 2
    def match_known(self, text: str) -> list[str]:
        """Notions déjà dans la base citées par ce passage. Rien à proposer, sauf la source."""
        n = norm_label(text)
        found = []
        for lab, eid in self.known.items():
            if len(lab) < 4:
                continue
            if re.search(r"(?<![a-z0-9])" + re.escape(lab) + r"(?![a-z0-9])", n):
                found.append(eid)
        return sorted(set(found))

    # -------------------------------------------------------------- étape 3
    # Le nom peut être suivi d'un développement entre parenthèses : « Le VLAN
    # (Virtual Local Area Network) est… ». Sans cela toute la phrase est perdue.
    DEFN = re.compile(
        r"^(?P<name>[A-ZÀ-Ý][\w''\-\.]*(?:\s+[\w''\-\.]+){0,4})"
        r"(?:\s*\((?P<paren>[^)]{3,80})\))?\s+"
        r"(?:est|désigne|correspond à|consiste en)\s+(?P<rest>.{15,300})$")
    # Articles en tête : « Le commutateur » doit devenir « Commutateur », sinon
    # l'identifiant porte l'article et la notion déjà écrite n'est pas reconnue.
    ARTICLE = re.compile(r"^(?:l[ae]s?|l'|un[e]?|des|du|de\s+l[ae']?|au[x]?)\s*", re.I)
    BITS = re.compile(r"(?P<bits>\d{1,4})\s*bits?")
    ACRO = re.compile(r"\b(?P<acr>[A-Z]{2,6})\b\s*\((?P<long>[^)]{4,80})\)")
    FIELD = re.compile(
        r"\b(?:le\s+)?champ\s+«?\s*(?P<f>[\w''\-\. ]{2,40}?)\s*»?\s+"
        r"(?:contient|porte|indique|donne)\s+(?P<what>.{5,120})", re.I)

    # Mots de genre que les cours collent devant un nom : « le protocole STP »,
    # « l'adresse MAC », « le mécanisme de reprise ». On les retire POUR LA
    # COMPARAISON seulement, jamais pour nommer : « table de commutation » est
    # un vrai nom, dont « table » fait partie.
    GENUS = ("protocole", "adresse", "table", "cache", "champ", "mecanisme",
             "norme", "service", "message", "unite", "mode")

    def already_known(self, name: str) -> bool:
        n = norm_label(name)
        if n in self.known:
            return True
        mots = n.split()
        if len(mots) > 1 and mots[0] in self.GENUS:
            return " ".join(mots[1:]) in self.known
        return False

    def _hint(self, text: str) -> str | None:
        low = norm_label(text)
        for rx, fam in FAMILY_HINTS:
            if re.search(rx, low) and fam in self.families:
                return fam
        return None

    def family_for(self, name: str, rest: str) -> str | None:
        """La famille vient du GENRE, pas de la phrase entière.

        « L'inondation est un mécanisme qui consiste à recopier une trame… » :
        chercher dans toute la phrase trouve « trame » et conclut « unité de
        données ». Le mot qui décide est celui qui suit « est un » — le genre.
        On regarde donc le genre d'abord, puis le nom, puis le reste en dernier
        recours.
        """
        # Trois mots, pas six : « une table qui associe chaque adresse MAC »
        # contient « adresse » et conclurait « identifiant ». Et pas de repli sur
        # la phrase entière : mieux vaut déclarer le passage ambigu que produire
        # une famille fausse qui a l'air sûre.
        genus = " ".join(rest.split()[:3])
        for candidate in (genus, name):
            fam = self._hint(candidate)
            if fam:
                return fam
        return None

    # « Ce mécanisme consiste à… » reprend une notion déjà nommée plus haut : la
    # phrase est une définition, mais son sujet est un renvoi, pas un nom.
    DEICTIC = re.compile(r"^(ce|cet|cette|ces|celui|celle|ceux|celles|il|elle|ils|elles|"
                         r"on|cela|ceci|leur|son|sa|ses|notre|votre|chaque|tel|telle)\b",
                         re.I)

    def is_nameable(self, name: str) -> bool:
        """Un renvoi n'est pas un nom, et un nom doit contenir des lettres."""
        if len(name) < 3:
            return False
        n = norm_label(name)
        if self.DEICTIC.match(n):
            return False
        return bool(re.search(r"[a-z0-9]", n))

    @classmethod
    def strip_article(cls, s: str) -> str:
        out = cls.ARTICLE.sub("", s.strip()).strip()
        return out or s.strip()

    @classmethod
    def as_name(cls, s: str) -> str:
        """Nom canonique : sans article, et avec une majuscule initiale."""
        out = cls.strip_article(s)
        return (out[0].upper() + out[1:]) if out else out

    def layer_for(self, text: str) -> list[str]:
        low = norm_label(text)
        out = []
        for word, code in LAYERS.items():
            if re.search(r"couche\s+(?:\w+\s+){0,2}" + word, low):
                out.append(code)
        return sorted(set(out))

    def propose_from(self, p: dict) -> list[Proposal]:
        text, page = p["text"], p["page"]
        out: list[Proposal] = []

        known = self.match_known(text)
        if known:
            out.append(Proposal(
                "mention", "", ", ".join(known),
                "le passage cite des notions déjà écrites : il sert de source, pas de nouvelle notion",
                page, text, "haute", tags=known))

        # Les champs décrits se repèrent indépendamment d'une définition : la
        # phrase « Le champ X porte Y » n'est pas une définition de X.
        for fm in self.FIELD.finditer(text):
            out.append(Proposal(
                "ambigu", "", self.as_name(fm.group("f").strip()),
                "un champ est décrit : à rattacher à son unité de données à la main "
                "(grain « field » et relation « part_of »)",
                page, text, "basse"))

        m = self.DEFN.match(text)
        if not m:
            return out
        name = self.as_name(m.group("name").strip(" .,;:"))
        rest = m.group("rest").strip()
        if self.already_known(name):
            return out                    # déjà écrite : ne pas la redéclarer
        if not self.is_nameable(name):
            return out

        fam = self.family_for(name, rest)
        if fam is None:
            out.append(Proposal(
                "ambigu", "", name,
                "une définition est reconnue mais aucune famille ne se déduit du genre "
                "(« est un … ») : c'est exactement le cas où un fournisseur d'IA sert",
                page, text, "basse"))
            return out

        nid = f"{self.domain}.{slug(name)}"
        if nid in self.m.entities or nid in self.seen_new:
            return out
        self.seen_new[nid] = name

        lines = [f"NOTION {nid} : {self.domain}.{fam} {{",
                 f'  name: "{name}"',
                 f'  definition: "{self._sentence(rest)}"']
        conf = "moyenne"
        bits = self.BITS.search(text)
        if bits and "size_bits" in self.families[fam].attrs:
            lines.append(f"  size_bits = {bits.group('bits')}")
            conf = "haute"
        layers = self.layer_for(text)
        if layers and "layer" in self.families[fam].attrs:
            lines.append("  layer = [" + ", ".join(layers) + "]")
            conf = "haute"
        aliases = []
        if m.group("paren"):
            aliases.append(m.group("paren").strip())
        acro = self.ACRO.search(text)
        if acro and norm_label(acro.group("acr")) != norm_label(name):
            aliases.append(acro.group("acr"))
        aliases = [a for a in dict.fromkeys(aliases) if norm_label(a) != norm_label(name)]
        if aliases:
            lines.append("  alias: [" + ", ".join(f'"{a}"' for a in aliases) + "]")
        lines.append(f'  source: [{self.source}@"page {page}"]')
        lines.append("  status: proposed")
        lines.append("}")
        out.append(Proposal(
            "notion", "\n".join(lines), name,
            f"définition reconnue, famille « {self.families[fam].label} » déduite du vocabulaire",
            page, text, conf, nid=nid))
        return out

    @classmethod
    def _sentence(cls, rest: str) -> str:
        """La définition reprend le genre, sans son article, et commence par une majuscule."""
        s = " ".join(rest.split()).rstrip(" .;:").replace('"', "'")
        s = cls.strip_article(s)
        if s:
            s = s[0].upper() + s[1:]
        return (s[:297] + "…") if len(s) > 300 else s + "."

    # Beaucoup de supports marquent leurs définitions : « [DEF] Définition : X ».
    # C'est le signal le moins cher et le plus fiable qui existe — bien meilleur
    # que deviner sur la tournure d'une phrase. On le lit au niveau de la PAGE,
    # parce que le marqueur et le nom tombent souvent sur deux lignes.
    MARKED = re.compile(
        r"\[DEF\]\s*D[ée]finition\s*:\s*\n?(?P<name>[^\n]{2,80})\n(?P<rest>[^\n]{15,400})")

    def marked_definitions(self, pages: list[tuple[int, str]]) -> list[Proposal]:
        out = []
        for page, raw in pages:
            for m in self.MARKED.finditer(clean(raw)):
                brut = m.group("name").strip(" .,;:")
                rest = m.group("rest").strip()
                name, aliases = self._split_gloss(brut)
                if not self.is_nameable(name) or self.already_known(name):
                    continue
                fam = self.family_for(name, rest) or self.family_for(name, brut)
                if fam is None:
                    out.append(Proposal(
                        "ambigu", "", name,
                        "définition explicitement marquée dans le support, mais aucune "
                        "famille ne se déduit du texte : c'est le cas où un fournisseur "
                        "d'IA sert, ou bien une minute de votre temps",
                        page, f"{brut} — {rest}", "basse", tags=["marque"]))
                    continue
                nid = f"{self.domain}.{slug(name)}"
                if nid in self.m.entities or nid in self.seen_new:
                    continue
                self.seen_new[nid] = name
                lines = [f"NOTION {nid} : {self.domain}.{fam} {{",
                         f'  name: "{self.as_name(name)}"',
                         f'  definition: "{self._sentence(rest)}"']
                bits = self.BITS.search(rest)
                if bits and "size_bits" in self.families[fam].attrs:
                    lines.append(f"  size_bits = {bits.group('bits')}")
                layers = self.layer_for(rest)
                if layers and "layer" in self.families[fam].attrs:
                    lines.append("  layer = [" + ", ".join(layers) + "]")
                if aliases:
                    lines.append("  alias: [" + ", ".join(f'"{a}"' for a in aliases) + "]")
                lines.append(f'  source: [{self.source}@"page {page}"]')
                lines.append("  status: proposed")
                lines.append("}")
                out.append(Proposal(
                    "notion", "\n".join(lines), self.as_name(name),
                    f"définition marquée « [DEF] » dans le support, famille "
                    f"« {self.families[fam].label} » déduite du texte",
                    page, f"{brut} — {rest}", "haute", nid=nid, tags=["marque"]))
        return out

    @staticmethod
    def _split_gloss(brut: str) -> tuple:
        """« MIB – Management Information Base » → nom court + alias développé."""
        aliases = []
        par = re.match(r"^(?P<n>[^(]{2,60})\((?P<a>[^)]{3,70})\)\s*$", brut)
        if par:
            brut, aliases = par.group("n").strip(), [par.group("a").strip()]
        for sep in (" – ", " — ", " - ", " : "):
            if sep in brut:
                gauche, droite = brut.split(sep, 1)
                if 2 <= len(gauche.strip()) <= 30:
                    return gauche.strip(), aliases + [droite.strip()]
        return brut.strip(), aliases

    def run(self, ps: list[dict]) -> list[Proposal]:
        out = []
        for p in ps:
            out += self.propose_from(p)
        return out


# ------------------------------------------------------------------ étape 5
def validate(proposals: list[Proposal], base_paths, workdir: Path) -> tuple[list, dict]:
    """Compile la base augmentée des propositions. Ce qui casse n'est pas proposé.

    On retire une proposition à la fois tant qu'il reste des erreurs : c'est lent
    mais sûr, et le nombre de propositions d'un cours reste petit.
    """
    workdir.mkdir(parents=True, exist_ok=True)
    keep = [p for p in proposals if p.kind == "notion"]
    base = collect(base_paths)
    rounds = 0
    while True:
        rounds += 1
        f = workdir / "propositions.nckl"
        f.write_text("\n\n".join(p.nckl for p in keep) + "\n", encoding="utf-8")
        res = compile_files(base + [f], run_shacl_stage=False)
        errs = [d for d in res.diags.errors if str(d.file) == str(f)]
        foreign = [d for d in res.diags.errors if str(d.file) != str(f)]
        if not errs:
            return keep, {"tours": rounds, "erreurs_hors_propositions": len(foreign)}
        bad_ids = {d.entity for d in errs if d.entity}
        bad_lines = {d.line for d in errs}
        removed = []
        for p in keep:
            if p.nid in bad_ids:
                p.accepted = False
                p.rejected_reason = next(
                    (d.msg for d in errs if d.entity == p.nid), "ne compile pas")
                removed.append(p)
        if not removed:  # erreur non rattachée à une notion : on coupe large
            for p in keep:
                if any(l in bad_lines for l in range(1, 2)):
                    pass
            keep = keep[:-1] if keep else []
            if not keep:
                return [], {"tours": rounds, "erreurs_hors_propositions": len(foreign)}
            continue
        keep = [p for p in keep if p.accepted]
        if not keep:
            return [], {"tours": rounds, "erreurs_hors_propositions": len(foreign)}


# ------------------------------------------------------------------ relecture
def review_html(proposals: list[Proposal], title: str, source: str) -> str:
    import html as H

    def esc(x):
        return H.escape(str(x), quote=True)

    rows = []
    for i, p in enumerate(proposals):
        cls = {"haute": "", "moyenne": "", "basse": " gap"}.get(p.confidence, "")
        body = (f'<pre class="nckl">{esc(p.nckl)}</pre>' if p.nckl
                else f'<p class="small muted">{esc(p.why)}</p>')
        rows.append(f"""
<article class="card prop{cls}" data-i="{i}" data-kind="{esc(p.kind)}">
  <div class="row">
    <label><input type="checkbox" class="keep"{' checked' if p.nckl else ''}
      {' disabled' if not p.nckl else ''}> garder</label>
    <span class="tag">{esc(p.kind)}</span>
    <span class="tag">confiance {esc(p.confidence)}</span>
    <span class="tag">page {p.page}</span>
    <b>{esc(p.label)}</b>
  </div>
  <p class="small muted">{esc(p.why)}</p>
  {body}
  <details><summary class="small">le passage du cours</summary>
    <p class="small">« {esc(p.quote)} »</p></details>
</article>""")
    n_ok = sum(1 for p in proposals if p.nckl)
    n_amb = sum(1 for p in proposals if p.kind == "ambigu")
    n_men = sum(1 for p in proposals if p.kind == "mention")
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Relecture — {esc(title)}</title>
<link rel="stylesheet" href="nckl.css">
<style>
  pre.nckl {{ background: var(--plane); border: 1px solid var(--border); border-radius: 6px;
             padding: 10px 12px; overflow-x: auto; font-size: 13px; }}
  .prop.gap {{ border-left: 3px solid var(--serious); }}
  #sortie {{ width: 100%; min-height: 240px; font-family: ui-monospace, monospace; font-size: 13px; }}
</style>
</head><body>
<header class="topbar"><span class="brand">NCKL — relecture</span></header>
<main class="wrap">
<div class="card">
  <h1>{esc(title)}</h1>
  <p class="sub">source déclarée : <code>{esc(source)}</code></p>
  <p class="lede">{n_ok} notion(s) proposée(s), {n_amb} passage(s) ambigu(s),
  {n_men} rappel(s) de notions déjà écrites.</p>
  <p class="notice">Rien ici n'est validé. Tout ce que vous gardez entrera au statut
  <b>proposed</b> : il faudra ensuite une relecture humaine, une définition et un niveau
  pour passer en <b>validated</b>. Les propositions barrées n'ont pas compilé et ne sont
  pas proposables.</p>
  <div class="row">
    <button class="primary" id="tout">Tout garder</button>
    <button class="ghost" id="rien">Tout retirer</button>
    <button class="primary" id="gen">Produire le fichier .nckl</button>
  </div>
</div>
{"".join(rows)}
<div class="card">
  <h2>Fichier à coller dans le corpus</h2>
  <textarea id="sortie" readonly></textarea>
</div>
</main>
<script>
(function () {{
  var props = {json.dumps([p.nckl for p in proposals], ensure_ascii=False)};
  function gen() {{
    var out = [];
    document.querySelectorAll(".prop").forEach(function (el) {{
      var cb = el.querySelector(".keep");
      if (cb && cb.checked && props[+el.dataset.i]) out.push(props[+el.dataset.i]);
    }});
    document.getElementById("sortie").value =
      "# Proposé par l'ingestion, relu le " + new Date().toISOString().slice(0, 10) +
      ".\\n# Statut : proposed. À relire avant de passer en validated.\\n\\n" +
      out.join("\\n\\n") + "\\n";
  }}
  document.getElementById("gen").addEventListener("click", gen);
  document.getElementById("tout").addEventListener("click", function () {{
    document.querySelectorAll(".keep:not(:disabled)").forEach(function (c) {{ c.checked = true; }});
    gen();
  }});
  document.getElementById("rien").addEventListener("click", function () {{
    document.querySelectorAll(".keep").forEach(function (c) {{ c.checked = false; }});
    gen();
  }});
  gen();
}})();
</script>
</body></html>
"""


# ------------------------------------------------------------------ CLI
def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError):
            pass
    ap = argparse.ArgumentParser(
        prog="nckl.ingest",
        description="Propose des notions NCKL à partir d'un cours (PDF ou texte).")
    ap.add_argument("cours", help="le fichier .pdf ou .txt")
    ap.add_argument("--base", nargs="+", default=["core", "domains", "corpus"],
                    help="la base existante, pour ne pas redéclarer ce qui s'y trouve")
    ap.add_argument("--domain", required=True, help="domaine des notions proposées (ex. net)")
    ap.add_argument("--source", required=True, help="identifiant SOURCE déjà déclaré")
    ap.add_argument("--out", default="propositions", help="dossier de sortie")
    ap.add_argument("--ia", action="store_true",
                    help="autoriser l'appel au fournisseur d'IA sur les passages ambigus")
    ap.add_argument("--ia-max", type=int, default=20, help="plafond d'appels d'IA")
    args = ap.parse_args(argv)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    res = compile_files(collect(args.base), run_shacl_stage=False)
    if res.model is None or res.diags.errors:
        print("La base ne compile pas : corrigez-la avant d'ingérer un cours.")
        for d in res.diags.errors[:10]:
            print(" ", d)
        return 1
    if args.domain not in res.model.domains:
        print(f"Domaine inconnu « {args.domain} ». Connus : {', '.join(res.model.domains)}")
        return 1
    if args.source not in res.model.sources:
        print(f"Source inconnue « {args.source} » : déclarez-la par SOURCE avant d'ingérer.")
        return 1

    pages = extract_text(Path(args.cours))
    ps = passages(pages)
    ing = Ingestor(res.model, args.domain, args.source)
    # Les définitions marquées d'abord : elles sont sûres, et elles occupent le
    # terrain pour que les règles de tournure ne reproposent pas la même notion.
    proposals = ing.marked_definitions(pages)
    proposals += ing.run(ps)

    ambigus = [p for p in proposals if p.kind == "ambigu"]
    if args.ia and ambigus:
        from .ai import resolve_ambiguous
        proposals += resolve_ambiguous(ambigus[: args.ia_max], res.model,
                                       args.domain, args.source)
    elif ambigus:
        print(f"{len(ambigus)} passage(s) ambigu(s) laissés de côté "
              f"(--ia pour les soumettre à un fournisseur, sous plafond).")

    kept, info = validate(proposals, args.base, out / ".travail")
    kept_ids = {p.nid for p in kept}
    for p in proposals:
        if p.kind == "notion" and p.nid not in kept_ids:
            p.accepted = False

    nckl_path = out / (Path(args.cours).stem + ".propose.nckl")
    nckl_path.write_text(
        "# Proposé par l'ingestion, non relu. Statut : proposed.\n\n"
        + "\n\n".join(p.nckl for p in kept) + "\n", encoding="utf-8")

    html_path = out / (Path(args.cours).stem + ".revue.html")
    html_path.write_text(review_html(proposals, Path(args.cours).name, args.source),
                         encoding="utf-8")
    css = Path(__file__).parent / "assets" / "nckl.css"
    (out / "nckl.css").write_text(css.read_text(encoding="utf-8"), encoding="utf-8")

    rapport = {
        "passages": len(ps),
        "propositions": len(proposals),
        "notions_proposees": len(kept),
        "ambigus": len(ambigus),
        "mentions": sum(1 for p in proposals if p.kind == "mention"),
        "definitions_marquees": sum(1 for p in proposals if "marque" in p.tags),
        "rejetees_a_la_compilation": sum(
            1 for p in proposals if p.kind == "notion" and not p.accepted),
        "appels_ia": sum(1 for p in proposals if "ia" in p.tags),
        **info,
    }
    (out / "rapport.json").write_text(
        json.dumps(rapport, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"{len(ps)} passages lus.")
    print(f"{len(kept)} notion(s) proposée(s), {rapport['rejetees_a_la_compilation']} "
          f"écartée(s) parce qu'elles ne compilaient pas, {len(ambigus)} passage(s) ambigu(s).")
    print(f"écrit : {nckl_path}")
    print(f"écrit : {html_path}  ← ouvrez ce fichier pour relire")
    return 0


if __name__ == "__main__":
    sys.exit(main())

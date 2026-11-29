"""Mesure du transfert (lot 8) — l'instrument, pas la conclusion.

Le projet affirme qu'avoir compris le cache ARP aide à comprendre la table des
symboles. La version actuelle le traduit par une avance forfaitaire, parce
qu'aucune donnée ne permet de faire mieux (décision D7). Ce module ne remplace
pas ce forfait : il fournit la mesure qui permettra, le jour où il y aura des
apprenants, de le remplacer par un chiffre.

La question posée est précise, et c'est la seule que les données puissent
trancher :

    Sur sa PREMIÈRE rencontre avec la notion B, un apprenant réussit-il plus
    souvent quand il maîtrisait déjà une notion analogue A ?

Seule la première rencontre compte. Après, on ne mesure plus le transfert mais
l'apprentissage de B lui-même.

Ce module ne fabrique aucune donnée. Sans journaux, il répond « pas assez de
données », et c'est la bonne réponse.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

from .compiler import collect, compile_files
from .model import Model

# En dessous de ce nombre de premières rencontres dans un groupe, on ne conclut
# rien. Le seuil est bas pour un prototype, mais il existe : un écart calculé
# sur trois apprenants n'est pas un résultat.
MIN_PAR_GROUPE = 20


def load_logs(paths) -> list[dict]:
    """Charge des exports de progression. Un fichier par apprenant, ou un tableau."""
    out = []
    for p in paths:
        p = Path(p)
        files = sorted(p.glob("*.json")) if p.is_dir() else [p]
        for f in files:
            data = json.loads(f.read_text(encoding="utf-8"))
            if isinstance(data, list):
                for i, d in enumerate(data):
                    out.append({"apprenant": f"{f.stem}#{i}", "events": d.get("events", [])})
            else:
                out.append({"apprenant": data.get("apprenant", f.stem),
                            "events": data.get("events", [])})
    return out


def analog_pairs(m: Model) -> dict:
    """Index des analogies déclarées, dans les deux sens."""
    pairs = defaultdict(set)
    for a in m.aligns:
        if a.kind != "analogous":
            continue
        pairs[a.left].add(a.right)
        pairs[a.right].add(a.left)
    return pairs


def _mastered_before(events: list, notion: str, t: int, seuil: int = 2) -> bool:
    """A-t-on, avant l'instant t, réussi au moins `seuil` fois d'affilée sur cette notion ?"""
    streak = 0
    for e in events:
        if e.get("type") != "answer" or e.get("t", 0) >= t:
            continue
        if notion not in (e.get("notions") or []):
            continue
        streak = streak + 1 if e.get("ok") else 0
        if streak >= seuil:
            return True
    return False


def first_encounters(logs: list, pairs: dict) -> list[dict]:
    """Une ligne par (apprenant, notion) à sa première rencontre.

    Chaque ligne dit si un analogue était déjà maîtrisé, et si la réponse a été
    juste. C'est le tableau brut de la mesure ; tout le reste n'en est qu'un
    résumé.
    """
    rows = []
    for log in logs:
        events = sorted([e for e in log["events"] if e.get("type") == "answer"],
                        key=lambda e: e.get("t", 0))
        vu = set()
        for e in events:
            for n in e.get("notions") or []:
                if n in vu:
                    continue
                vu.add(n)
                if n not in pairs:
                    continue  # pas d'analogue déclaré : la question ne se pose pas
                avance = any(_mastered_before(events, a, e.get("t", 0)) for a in pairs[n])
                rows.append({"apprenant": log["apprenant"], "notion": n,
                             "analogue_maitrise": avance, "juste": bool(e.get("ok"))})
    return rows


def _wilson(k: int, n: int) -> tuple:
    """Intervalle de confiance à 95 % d'une proportion (Wilson).

    Choisi plutôt que l'intervalle normal parce qu'il reste correct sur de
    petits effectifs, ce qui sera le cas des premiers mois.
    """
    if n == 0:
        return (0.0, 0.0, 0.0)
    z = 1.96
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    demi = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (p, max(0.0, centre - demi), min(1.0, centre + demi))


def measure(rows: list[dict]) -> dict:
    avec = [r for r in rows if r["analogue_maitrise"]]
    sans = [r for r in rows if not r["analogue_maitrise"]]
    ka, na = sum(r["juste"] for r in avec), len(avec)
    ks, ns = sum(r["juste"] for r in sans), len(sans)
    pa, pa_bas, pa_haut = _wilson(ka, na)
    ps, ps_bas, ps_haut = _wilson(ks, ns)
    assez = na >= MIN_PAR_GROUPE and ns >= MIN_PAR_GROUPE
    # Deux intervalles qui se chevauchent ne permettent pas de conclure. C'est
    # grossier, et c'est volontairement grossier : la finesse viendra avec les
    # données, pas avant.
    conclusion = None
    if assez:
        if pa_bas > ps_haut:
            conclusion = "le transfert aide"
        elif ps_bas > pa_haut:
            conclusion = "l'avance par analogie nuit : à comprendre avant d'en tenir compte"
        else:
            conclusion = "aucun écart lisible"
    return {
        "premieres_rencontres": len(rows),
        "avec_analogue_maitrise": {"n": na, "justes": ka, "taux": round(pa, 3),
                                   "intervalle": [round(pa_bas, 3), round(pa_haut, 3)]},
        "sans": {"n": ns, "justes": ks, "taux": round(ps, 3),
                 "intervalle": [round(ps_bas, 3), round(ps_haut, 3)]},
        "ecart": round(pa - ps, 3) if assez else None,
        "assez_de_donnees": assez,
        "seuil_par_groupe": MIN_PAR_GROUPE,
        "conclusion": conclusion,
        "avertissement": None if assez else (
            f"Pas assez de données : il faut au moins {MIN_PAR_GROUPE} premières "
            f"rencontres dans chaque groupe (ici {na} et {ns}). Tant que ce seuil "
            "n'est pas atteint, le transfert reste forfaitaire, et c'est la "
            "conduite honnête."),
    }


def per_pair(rows: list[dict], m: Model) -> list[dict]:
    """Le même calcul notion par notion : certaines analogies porteront, d'autres non."""
    par = defaultdict(lambda: {"avec": [0, 0], "sans": [0, 0]})
    for r in rows:
        case = par[r["notion"]]["avec" if r["analogue_maitrise"] else "sans"]
        case[1] += 1
        case[0] += int(r["juste"])
    out = []
    for notion, c in sorted(par.items()):
        out.append({
            "notion": notion,
            "nom": (m.entities[notion].name if notion in m.entities else notion),
            "avec_n": c["avec"][1], "avec_taux": round(_wilson(*c["avec"])[0], 3),
            "sans_n": c["sans"][1], "sans_taux": round(_wilson(*c["sans"])[0], 3),
        })
    return out


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError):
            pass
    ap = argparse.ArgumentParser(
        prog="nckl.transfer",
        description="Mesure si l'avance par analogie se voit dans les données.")
    ap.add_argument("journaux", nargs="*",
                    help="exports de progression (fichiers ou dossiers)")
    ap.add_argument("--base", nargs="+", default=["core", "domains", "corpus"])
    ap.add_argument("--par-notion", action="store_true",
                    help="détailler notion par notion")
    ap.add_argument("--json", help="écrire le résultat dans ce fichier")
    args = ap.parse_args(argv)

    res = compile_files(collect(args.base), run_shacl_stage=False)
    if res.model is None or res.diags.errors:
        print("La base ne compile pas.")
        return 1
    pairs = analog_pairs(res.model)
    print(f"{len(pairs)} notion(s) ont au moins une analogie déclarée.")
    if not args.journaux:
        print("Aucun journal fourni : rien à mesurer.")
        print("Les apprenants exportent leur progression depuis l'écran « Progression ».")
        return 0

    logs = load_logs(args.journaux)
    rows = first_encounters(logs, pairs)
    out = measure(rows)
    if args.par_notion:
        out["par_notion"] = per_pair(rows, res.model)
    print(f"{len(logs)} journal(aux), {out['premieres_rencontres']} première(s) rencontre(s).")
    a, s = out["avec_analogue_maitrise"], out["sans"]
    print(f"  avec un analogue maîtrisé : {a['justes']}/{a['n']} justes "
          f"({a['taux']:.0%}, intervalle {a['intervalle'][0]:.0%}–{a['intervalle'][1]:.0%})")
    print(f"  sans                      : {s['justes']}/{s['n']} justes "
          f"({s['taux']:.0%}, intervalle {s['intervalle'][0]:.0%}–{s['intervalle'][1]:.0%})")
    if out["avertissement"]:
        print("\n" + out["avertissement"])
    else:
        print(f"\nÉcart : {out['ecart']:+.3f} — {out['conclusion']}.")
    if args.json:
        Path(args.json).write_text(json.dumps(out, ensure_ascii=False, indent=1),
                                   encoding="utf-8")
        print(f"écrit : {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

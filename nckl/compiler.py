"""Chaîne de compilation NCKL : analyse -> modèle -> vérifications -> RDF -> SHACL -> rapport."""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

from rdflib import Graph

from .checks import check_all
from .diag import Diags
from .emit import build_graphs
from .model import Model, build_model
from .parser import parse_file
from .shacl import build_shapes, run_shacl


@dataclass
class Result:
    model: Model | None
    diags: Diags
    sci: Graph | None = None
    dataset: object | None = None
    shapes: Graph | None = None

    @property
    def ok(self) -> bool:
        return not self.diags.errors


def collect(paths) -> list[Path]:
    files: list[Path] = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            files += sorted(p.rglob("*.nckl"))
        else:
            files.append(p)
    return files


def compile_files(files, run_shacl_stage: bool = True) -> Result:
    diags = Diags()
    decls = []
    for f in files:
        decls += parse_file(Path(f), diags)
    if diags.errors:  # erreur de syntaxe : le reste serait du bruit en cascade
        return Result(None, diags)
    m = build_model(decls, diags)
    check_all(m, diags)
    sci, lm, ds = build_graphs(m)
    shapes = None
    if run_shacl_stage:
        run_shacl(m, sci, lm, diags)
        shapes, _ = build_shapes(m)
    seen, uniq = set(), []
    for d in sorted(diags):
        k = (d.file, d.line, d.code, d.msg)
        kc = (d.file, d.line, d.code)
        if k in seen or (d.code.startswith("R4.value") and kc in seen):
            continue
        seen.add(k)
        seen.add(kc)
        uniq.append(d)
    diags[:] = uniq
    return Result(m, diags, sci, ds, shapes)


def compile_paths(paths, run_shacl_stage: bool = True) -> Result:
    return compile_files(collect(paths), run_shacl_stage)


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):  # Windows : console cp1252, les accents seraient illisibles
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError):
            pass
    ap = argparse.ArgumentParser(prog="nckl", description="Compilateur de référence NCKL v0.2")
    ap.add_argument("paths", nargs="+", help="fichiers ou dossiers .nckl")
    ap.add_argument("-o", "--out", help="dossier de sortie (knowledge.trig, shapes.ttl)")
    ap.add_argument("-v", "--verbose", action="store_true", help="afficher aussi les infos")
    ap.add_argument("--snapshot-in", help="instantané précédent (R9)")
    ap.add_argument("--snapshot-out", help="écrire l'instantané des notions validées")
    ap.add_argument("--pack", help="écrire le paquet SQLite hors ligne")
    ap.add_argument("--path", help="afficher le parcours d'apprentissage vers cette notion")
    ap.add_argument("--site", help="écrire le site de consultation hors ligne dans ce dossier")
    ap.add_argument("--exercises", help="écrire les exercices engendrés dans ce fichier JSON")
    ap.add_argument("--pack-version", default="0", help="numéro du paquet et du cache du site")
    args = ap.parse_args(argv)
    res = compile_paths(args.paths)
    if res.model is not None and args.snapshot_in:
        import json
        from .versions import check_versions
        check_versions(res.model, json.loads(Path(args.snapshot_in).read_text(encoding="utf-8")), res.diags)
    for d in res.diags:
        if d.severity == "info" and not args.verbose:
            continue
        print(d)
    n_err, n_warn = len(res.diags.errors), len(res.diags.warnings)
    if res.model is not None:
        seances = sum(len(c.sessions) for c in res.model.courses.values())
        print(f"\n{len(res.model.entities)} notions/compositions, {len(res.model.links)} relations, "
              f"{len(res.model.prereqs)} prérequis, {len(res.model.machines)} automates, "
              f"{len(res.model.courses)} cours ({seances} séances) : "
              f"{n_err} erreur(s), {n_warn} avertissement(s).")
    if args.out and res.model is not None:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        res.dataset.serialize(destination=str(out / "knowledge.trig"), format="trig")
        res.shapes.serialize(destination=str(out / "shapes.ttl"), format="turtle")
        print(f"écrit : {out}/knowledge.trig, {out}/shapes.ttl")
    if res.model is not None and not n_err:
        if args.snapshot_out:
            import json
            from .versions import snapshot
            Path(args.snapshot_out).write_text(
                json.dumps(snapshot(res.model), indent=1, ensure_ascii=False), encoding="utf-8")
        if args.pack:
            from .pack import build_pack
            from .serve import write_manifest
            build_pack(res.model, Path(args.pack), args.pack_version)
            # Le manifeste permet à un appareil de savoir s'il doit retélécharger,
            # sans ouvrir le paquet : version, taille et empreinte suffisent.
            man = write_manifest(Path(args.pack), args.pack_version,
                                 {"notions": len(res.model.entities),
                                  "domaines": len(res.model.domains)})
            print(f"écrit : {args.pack}, {man}")
        if args.site:
            from .site import build_site
            info = build_site(res.model, args.site, args.pack_version)
            print(f"écrit : {info['dossier']} — {info['pages']} pages, "
                  f"{info['exercices']} exercices")
        if args.exercises:
            import json
            from .exercises import build_exercises, stats
            exos = build_exercises(res.model)
            Path(args.exercises).write_text(
                json.dumps(exos, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"écrit : {args.exercises} — {stats(exos)['total']} exercices")
        if args.path:
            from .path import learning_path
            for i, st in enumerate(learning_path(res.model, args.path), 1):
                print(f"{i:2d}. {st['name']} [{st['id']}]" + ("  (ébauche)" if st["stub"] else ""))
    return 1 if n_err else 0


if __name__ == "__main__":
    sys.exit(main())

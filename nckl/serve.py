"""Service de compilation et de distribution (lot 7).

Il rend trois services, et aucun autre :

1. **Compiler et valider du NCKL envoyé**, pour qu'un enseignant n'ait rien à
   installer. Il écrit, il envoie, il reçoit les diagnostics à la ligne près.
2. **Servir le site** construit par `--site`, pour l'essayer comme il sera vu.
3. **Annoncer le paquet courant** par un manifeste, pour qu'un appareil sache
   s'il doit en télécharger un nouveau.

Ce qu'il ne fait pas, volontairement : il n'écrit rien dans le corpus. Le
corpus est un dépôt de sources relu et versionné ; une page web ne doit pas
pouvoir y ajouter une notion. Ce qui sort d'ici est un texte NCKL validé que
quelqu'un relit, puis commet.

Il écoute sur 127.0.0.1 par défaut : ouvrir ce service sur le réseau est une
décision à prendre en connaissance de cause, pas un réglage par défaut.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .compiler import collect, compile_files

MAX_BODY = 1 << 20  # 1 Mio de NCKL : largement de quoi écrire un cours entier


# ------------------------------------------------------------------ manifeste
def pack_manifest(pack: Path, version: str, counts: dict | None = None) -> dict:
    """Décrit le paquet : de quoi décider s'il faut le télécharger, sans le lire."""
    data = Path(pack).read_bytes()
    return {
        "version": version,
        "fichier": Path(pack).name,
        "octets": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        **(counts or {}),
    }


def write_manifest(pack: Path, version: str, counts: dict | None = None) -> Path:
    out = Path(pack).with_suffix(".json")
    out.write_text(json.dumps(pack_manifest(pack, version, counts),
                              ensure_ascii=False, indent=1), encoding="utf-8")
    return out


# ------------------------------------------------------------------ service
class Handler(SimpleHTTPRequestHandler):
    base_paths: list = []
    manifest: dict | None = None

    def log_message(self, fmt, *args):  # pragma: no cover - bruit console
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    # -------------------------------------------------------------- outils
    def _json(self, code: int, payload) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=1).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _html(self, code: int, body: str) -> None:
        raw = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    # -------------------------------------------------------------- GET
    def do_GET(self):
        if self.path.rstrip("/") == "/paquet":
            if self.manifest is None:
                return self._json(404, {"erreur": "aucun paquet publié"})
            return self._json(200, self.manifest)
        if self.path.rstrip("/") == "/valider":
            return self._html(200, FORM)
        return super().do_GET()

    # -------------------------------------------------------------- POST
    def do_POST(self):
        if self.path.rstrip("/") != "/valider":
            return self._json(404, {"erreur": "chemin inconnu"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._json(400, {"erreur": "longueur illisible"})
        if length <= 0:
            return self._json(400, {"erreur": "corps vide"})
        if length > MAX_BODY:
            return self._json(413, {"erreur": f"corps trop grand (maximum {MAX_BODY} octets)"})
        raw = self.rfile.read(length)
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            return self._json(400, {"erreur": "le NCKL doit être en UTF-8"})
        if self.headers.get("Content-Type", "").startswith("application/json"):
            try:
                text = json.loads(text)["nckl"]
            except (ValueError, KeyError, TypeError):
                return self._json(400, {"erreur": "JSON attendu : {\"nckl\": \"…\"}"})
        self._json(200, validate_text(text, self.base_paths))


def validate_text(text: str, base_paths) -> dict:
    """Compile le texte avec la base, et rend les diagnostics localisés.

    Le fichier temporaire est nécessaire parce que tout diagnostic NCKL porte
    un fichier et une ligne : c'est la promesse du compilateur, on ne la casse
    pas pour économiser une écriture.
    """
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "envoi.nckl"
        f.write_text(text, encoding="utf-8")
        res = compile_files(collect(base_paths) + [f], run_shacl_stage=True)
        mine, autres = [], []
        for diag in res.diags:
            item = {"ligne": diag.line, "code": diag.code, "gravite": diag.severity,
                    "message": diag.msg, "notion": diag.entity}
            (mine if str(diag.file) == str(f) else autres).append(item)
    erreurs = [d for d in mine if d["gravite"] == "error"]
    return {
        "accepte": not erreurs and not any(a["gravite"] == "error" for a in autres),
        "erreurs": len(erreurs),
        "avertissements": len([d for d in mine if d["gravite"] == "warning"]),
        "diagnostics": mine,
        "base_en_erreur": [a for a in autres if a["gravite"] == "error"],
        "notions": len(res.model.entities) if res.model else 0,
    }


FORM = """<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Valider du NCKL</title><link rel="stylesheet" href="/nckl.css">
<style>
 textarea { width:100%; min-height:300px; font-family: ui-monospace, monospace; font-size:13px;
            background: var(--plane); color: var(--ink);
            border:1px solid var(--line-strong); border-radius:6px; padding:10px; }
 .diag { font-family: ui-monospace, monospace; font-size:13px; padding:6px 0;
         border-top:1px solid var(--line); }
 .diag.error { color: var(--critical); }
 .diag.warning { color: var(--serious); }
</style></head>
<body>
<header class="topbar"><span class="brand">NCKL — validation</span>
  <nav><a href="/index.html">Le site</a></nav></header>
<main class="wrap">
<div class="card">
  <h1>Valider du NCKL</h1>
  <p class="lede">Collez vos notions, le serveur les compile avec la base et vous rend les
  diagnostics ligne par ligne. Rien n'est enregistré : ce qui est accepté, vous le
  reprenez et le faites relire avant de le verser au corpus.</p>
  <textarea id="src" spellcheck="false" placeholder='NOTION net.exemple : net.identifier {
  name: "Exemple"
  size_bits = 32
  scope = network
  designates -> net.network_interface
  source: [src.internal]
}'></textarea>
  <p class="row"><button class="primary" id="go" type="button">Valider</button>
  <span id="etat" class="small muted"></span></p>
</div>
<div class="card"><h2>Diagnostics</h2><div id="out" class="small muted">rien pour l'instant</div></div>
</main>
<script>
document.getElementById("go").addEventListener("click", function () {
  var src = document.getElementById("src").value;
  var etat = document.getElementById("etat"), out = document.getElementById("out");
  etat.textContent = "compilation…";
  fetch("/valider", { method: "POST", headers: { "Content-Type": "text/plain" }, body: src })
    .then(function (r) { return r.json(); })
    .then(function (d) {
      etat.textContent = d.accepte ? "accepté" : "refusé";
      out.innerHTML = "";
      if (d.erreur) { out.textContent = d.erreur; return; }
      if (!d.diagnostics.length) {
        out.textContent = d.accepte
          ? "Aucun diagnostic : ce texte entre dans la base sans rien casser."
          : "Aucun diagnostic sur votre texte, mais la base elle-même est en erreur.";
        return;
      }
      d.diagnostics.forEach(function (x) {
        var el = document.createElement("div");
        el.className = "diag " + x.gravite;
        el.textContent = "ligne " + x.ligne + " · " + x.code + " · " + x.message;
        out.appendChild(el);
      });
    })
    .catch(function () { etat.textContent = "le service ne répond pas"; });
});
</script>
</body></html>
"""


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError):
            pass
    ap = argparse.ArgumentParser(
        prog="nckl.serve",
        description="Compile du NCKL envoyé, sert le site, annonce le paquet courant.")
    ap.add_argument("--site", default="site", help="dossier du site à servir")
    ap.add_argument("--base", nargs="+", default=["core", "domains", "corpus"],
                    help="la base avec laquelle valider les envois")
    ap.add_argument("--pack", help="paquet SQLite à annoncer sur /paquet")
    ap.add_argument("--pack-version", default="0")
    ap.add_argument("--host", default="127.0.0.1",
                    help="adresse d'écoute ; 0.0.0.0 ouvre le service au réseau")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args(argv)

    site = Path(args.site)
    if not site.is_dir():
        print(f"Le dossier « {site} » n'existe pas : construisez-le d'abord avec "
              f"« python -m nckl.compiler core domains corpus --site {site} ».")
        return 1

    manifest = None
    if args.pack and Path(args.pack).exists():
        manifest = pack_manifest(Path(args.pack), args.pack_version)

    handler = partial(Handler, directory=str(site))
    Handler.base_paths = list(args.base)
    Handler.manifest = manifest
    srv = ThreadingHTTPServer((args.host, args.port), handler)
    print(f"Le site     : http://{args.host}:{args.port}/")
    print(f"Validation  : http://{args.host}:{args.port}/valider")
    print(f"Le paquet   : http://{args.host}:{args.port}/paquet"
          + ("" if manifest else "  (aucun paquet annoncé)"))
    if args.host not in ("127.0.0.1", "localhost"):
        print("Attention : ce service est ouvert au réseau.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\narrêt.")
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

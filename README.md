# NCKL — bibliothèque normalisée de notions

NCKL est un langage pour écrire des notions enseignables (réseau, programmation,
physique, français) dans une forme **typée et vérifiable**, puis les compiler vers
RDF + SHACL — et, de là, vers un site consultable hors ligne, des schémas, des
exercices et un parcours d'apprentissage.

Le but : des cours qui ne font que mobiliser des notions déjà écrites une fois,
toujours représentées de la même façon, pour que l'apprenant reconnaisse les
mêmes mécanismes d'un contexte à l'autre.

Le principe tient en une phrase : **une base de connaissances est un graphe typé,
et la valider c'est vérifier les types.**

- 9 natures universelles : entité, identifiant, donnée, règle, opération, état,
  grandeur, événement, rôle.
- Une **famille** est la spécialisation d'une nature dans un domaine
  (`net.protocol`, `fr.function`…). Sécurité, couche, etc. sont des *étiquettes*,
  jamais des familles.
- Un **motif** est un petit graphe typé ; deux notions sont *analogues* quand
  elles occupent la même place dans deux occurrences du même motif. C'est ainsi
  que « adresse IPv4 » et « nom de variable » se répondent, par le motif
  clé→valeur — et le compilateur refuse une analogie qui ne tient que par
  l'intuition.
- **Neuf schémas, pas soixante.** Une notion se dessine selon sa nature, et le
  dessin est engendré depuis le graphe : ce qui n'est pas déclaré n'apparaît pas.

## Démarrer

```bash
pip install -r requirements.txt
python -m pytest tests                       # 183 tests
python -m nckl.compiler core domains corpus  # compile et valide le corpus
```

Sous Windows, utiliser `py` à la place de `python`.

## Construire le site et le paquet

```bash
python -m nckl.compiler core domains corpus \
    --site site \                   # site statique, consultable hors ligne
    --pack pack.sqlite \            # paquet hors ligne + son manifeste
    --exercises exercices.json \    # les exercices engendrés
    --pack-version 2026.11.29 \
    -o out \                        # knowledge.trig + shapes.ttl
    --path net.tcp_segment \        # parcours d'apprentissage vers une notion
    --snapshot-out snapshot.json    # état des notions validées (contrôle de version)
```

Ouvrir `site/index.html` suffit : le site marche depuis le disque comme servi.
Pour l'essayer avec la validation et le manifeste de paquet :

```bash
python -m nckl.serve --site site --pack pack.sqlite
```

Le compilateur sort en code 1 dès qu'il reste une erreur. Chaque diagnostic est
ramené au `fichier:ligne` du source NCKL, y compris ceux que SHACL produit.

## Ingérer un cours

```bash
python -m nckl.ingest cours.pdf --domain net --source rfc.826
```

Produit un fichier de notions **proposées** et un écran de relecture. Une notion
déjà dans la base n'est jamais reproposée ; un passage que les règles ne
tranchent pas est déclaré ambigu plutôt que rangé dans une famille devinée.
Aucun appel à un fournisseur d'IA n'a lieu sans `--ia`.

## Organisation

| Dossier | Contenu |
|---|---|
| `nckl/` | compilateur, grammaire visuelle (`render`), explication (`explain`), exercices, site, ingestion, service, mesure du transfert |
| `nckl/assets/` | la feuille de style unique et le JavaScript du site |
| `core/` | natures, signatures de relations, les cinq motifs partagés |
| `domains/` | familles par domaine (`net`, `prog`, `phys`, `fr`) |
| `corpus/` | 170 notions, l'automate TCP (RFC 9293), les occurrences et les analogies |
| `tests/` | 85 cas déclaratifs (`tests/cases/*.nckl`) + les tests de bout en bout |
| `editors/vscode/` | coloration syntaxique NCKL |
| `docs/` | `SPEC.md` (le langage et ses règles), `DECISIONS.md` (39 décisions), `PLAN.md` (les huit lots), `REPORT.md` (l'état) |

Un cas de test est un fichier NCKL qui marque ses propres lignes fautives par
`# !CODE` ; un fichier sans marqueur doit compiler sans erreur ni avertissement.

## État

183 tests passent. 170 notions, 4 domaines, 25 familles, 0 erreur. Le site fait
212 pages et 591 exercices, dont aucun n'est rédigé à la main.

Ce qui n'est pas fait, et pourquoi : une seule notion est `validated`, parce que
la règle du projet exige un relecteur humain nommé ; le transfert reste
forfaitaire, faute d'apprenants, mais l'instrument qui le mesurera existe
(`python -m nckl.transfer`) ; la dynamique continue n'est pas modélisée, donc le
domaine physique reste une amorce ; aucun fournisseur d'IA n'est branché, et ce
choix attend d'avoir lu ses conditions de réutilisation des cours.

Détail dans `docs/REPORT.md`, et les huit lots dans `docs/PLAN.md`.

L'espace de noms des identifiants RDF est `https://dominique-bria.github.io/nckl/`.
C'est un nom stable, pas une adresse à joindre : rien n'a besoin d'être en ligne.
Le changer renommerait toutes les notions et invaliderait les instantanés de
version, donc il est fixé.

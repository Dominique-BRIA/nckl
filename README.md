# NCKL — bibliothèque normalisée de notions

NCKL est un langage pour écrire des notions enseignables (réseau, programmation,
physique, français) dans une forme **typée et vérifiable**, puis les compiler vers
RDF + SHACL. Le but : des cours qui ne font que mobiliser des notions déjà
écrites une fois, toujours représentées de la même façon, pour que l'apprenant
reconnaisse les mêmes mécanismes d'un contexte à l'autre.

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
  clé→valeur.

## Démarrer

```bash
pip install -r requirements.txt
python -m pytest tests                       # 97 tests
python -m nckl.compiler core domains corpus  # compile et valide le corpus
```

Sous Windows, utiliser `py` à la place de `python`.

## Compiler

```bash
python -m nckl.compiler core domains corpus \
    -o out \                        # knowledge.trig + shapes.ttl
    --pack pack.sqlite \            # paquet hors ligne, en lecture seule
    --path net.tcp_segment \        # parcours d'apprentissage vers une notion
    --snapshot-out snapshot.json    # état des notions validées (contrôle de version)
```

Le compilateur sort en code 1 dès qu'il reste une erreur. Chaque diagnostic est
ramené au `fichier:ligne` du source NCKL, y compris ceux que SHACL produit.

## Organisation

| Dossier | Contenu |
|---|---|
| `nckl/` | compilateur : grammaire, modèle, vérifications, émission RDF, SHACL, paquet SQLite |
| `core/` | natures, signatures de relations, motifs partagés |
| `domains/` | familles par domaine (`net`, `prog`, `phys`, `fr`) |
| `corpus/` | notions réelles : 60 notions, l'automate TCP (RFC 9293), les alignements |
| `tests/` | 84 cas déclaratifs (`tests/cases/*.nckl`) + 13 tests de bout en bout |
| `docs/` | `SPEC.md` (le langage et les 13 règles), `DECISIONS.md` (pourquoi), `REPORT.md` (état) |

Un cas de test est un fichier NCKL qui marque ses propres lignes fautives par
`# !CODE` ; un fichier sans marqueur doit compiler sans erreur ni avertissement.

## État

Prototype de référence qui tourne : 97 tests, 60 notions, 4 domaines, 0 erreur.
Pas encore fait : l'ingestion des cours PDF (conçue, voir `docs/SPEC.md` §6), la
dynamique continue pour la physique, et le calibrage du transfert.
Voir `docs/REPORT.md` et le plan dans `docs/PLAN.md`.

L'espace de noms des identifiants RDF est `https://dominique-bria.github.io/nckl/`.
C'est un nom stable, pas une adresse à joindre : rien n'a besoin d'être en ligne.
Le changer renommerait toutes les notions et invaliderait les instantanés de
version, donc il est fixé.

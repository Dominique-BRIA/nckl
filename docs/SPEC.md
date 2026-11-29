# NCKL v0.2 — Spécification

NCKL est une syntaxe de surface mince, **compilée vers RDF + SHACL** (OWL réduit au minimum). Elle ne remplace pas ces standards : elle les rend écrivables et relisibles par des enseignants, avec des erreurs localisées au fichier:ligne.

## 1. Modèle
- **Signature Σ** = (natures S, types de relations R). Base de connaissances K = (notions N, typage τ, arêtes étiquetées E). Valider = vérifier les types.
- **9 natures universelles** : entity, identifier, datum, rule, operation, state, quantity, event, role.
- **Famille** = spécialisation d'une nature dans un domaine (ex. `net.protocol`). Critère : même nature → mêmes questions d'identité → même grammaire visuelle → mêmes types d'exercices. Sécurité, couche, etc. sont des *étiquettes* (`TAGS`), jamais des familles.
- **Motif** = petit graphe typé (≥ 2 arêtes, connexe). Le noyau en fournit cinq : table clé-valeur, résolution d'identifiants, consulter puis transformer, expiration puis action, champ d'en-tête d'un protocole. Une *occurrence* est un homomorphisme typé dans la base. **Analogie** = même variable liée dans deux occurrences du même motif.
- **Alignements** : `~equivalent`, `~analogous` (exige `via` motif), `~specializes`, `~uses`. La maîtrise s'attache aux notions partagées ; le transfert est discret (none/partial/full).
- **Automates** : dynamiques discrètes (états, événements-notions, gardes, actions). Dynamique continue = hors périmètre v0.2.
- **Graphe pédagogique** (`PREREQ`) distinct du graphe scientifique ; ordre partiel acyclique.

## 2. Syntaxe (grammaire : `nckl/grammar.lark`)
Déclarations : `NATURE`, `DOMAIN`, `FAMILY`, `RELATION`, `NOTION`, `COMPOSITION`, `SOURCE`, `PREREQ`, `PATTERN`, `OCCURS`, `ALIGN`, `MACHINE`, `HOMONYM`, `TAGS`.
Corps : `champ: valeur` · `attribut = valeur` · `relation -> id, id` · arêtes de motif `A relation B` · transitions `ÉTAT --evt [garde] / "action"--> ÉTAT`.
Valeurs : chaîne, entier, booléen, identifiant, `ÉTAT` (majuscules), `id@"locator"`, `enum(a,b)`, liste, map. Commentaires `#`. Identifiants : `domaine.nom` en minuscules.

## 3. Règles (codes de diagnostic)
| Règle | Contenu | Codes |
|---|---|---|
| R1 | identité unique par classe | R1.duplicate |
| R2 | une notion a une famille connue, préfixe = domaine | R2.family, R2.domain |
| R3 | typage des relations (source/cible par nature) ; `is_a` intra-famille | R3.source, R3.target, R3.same_family |
| R4 | attributs de la famille, valeurs typées, forme liste/scalaire | R4.unknown_attr (suggère une relation), R4.value |
| R5 | acyclicité (`is_a`, `part_of`, prérequis, specializes) | R5.self, R5.cycle, R5.acyclic, W501 |
| R6 | motifs, occurrences, alignements | R6.trivial, pattern_disconnected/signature/var/nature, occurs_vars/nature/edge, analogous_pattern/occurrence, equivalent_nature, align_self, W601/602/603/604 (occurrence en double) |
| R7 | automates | R7.empty/final_unknown/event_nature/nondeterministic, W701–703 |
| R8 | statut/provenance : `proposed`+ exige une source ; `validated` exige `reviewed_by` | R8.source, R8.review |
| R9 | versionnement : une notion validée change ⇒ version++ ; jamais supprimée ni dégradée | R9.bump/removed/regress/version |
| R10 | libellés : alias partagés ⇒ `HOMONYM` explicite | R10.name, R10.alias, R10.homonym_size, W1001/1002 |
| R11 | pas de famille « transversale » ; étiquettes déclarées | R11.family, R11.tag |
| R12 | `validated` ⇒ définition + niveau | R12.definition, R12.level |
| R13 | chaîne d'encapsulation cohérente (via supertypes) | R13.chain, W1301 |
Autres : E001 syntaxe, E100 référence inconnue (avec suggestion), E101 relation inconnue, E2xx champs. Statuts : `stub` (ébauche, exempté) → `proposed` → `validated` → `deprecated`. Une IA ne peut produire que `proposed` ; `validated` requiert un humain.

## 4. Compilation
`NCKL → AST → modèle → vérifications Python → graphe RDF (skos:Concept, JSON-LD possible) + SHACL généré depuis la signature → rapport`. SHACL couvre R3, R4 (valeurs), R8, R11, R12 ; le compilateur couvre le reste (graphes, automates, versions). `rdfs:domain/range` ne servent pas à valider (ils *infèrent*). Les erreurs en cascade sont supprimées (notion à famille inconnue, motif à nature inconnue).

## 5. Hors ligne
Le serveur compile et valide ; l'appareil reçoit un **paquet SQLite versionné en lecture seule** (`--pack`), accompagné d'un manifeste (version, taille, empreinte) qui lui permet de savoir s'il doit retélécharger sans ouvrir le paquet. Seule la progression de l'apprenant se synchronise (événements en ajout seul). Parcours : `--path <notion>` (ordre topologique de la fermeture des prérequis).

Le **site** (`--site`) est une autre forme du même contenu : des pages statiques et deux fichiers de données en JavaScript, sans cadriciel ni étape de construction, qui s'ouvrent aussi bien servies que par double-clic depuis le disque. Un service worker versionné par le numéro de paquet rend la consultation possible sans réseau.

## 5 bis. Grammaire visuelle et explication (`render.py`, `explain.py`)
**Neuf schémas, un par nature**, engendrés depuis le graphe et jamais dessinés à la main : ce qui n'est pas déclaré n'apparaît pas. La famille n'ajoute que le vocabulaire. La nature est portée par la *forme* du dessin et par le mot écrit, jamais par la couleur. Le gabarit d'explication présente les mêmes rubriques dans le même ordre pour toutes les notions d'une même nature ; une rubrique vide reste affichée et dit quoi déclarer.

## 5 ter. Exercices et modèle de l'apprenant (`exercises.py`, `progress.js`)
Les exercices sont **engendrés depuis le graphe typé** : nature d'une notion, relation déclarée, champ d'une unité de données, transition d'automate, occurrence de motif à trou, analogie, homonyme, prérequis. Aucun n'est rédigé à la main, donc aucun ne peut se désynchroniser du corpus. Les leurres sont de même nature et de même domaine que la réponse. La progression est un journal de faits datés en ajout seul ; la maîtrise s'en déduit, le transfert relève une notion au niveau « rencontré » quand un analogue est acquis, et rien n'est proposé dont les prérequis manquent.

## 6. Ingestion d'un cours (`ingest.py`, `ai.py`)
Extraction du texte et des pages (PDF par pypdf, ou texte brut) → recollage des lignes en paragraphes → appariement lexical sur les noms et alias connus, au besoin sous le mot de genre (« le protocole STP » retrouve « STP ») → règles d'écriture qui déduisent la famille du **genre** de la définition et relèvent les attributs évidents → IA **seulement** sur les passages ambigus, derrière une interface de fournisseur, sous plafond, et jamais sans demande explicite → validation par le compilateur, ce qui ne compile pas n'étant pas proposé → écran de relecture qui produit le fichier à verser au corpus.

Tout ce qui sort de là est `proposed` et porte sa page comme localisateur de source. Un passage que les règles ne tranchent pas est déclaré **ambigu** plutôt que rangé dans une famille devinée. L'IA ne rédige pas de NCKL : elle choisit une famille dans une liste, le texte est écrit localement.

## 7. Lignes de commande
```
python -m nckl.compiler core domains corpus [-o out] [--snapshot-in f] [--snapshot-out f]
        [--pack f.sqlite] [--site dossier] [--exercises f.json] [--pack-version v]
        [--path notion] [-v]
python -m nckl.ingest cours.pdf --domain net --source <id> [--out dossier] [--ia] [--ia-max n]
python -m nckl.serve [--site site] [--pack f.sqlite] [--host 127.0.0.1] [--port 8000]
python -m nckl.transfer [journaux…] [--par-notion] [--json f]
python -m pytest tests
```
Le service expose `/` (le site), `/valider` (POST du NCKL, diagnostics à la ligne) et `/paquet` (le manifeste). Il n'écrit jamais dans le corpus, et écoute sur la boucle locale par défaut.

## 8. Limites connues
- **Dynamique continue** : seuls les automates sont modélisés, donc le domaine physique reste une amorce.
- **Transfert non calibré** : il reste forfaitaire. L'instrument de mesure existe (`nckl.transfer`) et refuse de conclure en dessous de son seuil de données.
- **Pas d'inférence OWL** : les natures sont déclarées deux à deux disjointes à titre documentaire, aucun raisonneur n'est lancé.
- **Une seule langue**, le français, par choix.
- **Un verdict n'est pas une notion** : la liste de contrôle d'accès déclare sa clé et pas sa valeur, parce qu'« accepter » ou « rejeter » n'est aucune des neuf natures. La fiche montre ce trou au lieu de le cacher.
- **Validation humaine** : une seule notion du corpus est `validated`, car la règle exige un relecteur nommé.

# NCKL v0.2 — Spécification

NCKL est une syntaxe de surface mince, **compilée vers RDF + SHACL** (OWL réduit au minimum). Elle ne remplace pas ces standards : elle les rend écrivables et relisibles par des enseignants, avec des erreurs localisées au fichier:ligne.

## 1. Modèle
- **Signature Σ** = (natures S, types de relations R). Base de connaissances K = (notions N, typage τ, arêtes étiquetées E). Valider = vérifier les types.
- **9 natures universelles** : entity, identifier, datum, rule, operation, state, quantity, event, role.
- **Famille** = spécialisation d'une nature dans un domaine (ex. `net.protocol`). Critère : même nature → mêmes questions d'identité → même grammaire visuelle → mêmes types d'exercices. Sécurité, couche, etc. sont des *étiquettes* (`TAGS`), jamais des familles.
- **Motif** = petit graphe typé (≥ 2 arêtes, connexe). Une *occurrence* est un homomorphisme typé dans la base. **Analogie** = même variable liée dans deux occurrences du même motif.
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
| R6 | motifs, occurrences, alignements | R6.trivial, pattern_disconnected/signature/var/nature, occurs_vars/nature/edge, analogous_pattern/occurrence, equivalent_nature, align_self, W601/602/603 |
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
Le serveur compile et valide ; l'appareil reçoit un **paquet SQLite versionné en lecture seule** (`--pack`). Seule la progression de l'apprenant se synchronise (événements en ajout seul). Parcours : `--path <notion>` (ordre topologique de la fermeture des prérequis).

## 6. Ingestion PDF (conception)
Extraction texte/structure gratuite → appariement lexical noms/alias → règles simples → IA seulement sur passages ambigus → validation automatique (compilateur) → relecture humaine. Chaque élément porte statut + provenance.

## 7. CLI
`python3 -m nckl.compiler core domains corpus [-o out] [--snapshot-in f] [--snapshot-out f] [--pack f.sqlite] [--path notion]` · tests : `python3 -m pytest tests`.

## 8. Limites connues
Dynamique continue (physique) ; calibration numérique du transfert ; URI `example.org` provisoires ; pas d'inférence OWL ; ingestion PDF non implémentée ; une seule langue (français).

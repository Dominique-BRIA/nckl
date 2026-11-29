# Conversation — Bibliothèque de notions et méthode normalisée d'apprentissage (NCKL)



## Partie 1 — Conception (messages de l'utilisateur, dans l'ordre)

1. « Je veux créer une bibliothèque structurée de toutes les notions fondamentales du réseau, regroupées en familles homogènes. Chaque famille possède une identité visuelle et une méthode d'explication normalisées. Les cours ne font ensuite que mobiliser ces notions dans différents contextes. La répétition de ces mêmes représentations doit aider l'apprenant à reconnaître, comprendre et mémoriser les mécanismes du réseau. »
2. Réponses aux questions : livrable = site web interactif ; public = Licence à Master ; périmètre = réseau complet.
3. « Ne construit rien en concoit encore : » (avec un document de conception d'une autre IA joint).
4. « Un jour une personne a dit que tout les livres ne sont des remixe d'un dictionnaire mais moi je penses que tout les livres ne sont que les remix des structures non divisible qui se repete ; dans un livres ont lit les phrases, qui sont reconnaissable et qui facilite la lectures l'assemblage de ces phrase donne des paragraphes, etc... Il une structure bien fait »
5. « Je veux vraiment monter en abstration et sortir un modele mathematique, le but etant que cette base soit facile a integrer les autres notions comme la physiques, la programmation, le francais meme mais pour le moment on se cencentre en reseau et on met en place une pensé solide »
6. « Enfaite ce que je cherche c'est un peu normalisé l'apprentissage comme avec les grandeur fondamentale en physique mais en commencant dans un domaine comme le reseau et monte progressivement »
7. « C'etait juste un exemple que j'ai donner precedemment mon but reste de mettre en place une application qui facilite l'apprentissage par la methode que nous somme entrain de construire ensemble »
8. « Qu'es-ce que tu as compris de mon projet »
9. (Second document joint sur NCKL vs RDF/OWL/SHACL/JSON-LD.)
10. « Attend on a pas encore tranché entre le NCKL et RDF + OWL + SHACL »
11. « 1- Les enseignant peuvent envoyer le cour en pdf un systeme une IA ou un systeme ecrit par nous fait le travail 2- Une importance capitale, les connaissances migre entre domaine 3- Autant que possible je veux une premiere version satisfaisante 4- Une base de donnée en local pour le hors ligne et distant aussi »
12. « Le probleme est que l'IA est payant donc notre NCKL serait bien utile »
13. « 1- Une api je vais commencer par ceux gratuite 2- Quelques juste pour tester 3- Analyse et dis moi et oui je penses que NCKL doit s'ecrit avec RDF + OWL + SHACL et vient juste corrigé quelques defaut »
14. « oui » · « 1- oui 2- Je te laisse examiner 3- ok 4- Je te laisse examiner » · « vas y » · « oui vas-y »
15. « Es-ce que tu as bien compris mon prjet maintenant ? »
16. « Non c'est bien ca maintenant je peux te laisser aller vite, tu peux travailler sur le noyau et tout les tests, prendre des decision jusqu'à ce que sa soit parfait puis tu me reviens »

### Décisions de conception retenues
- Modèle : graphe typé, signature (natures, relations), validation = vérification de types.
- 9 natures universelles : entité, identifiant, donnée, règle, opération, état, quantité, événement, rôle.
- Familles = spécialisations d'une nature par domaine ; sécurité/couche = étiquettes transversales.
- Motifs (petits graphes typés) ; analogie = même variable dans deux occurrences d'un motif ; alignements équivalent / analogue / spécialise / utilise.
- NCKL écrit au-dessus de RDF + SHACL (OWL minimal) ; JSON-LD pour l'échange.
- Hors ligne : paquet SQLite en lecture seule ; seule la progression de l'apprenant se synchronise.
- Ingestion PDF : extraction gratuite → appariement lexical → règles → IA seulement pour l'ambigu → validation automatique → relecture humaine.
- Langue : français uniquement.

---

## Partie 2 — Construction du noyau et des tests

**Claude** — Je pars en autonomie : prototype de référence de NCKL, tests réels, journal des décisions, puis retour avec la spécification.

**Écriture de 84 cas de test déclaratifs** (`tests/cases/*.nckl`, marqueurs `# !CODE`). Premier lancement : 81/84, puis corrections.

**Bugs réels trouvés par les tests, corrigés**
- Champ présent mais invalide (`name: TCP`) signalé aussi comme « manquant » (E201 en cascade).
- Motif avec une variable de nature inconnue → fausses erreurs de signature et « trivial ».
- Erreur de cas de test (rôle à l'envers produit à la fois R3.source et R3.target : comportement correct, test corrigé).

**Message d'étape à l'utilisateur** — 84 tests passent, 3 bugs corrigés ; suite : corpus round 2, versionnement, SQLite, spécification.

**Corpus round 2** : automate TCP (RFC 9293), adresse IPv6 avec alias « adresse IP » → l'homonymie avec IPv4 est détectée (R10) puis déclarée par `HOMONYM`. Domaines amorces ajoutés : programmation, physique, français. Alignements : IPv4 ~ nom de variable, MAC ~ adresse mémoire (via le motif clé→valeur). Un motif `pat.flow` inexistant pour la physique a été retiré : la dynamique continue reste hors périmètre.

**Nouveaux modules** : `versions.py` (R9), `pack.py` (SQLite), `path.py` (parcours d'apprentissage). CLI : `--snapshot-in/-out`, `--pack`, `--path`.

**Résultat final** : 97 tests passent ; 60 notions, 4 domaines, 1 automate, 0 erreur.

**Livrables envoyés** : `nckl-v0.2.zip`, `SPEC.md`, `DECISIONS.md`, `REPORT.md`.

**Questions ouvertes** : conditions du palier gratuit de l'API d'IA ; dynamique continue (physique) ; calibrage du transfert ; URI `example.org` provisoires ; ingestion PDF non codée.

---

## Partie 3 — Échanges suivants

**Utilisateur** — Je fais quoi du zip ?
**Claude** — Le décompresser, `pip install lark rdflib pyshacl pytest`, lancer `python3 -m pytest tests` (97 tests), puis `python3 -m nckl.compiler core domains corpus` (options `--pack`, `--path`). Le garder comme sauvegarde/base de départ ; lire d'abord `REPORT.md`, puis `DECISIONS.md`, `SPEC.md`.

**Utilisateur** — Comment exporter cette conversation ?
**Claude** — Pas d'export d'une seule conversation : Paramètres > Confidentialité > Exporter les données (lien par e-mail). L'export exclut les fichiers envoyés et les fichiers Word/Excel/PowerPoint/PDF créés par Claude. Source : https://support.claude.com/en/articles/9450526-export-your-claude-data

**Utilisateur** — Écris toute cette conversation dans .md
**Claude** — Ce fichier.

# Rapport — NCKL au 29 novembre 2026

**État** : les huit lots du plan ont été ouverts et sept sont terminés. 183 tests
passent. Le corpus compte 170 notions dans 4 domaines et 25 familles, sans une
seule erreur de compilation. Le site produit 212 pages consultables hors ligne,
avec 591 exercices dont aucun n'a été rédigé à la main.

| Lot | Objet | État |
|---|---|---|
| 0 | Intégration continue et outillage | **fait** |
| 1 | Grammaire visuelle et gabarit d'explication | **fait** |
| 2 | Application de consultation hors ligne | **fait** (le web ; l'application mobile reste à faire) |
| 3 | Exercices engendrés depuis le graphe | **fait** |
| 4 | Maîtrise, transfert et révisions | **fait** sur l'appareil ; la synchronisation attend un serveur |
| 5 | Ingestion des cours, avec relecture | **fait** ; le fournisseur d'IA n'est pas branché, exprès |
| 6 | Corpus réseau complet | **commencé** : 170 notions, pas encore un semestre entier |
| 7 | Service de compilation et distribution | **fait** ; la publication attend d'être activée |
| 8 | Questions ouvertes | **instrumenté** ; non calibré, faute d'apprenants |

## Ce qui tourne, et comment le voir

```bash
pip install -r requirements.txt
python -m pytest tests                                  # 183 tests
python -m nckl.compiler core domains corpus --site site --pack pack.sqlite
python -m nckl.serve --site site --pack pack.sqlite     # le site, la validation, le manifeste
python -m nckl.ingest un-cours.pdf --domain net --source src.internal
python -m nckl.transfer                                 # mesure du transfert
```

## Ce que les tests ont trouvé, et qui a été corrigé

Chaque défaut ci-dessous a été trouvé en faisant tourner le programme, pas en
relisant le code.

**Grammaire visuelle.** Le dessin ne portait pas la nature de la notion qu'il
montrait, si bien qu'une table d'état ne se reconnaissait pas comme un état. Une
rubrique vide disparaissait de la fiche, ce qui cassait la normalisation de la
lecture et cachait les trous du corpus : elle reste maintenant affichée et dit
quoi déclarer.

**Exercices.** Les leurres citaient parfois la notion de l'énoncé. Les questions
fermées avaient toujours « non » pour réponse, et leur bonne réponse était la
plus longue des deux : on les réussissait sans rien savoir. Enfin « Résolution de
nom » existe en réseau et en programmation, si bien qu'une question proposait
deux choix de texte identique.

**Compilateur.** Une occurrence de motif déclarée deux fois passait inaperçue et
dédoublait tout ce qui en découle — schémas, exercices, analogies. Le corpus en
contenait une. La règle manquait, elle existe (W604).

**Ingestion.** Les articles restaient dans les noms, si bien qu'une notion déjà
écrite était reproposée. La famille était déduite de la phrase entière : « une
table qui associe chaque adresse MAC » devenait un identifiant. Un nom suivi de
son sigle entre parenthèses faisait perdre toute la phrase. Une description de
champ n'était vue que si la phrase était aussi une définition. Et sur un vrai
PDF, le titre du chapitre restait collé à la première définition, parce qu'un
PDF ne met pas de ligne vide entre ses paragraphes.

**Windows.** La console est en cp1252 : tous les diagnostics accentués sortaient
illisibles. Deux lectures de fichier ignoraient l'encodage et ne marchaient que
par chance.

## Ce que le compilateur a refusé, et qui méritait de l'être

Six choses écrites pendant l'extension du corpus ont été refusées. La plus
instructive : **la résolution DNS ne peut pas occuper le motif de résolution
d'identifiants**, parce que ce motif exige que les deux identifiants désignent la
même chose, or un nom de domaine désigne un hôte tandis qu'une adresse désigne
une interface. Les deux se ressemblent par la table, pas par la chose désignée.

Deux analogies que l'intuition donnait pour évidentes — « pointeur » et « adresse
IPv4 », « résolution de nom » et « résolution DNS » — sont restées en commentaire
dans le corpus, avec ce qu'il faudrait écrire pour les rendre vraies. C'est
exactement la règle que le projet s'est donnée : une analogie qui ne tient que
par l'intuition n'entre pas dans la base.

## Ce qui reste, et à qui

**À vous, et à personne d'autre.**

1. **Valider des notions.** Le corpus ne compte qu'une notion `validated`. La
   règle du projet exige un relecteur humain nommé, et aucun programme ne peut
   l'être. Les autres sont `proposed` : correctes et sourcées, mais pas relues.
2. **Activer la publication.** Le dépôt contient le pas de construction qui
   publie le site et le paquet ; il faut autoriser les pages du dépôt dans ses
   réglages. C'est ce qui rendra l'espace de noms des identifiants consultable.
3. **Décider pour l'IA.** Avant d'envoyer le moindre cours à un fournisseur,
   même gratuit, lire ses conditions de réutilisation des contenus : ces cours
   appartiennent aux enseignants, pas à vous. Le code ne parle à personne tant
   que ce choix n'est pas fait.
4. **Remplacer les sources internes.** Vingt-trois notions portent une source
   interne et le compilateur le signale : elles ne pourront pas être validées en
   l'état.

**Ce qui attend des données.** Le transfert reste forfaitaire. L'instrument de
mesure existe (`python -m nckl.transfer`) et pose la seule question que les
données peuvent trancher : sur sa première rencontre avec une notion, un
apprenant réussit-il plus souvent quand il maîtrisait déjà une notion analogue ?
En dessous de vingt premières rencontres par groupe, il répond « pas assez de
données » au lieu de donner un chiffre.

**Ce qui attend une décision de produit.** La dynamique continue n'est pas
modélisée : le domaine physique reste une amorce, et c'est assumé. Le français et
la programmation sont ouverts juste assez pour que le transfert fonctionne dans
les deux sens, pas davantage.

**Ce qui attend du travail.** Le corpus couvre Ethernet, la commutation, IPv4,
IPv6, TCP, le routage interne et externe, le nommage, l'attribution d'adresses,
la traduction d'adresses, la sécurité, la qualité de service, le sans-fil et la
supervision. Un semestre entier de licence demanderait d'y aller cours par cours,
par l'ingestion puis la relecture. Une application mobile lirait le même paquet
SQLite, qui est déjà produit et versionné.

**L'espace de noms** est fixé à `https://dominique-bria.github.io/nckl/` depuis le
29 novembre 2026. C'est un nom, pas une adresse à joindre : le changer renommerait
toutes les notions et invaliderait les instantanés de version.

Fichiers : `SPEC.md` (le langage et ses règles), `DECISIONS.md` (39 décisions et
leurs raisons), `PLAN.md` (les huit lots), `conversation-conception.md` (comment
le modèle a été trouvé).

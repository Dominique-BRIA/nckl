# Plan pour finir NCKL

> **Où en est ce plan (29 novembre 2026).** Les huit lots ont été ouverts.
> Sept sont terminés ; le lot 6, le corpus, est commencé et demande du travail
> de contenu plus que du code. L'état réel, lot par lot, avec ce qui reste et à
> qui, est dans [REPORT.md](REPORT.md) — ce fichier-ci reste le plan tel qu'il a
> été arrêté, pour qu'on puisse juger ce qui a été tenu.
>
> Deux écarts assumés par rapport au plan, tous deux expliqués dans
> [DECISIONS.md](DECISIONS.md) :
>
> - **Lot 1, les couleurs.** Le plan prévoyait une couleur par famille. Neuf
>   teintes catégorielles ne se distinguent pas de façon fiable quand elles
>   coexistent dans un même schéma, et la palette de référence interdit d'en
>   inventer au-delà des siennes. C'est la *forme* du dessin et le mot écrit qui
>   portent la nature (D19).
> - **Lot 2, la technologie.** Le plan recommandait Next.js avec SQLite en
>   WebAssembly. Le site est finalement statique, sans cadriciel ni étape de
>   construction, avec ses données en JavaScript : il s'ouvre par double-clic
>   depuis le disque autant que servi, et il n'a aucune dépendance à maintenir
>   (D23).

État au 29/11/2026 : le **noyau** est fait et vérifié (97 tests, 60 notions,
4 domaines, 0 erreur). Ce qui est fait, c'est le langage et son compilateur —
c'est-à-dire la moitié arrière du projet. Ce qui manque, c'est tout ce que
l'apprenant voit : la grammaire visuelle, les exercices, l'application, et le
corpus à l'échelle d'un vrai cours.

Ce plan va de ce qui prouve l'idée vers ce qui la met à l'échelle. L'ordre n'est
pas négociable sur un point : **le lot 1 avant tout le reste**, parce que si la
représentation normalisée ne tient pas, rien de ce qui suit ne sert.

---

## Ce qui reste, en un coup d'œil

| Lot | Objet | Taille | Dépend de |
|---|---|---|---|
| 0 | Intégration continue et outillage | petit | — |
| 1 | Grammaire visuelle et gabarit d'explication par famille | moyen | — |
| 2 | Application de consultation, hors ligne d'abord | gros | 1 |
| 3 | Exercices engendrés depuis le graphe typé | moyen | 1, 2 |
| 4 | Modèle de l'apprenant, maîtrise et transfert | moyen | 2, 3 |
| 5 | Ingestion des cours PDF, avec relecture humaine | gros | 2 |
| 6 | Corpus réseau complet, Licence à Master | gros | 1, 5 |
| 7 | Service de compilation et distribution des paquets | moyen | 2, 5 |
| 8 | Questions laissées ouvertes en v0.2 | variable | 4, 6 |

---

## Lot 0 — Intégration continue et outillage

Petit, à faire d'abord parce que tout le reste s'appuie dessus.

- Action GitHub qui installe `requirements.txt` et lance les 97 tests à chaque
  poussée. Sans ça, une régression dans le compilateur passera inaperçue
  pendant les lots suivants.
- La même action compile `core domains corpus` et échoue sur la moindre erreur :
  le corpus devient un test.
- Coloration syntaxique NCKL pour VS Code (fichier TextMate, une centaine de
  lignes). Vous allez écrire des centaines de notions à la main : sans
  coloration, les fautes de frappe coûtent cher.

**Fini quand** : une poussée qui casse une règle fait rougir le dépôt.

---

## Lot 1 — Grammaire visuelle et gabarit d'explication

C'est le cœur de votre idée de départ : *« chaque famille possède une identité
visuelle et une méthode d'explication normalisées »*. Le noyau sait déjà qu'une
notion appartenant à `net.identifier` est de nature `identifier` et répond aux
questions d'identité de sa famille. Il ne sait pas encore la **dessiner** ni la
**raconter** toujours de la même façon.

- Un **schéma normalisé par nature** (9 schémas, pas 60) : un identifiant se
  dessine comme une étiquette pointant vers l'entité qu'elle désigne ; un état
  comme une table à deux colonnes clé et valeur ; une règle comme une boîte avec
  ses messages ; un événement comme une flèche entrante ; un rôle comme une
  position dans un échange. La famille n'ajoute que la couleur et le vocabulaire.
- Le schéma est **engendré depuis le graphe**, jamais dessiné à la main : on part
  des relations déjà déclarées (`designates`, `has_key`, `encapsulates`…). Ce qui
  n'est pas dans le graphe n'apparaît pas — c'est ce qui force le corpus à être
  complet.
- Un **gabarit d'explication par famille**, rempli par les questions d'identité
  déjà écrites dans `domains/*.nckl` : l'apprenant lit toujours les mêmes
  rubriques dans le même ordre pour toutes les notions d'une même famille.
- Un module `nckl/render.py` qui sort du SVG, plus un test par nature.

**Décision à prendre** : les schémas en SVG engendré côté serveur (simple,
imprimable, testable) ou en composant interactif côté client (survol, pliage).
Je recommande le SVG engendré d'abord, l'interactivité se rajoute par-dessus.

**Fini quand** : les 60 notions existantes ont chacune sa fiche et son schéma,
et deux notions de la même famille se ressemblent au premier regard.

---

## Lot 2 — Application de consultation, hors ligne d'abord

Le livrable que vous avez demandé au départ : un site web interactif, Licence à
Master. En lecture seule pour commencer, c'est déjà utile.

- L'application lit le **paquet SQLite** produit par `--pack`. Hors ligne par
  construction : le paquet est embarqué, aucune requête au serveur pour
  consulter une notion.
- Écrans : parcourir par domaine puis par famille ; fiche d'une notion avec son
  schéma et son gabarit ; recherche par nom et par alias, avec **désambiguïsation
  des homonymes** (« port », « segment », « adresse IP » sont déjà déclarés dans
  le corpus, l'application doit poser la question au lieu de choisir) ;
  parcours d'apprentissage vers une notion, déjà calculé par `--path` ;
  voisinage d'une notion dans le graphe.
- Un écran qui n'existe nulle part ailleurs et qui justifie tout le projet :
  **les analogies**. « Adresse IPv4 » et « nom de variable » côte à côte, avec le
  motif clé-valeur qui les relie, dessiné deux fois à l'identique.

**Décision à prendre** : la technologie. Je recommande Next.js en export
statique avec SQLite compilé en WebAssembly côté navigateur — vous connaissez
Next.js, l'export statique s'héberge gratuitement, et SQLite dans le navigateur
donne le hors ligne sans serveur. Une application mobile viendrait plus tard,
sur le même paquet.

**Fini quand** : vous pouvez réviser TCP depuis votre téléphone en mode avion.

---

## Lot 3 — Exercices engendrés depuis le graphe typé

Votre règle de conception D3 dit qu'une famille doit fonder *« mêmes types
d'exercices »*. Le graphe typé permet de les engendrer au lieu de les écrire.

- Par nature : reconnaître la nature d'une notion ; répondre aux questions
  d'identité de sa famille ; pour un état, dire quelle est la clé et quelle est
  la valeur ; pour une règle, retrouver ce qu'elle encapsule et ce qu'elle
  produit.
- Depuis les automates : dérouler l'automate TCP transition par transition, et
  détecter les transitions impossibles. Le corpus en contient déjà un, vérifié
  contre la RFC 9293.
- Depuis les motifs : compléter une occurrence à trous. C'est l'exercice qui
  entraîne le transfert, puisqu'il est le même d'un domaine à l'autre.
- Depuis les prérequis : question qui ne tombe que si les prérequis sont acquis.
- Chaque exercice porte la ou les notions qu'il met en jeu : c'est ce qui permet
  au lot 4 de mesurer quelque chose.

**Fini quand** : une famille entière est interrogeable sans qu'aucune question
ait été rédigée à la main.

---

## Lot 4 — Modèle de l'apprenant, maîtrise et transfert

- Maîtrise par notion, alimentée par les réponses aux exercices du lot 3.
- **Événements de progression en ajout seul**, synchronisés vers le serveur
  quand le réseau revient (décision D15 : le paquet reste en lecture seule, donc
  aucune fusion à arbitrer).
- Le transfert, promesse centrale du projet : maîtriser « adresse IPv4 » doit
  donner une avance sur « nom de variable », parce que les deux remplissent la
  même variable du même motif. La v0.2 l'a laissé **discret** (aucun, partiel,
  complet) faute de données.
- Révisions espacées, en suivant le graphe des prérequis plutôt que des
  intervalles fixes.

**Fini quand** : un apprenant qui a fait le réseau aborde la programmation avec
une avance mesurable, et que vous pouvez montrer d'où elle vient.

---

## Lot 5 — Ingestion des cours PDF, avec relecture humaine

Conçue dans `SPEC.md` §6, pas écrite. C'est la pièce qui décide si le projet
tient à l'échelle, et celle où l'IA payante doit rester marginale.

Chaînon par chaînon, du moins cher au plus cher :

1. Extraction du texte et de la structure (titres, listes, tableaux) — gratuit.
2. Appariement lexical sur les noms et les alias déjà présents dans la base.
   Plus le corpus grandit, plus cette étape suffit seule : c'est l'effet de
   cliquet qui réduit la facture d'IA au fil du temps.
3. Règles simples : « *X est un identifiant de N bits* » donne une notion de
   nature `identifier` avec son attribut. Quelques dizaines de patrons couvrent
   l'essentiel d'un cours de réseau.
4. **IA seulement sur les passages ambigus**, derrière une interface de
   fournisseur, avec un plafond d'appels par document. Elle ne produit que du
   `proposed` (décision D8), jamais du `validated`.
5. Validation automatique : la proposition passe par le compilateur. Ce qui ne
   compile pas n'est pas proposé.
6. **Écran de relecture pour l'enseignant** : accepter, corriger, refuser. Sans
   cet écran l'ingestion produit un corpus que personne ne peut réparer — c'est
   pour ça qu'elle vient après le lot 2 et pas avant.

**Décision à prendre** : quelle API gratuite, et surtout à quelles conditions.
Avant d'y envoyer un seul cours, il faut lire les conditions de réutilisation
des contenus envoyés sur le palier gratuit, parce que les cours ne sont pas les
vôtres mais ceux des enseignants. Question déjà posée dans `REPORT.md`, toujours
ouverte.

**Fini quand** : un cours de réseau en PDF donne 30 notions proposées dont vous
en gardez la plupart, pour une poignée d'appels d'IA.

---

## Lot 6 — Corpus réseau complet, Licence à Master

Les 60 notions actuelles couvrent le chemin Ethernet → ARP → IPv4 → TCP. Le
périmètre annoncé est le réseau complet, ce qui demande plutôt quelques
centaines de notions : commutation et VLAN, routage interne et externe, IPv6 et
NDP, DNS et DHCP, qualité de service, sans-fil, sécurité et chiffrement,
supervision.

- Y aller **cours par cours**, pas notion par notion : un cours entier passé par
  le lot 5 puis relu, c'est un lot de travail qui se termine.
- Faire passer les notions de `proposed` à `validated` par relecture humaine, en
  s'appuyant sur R8 et R12 que le compilateur impose déjà.
- Déclarer les motifs et occurrences au fur et à mesure : c'est ce qui crée les
  analogies, et donc la valeur. Une notion ajoutée sans occurrence ne transfère
  rien.
- Tenir l'instantané R9 sous `--snapshot-out` dans le dépôt, pour qu'aucune
  notion validée ne change en silence.

**Fini quand** : un étudiant de Licence peut suivre un semestre entier dans
l'application sans rencontrer de trou.

---

## Lot 7 — Service de compilation et distribution des paquets

- Un service qui reçoit du NCKL, compile, valide, et refuse ce qui ne passe pas.
  Les enseignants n'installent rien.
- Versionnement et distribution des paquets : l'appareil demande s'il existe une
  version plus récente, la télécharge, remplace la précédente. Les événements de
  progression du lot 4 survivent au remplacement puisqu'ils sont à part.
- Sauvegarde du dépôt de sources NCKL, qui devient le vrai actif du projet.

**Fini quand** : vous publiez une correction de notion le matin et les
apprenants l'ont le soir.

---

## Lot 8 — Les questions laissées ouvertes

À traiter quand les lots précédents donnent de quoi décider, pas avant :

- **Calibrage du transfert** : remplacer le discret par du continu, une fois
  qu'il y a de vraies données d'apprenants (lot 4).
- **Dynamique continue pour la physique** : la v0.2 ne modélise que les
  automates. Le domaine `phys` reste une amorce jusque-là, et c'est assumé
  (décision D16).
- **Autres domaines** : `prog` et `fr` sont des amorces qui prouvent que le
  noyau accueille un domaine sans changer. Les ouvrir pour de bon est une
  décision de produit, pas une dette technique.
- **Plusieurs langues** : hors périmètre, le français est un choix assumé.

---

## Ce que je ferais à votre place, dans l'ordre

Le lot 0 puis le lot 1 forment le prochain vrai chantier, et le lot 1 est le
moment de vérité : on verra en dessinant les 9 schémas si la normalisation tient
ou si certaines notions résistent. Les lots 2 et 3 donnent la première version
satisfaisante que vous avez demandée, avec les 60 notions actuelles — une
application petite mais complète vaut mieux qu'un gros corpus sans application.
Le lot 5 ne vient qu'après, quand il y a un écran pour réparer ce qu'il propose.

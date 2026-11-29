# Journal des décisions

| # | Décision | Raison |
|---|---|---|
| D1 | NCKL = surface mince compilée vers RDF+SHACL, OWL minimal | Demande explicite ; évite le raisonnement OWL lourd |
| D2 | 9 natures universelles, dont « Rôle » | Test de transfert (programmation, physique, français) ; rôle ≠ entité (client/serveur, sujet/COD) |
| D3 | Famille = même nature + mêmes questions d'identité ; sécurité/couche = étiquettes | Une famille doit fonder un gabarit visuel et d'exercice |
| D4 | Champs d'une unité de données = notions (grain `field`) | Les champs se réutilisent entre protocoles |
| D5 | Analogie = variable liée à la même place dans deux occurrences d'un motif | Définition vérifiable par machine ; exige `via` |
| D6 | Motif ≥ 2 arêtes et connexe | Une arête seule s'applique partout |
| D7 | Transfert discret (none/partial/full) | Pas de données pour calibrer ; à calibrer plus tard |
| D8 | Statuts stub/proposed/validated/deprecated ; l'IA ne peut pas valider | Qualité + coût : IA cantonnée aux cas ambigus |
| D9 | Références en avant autorisées via `stub` | Un cours cite des notions pas encore écrites |
| D10 | Homonymes déclarés explicitement (`HOMONYM`) | « port », « segment », « adresse IP » : ambiguïté voulue et documentée |
| D11 | `rdfs:domain/range` non utilisés pour valider | Ils infèrent des types au lieu de les contrôler |
| D12 | SHACL généré depuis la signature, pas écrit à la main | Une seule source de vérité |
| D13 | Suppression des erreurs en cascade | Messages exploitables par des enseignants |
| D14 | R4 : attribut inconnu → suggérer la relation | Erreur fréquente (`flow_control = true` au lieu de `implements`) |
| D15 | Paquet SQLite en lecture seule + événements de progression | Hors ligne simple, pas de conflits de fusion |
| D16 | Dynamique continue hors v0.2 | Honnêteté : automates seulement |
| D17 | Un motif à nature inconnue est ignoré en aval | Évite les cascades |
| D18 | Champ présent mais invalide ⇒ pas d'E201 « manquant » | Bug trouvé par les tests |

## Décisions prises pendant la construction des lots 0 à 8

| # | Décision | Raison |
|---|---|---|
| D19 | La nature est portée par la **forme** du schéma et par le mot écrit, jamais par la couleur | Neuf teintes catégorielles ne se distinguent pas de façon fiable quand elles coexistent dans un même dessin, et la palette de référence interdit d'en inventer une au-delà des siennes. Il reste une seule teinte à l'écran, validée en clair et en sombre |
| D20 | Neuf schémas, un par nature, et non un par famille | Soixante gabarits ne se mémorisent pas ; neuf formes s'apprennent en dix minutes et couvrent tous les domaines |
| D21 | Le schéma est engendré depuis le graphe, jamais dessiné à la main | Ce qui n'est pas déclaré n'apparaît pas : le dessin devient la mesure de ce qui manque au corpus |
| D22 | Une rubrique d'explication reste affichée même vide, et dit quoi déclarer | La masquer casserait la normalisation de la lecture et cacherait les trous à l'auteur du corpus |
| D23 | Site statique sans cadriciel ni étape de construction, données livrées en JavaScript | Le site s'ouvre par double-clic depuis le disque autant que servi ; `fetch` et les modules ES sont bloqués sur `file://`. Aucune dépendance à maintenir |
| D24 | Les exercices sont engendrés depuis le graphe, aucun rédigé à la main | Ajouter une notion correcte ajoute des exercices sans rien écrire ; et un exercice écrit à la main se désynchronise du corpus |
| D25 | Les leurres d'un exercice sont de la même nature et du même domaine que la réponse | Sinon la question se résout par élimination sans rien savoir du sujet |
| D26 | Un libellé qui existe dans deux domaines porte son domaine dans les choix | « Résolution de nom » existe en réseau et en programmation : deux choix de même texte rendent la question insoluble |
| D27 | La progression est un journal de faits datés, en ajout seul, conservé sur l'appareil | Aucune fusion à arbitrer, et l'export est exactement ce qu'un serveur recevra |
| D28 | Le niveau « solide » exige une réussite un autre jour | Cinq réussites le même soir ne valent pas une notion revue le lendemain |
| D29 | Rien n'est proposé dont les prérequis ne sont pas acquis | Un exercice sur une notion inaccessible décourage sans rien apprendre |
| D30 | L'ingestion déduit la famille du **genre** (« est un… »), pas de la phrase entière | « une table qui associe chaque adresse MAC » est une table, pas une adresse |
| D31 | Un passage que les règles ne tranchent pas est déclaré ambigu, jamais rangé dans une famille devinée | Une erreur qui a l'air sûre coûte plus cher à réparer qu'un doute affiché |
| D32 | Le mot de genre collé devant un nom est retiré pour la comparaison, pas pour nommer | « le protocole STP » doit retrouver « STP » dans la base, alors que « table de commutation » garde son mot « table » |
| D33 | Aucun appel d'IA sans demande explicite, sous plafond, et l'IA ne rédige pas le NCKL | Elle choisit une famille dans une liste ; le texte est écrit localement, donc sa forme reste sous contrôle. Et le défaut est de ne parler à personne |
| D34 | Le service de validation n'écrit jamais dans le corpus | Le corpus est un dépôt de sources relu et versionné ; une page web n'y ajoute pas une notion |
| D35 | Le service écoute sur la boucle locale par défaut | Ouvrir un service au réseau est une décision à prendre, pas un réglage par défaut |
| D36 | Le paquet est annoncé par un manifeste (version, taille, empreinte) | Un appareil décide s'il doit retélécharger sans ouvrir le paquet ; le cache du site porte le même numéro |
| D37 | Le transfert n'est pas calibré : on livre l'instrument de mesure, pas un chiffre | Sans apprenants, tout coefficient serait inventé. L'instrument répond « pas assez de données » en dessous de son seuil |
| D38 | Une analogie qui ne tient que par l'intuition n'entre pas dans la base | Deux analogies évidentes ont été refusées par le compilateur et laissées en commentaire, avec ce qu'il faudrait écrire pour les rendre vraies |
| D39 | Les lignes d'un PDF sont recollées en paragraphes avant toute analyse | Un PDF ne met pas de ligne vide entre les paragraphes : sans recollage, le titre du chapitre reste collé à la première définition |

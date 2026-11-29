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

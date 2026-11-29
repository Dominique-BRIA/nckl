# Rapport — noyau NCKL v0.2

**État** : prototype de référence fonctionnel. 97 tests passent (84 cas déclaratifs + 13 tests de corpus, versionnement, export, parcours). Corpus : 60 notions, 4 domaines (réseau, programmation, physique, français), 1 automate (TCP, RFC 9293), 0 erreur.

## Trouvé par les tests (et corrigé)
- Notion à famille inconnue → cascade d'erreurs SHACL.
- Motif à nature inconnue → fausses erreurs de signature et « trivial ».
- Champ invalide signalé aussi comme « manquant ».
- Liste/scalaire confondus passaient SHACL sans erreur.
- Doublons de diagnostics ; suggestion `uses` avant `implements`.

## Validé en vrai
Homonymie « adresse IP » détectée puis déclarée ; analogie réseau↔programmation (IPv4 ~ nom de variable, MAC ~ adresse mémoire) via le motif clé→valeur ; versionnement R9 ; export SQLite ; parcours d'apprentissage.

## Questions ouvertes (à vous)
1. **IA gratuite** : vérifier les conditions du palier gratuit (réutilisation des cours envoyés). Garder le fournisseur derrière une interface.
2. **Physique** : la dynamique continue n'est pas modélisée ; à traiter avant d'ouvrir ce domaine.
3. **Calibrage du transfert** : discret pour l'instant ; il faudra des données d'apprenants.
4. **URI** : fixée à `https://dominique-bria.github.io/nckl/` (29/11/2026). C'est un nom,
   pas une adresse à joindre ; la changer renommerait toutes les notions.
5. **Ingestion PDF** : conçue (SPEC §6), non codée — prochaine étape logique avec 2–3 vrais cours.

Fichiers : SPEC.md, DECISIONS.md, code `nckl/`, tests `tests/`, corpus `corpus/`.

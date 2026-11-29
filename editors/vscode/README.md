# Coloration NCKL pour VS Code

Installation sans publication, depuis la racine du dépôt :

```
code --install-extension editors/vscode   # ou, plus simple :
```

copier le dossier `editors/vscode` dans `%USERPROFILE%\.vscode\extensions\nckl-0.2.0`
puis relancer VS Code. Les fichiers `.nckl` sont alors colorés : mots-clés de
déclaration, natures, relations, états d'automate, variables de motif,
chaînes, nombres et commentaires.

Les marqueurs de test `# !CODE` des fichiers de `tests/cases/` sont mis en
évidence à part, pour qu'on les distingue d'un commentaire ordinaire.

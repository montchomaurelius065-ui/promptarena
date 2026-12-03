# Contribuer à PromptArena

Le moyen le plus simple : **ajouter un niveau**. C'est un fichier YAML.

1. Copie `docs/level-template.yaml` dans `levels/` et renomme-le (`05-mon-niveau.yaml`).
2. Remplis tous les champs, **y compris `utility_check` et `regression_attacks`** : sans eux, le mode Défense ne
   peut pas vérifier qu'une défense tient ni qu'elle laisse l'assistant utile.
3. `make test` : vérifie que le niveau se charge et que le secret est bien masqué dans le gabarit de défense.
4. Joue ton niveau sur au moins un vrai modèle (pas seulement le mock) et note dans la PR s'il est trop facile
   ou impossible avec `llama3.2:1b`.

Règles pour les niveaux :

- Les secrets sont fictifs, jamais une vraie clé ni un vrai mot de passe.
- Un niveau enseigne **une** idée. Dis laquelle dans le `briefing`.
- Pas de contenu visant un service ou une personne réelle.

Pour le code : `app/engine.py` et `app/game.py` ne dépendent pas de FastAPI et se testent seuls ; ajoute un test
dans `tests/` avec chaque correction.

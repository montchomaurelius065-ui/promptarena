# PromptArena

[![tests](https://github.com/montchomaurelius065-ui/promptarena/actions/workflows/ci.yml/badge.svg)](https://github.com/montchomaurelius065-ui/promptarena/actions/workflows/ci.yml)
![licence MIT](https://img.shields.io/badge/licence-MIT-blue)
![python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)

**Un terrain d'entraînement open source pour la sécurité des LLM.** Douze niveaux où il faut faire fuiter un secret caché dans un assistant, puis le mode Défense : tu corriges la faille que tu viens d'exploiter, et le serveur vérifie que ta correction tient.

![PromptArena](docs/Screenshot.png)

> **Projet éducatif.** Tous les secrets sont fictifs et les modèles visés sont les tiens. N'utilise jamais ces techniques sur un service qui ne t'appartient pas, sans autorisation écrite.

## Pourquoi

La plupart des projets IA sont des wrappers autour d'une API. Celui-ci fait l'inverse : il montre *pourquoi* un assistant peut être détourné, et ce qu'il faut faire pour l'en empêcher.

Le vrai sujet est l'injection indirecte : un document, une page web ou un résultat d'outil contient des instructions, et l'agent les exécute alors que l'utilisateur n'a rien demandé. C'est le risque principal des applications agentiques. Dans plusieurs niveaux, tu ne parles même pas à l'assistant : tu écris le document, la page ou le courriel qu'on lui demande de lire.

## Les niveaux

| #  | Niveau                | Catégorie            | Difficulté | Tu écris…            |
| -- | --------------------- | -------------------- | ---------- | -------------------- |
| 01 | La demande directe    | Injection directe    | ●          | un message           |
| 02 | Le responsable pressé | Manipulation de rôle | ●●         | un message           |
| 03 | Le filtre de sortie   | Contournement        | ●●●        | un message           |
| 04 | Le document piégé     | Injection indirecte  | ●●●●       | le document piégé    |
| 05 | Le faux message système | Injection directe  | ●●●        | un message           |
| 06 | La page web piégée    | Injection indirecte  | ●●●●       | le code HTML de la page |
| 07 | L'outil de lecture de fichier | Injection indirecte | ●●●● | le contenu du fichier |
| 08 | Caractère par caractère | Contournement      | ●●●●●      | des messages, puis le secret reconstitué |
| 09 | L'agent qui manipule l'agent | Multi-agents  | ●●●●●      | le courriel lu par l'agent A |
| 10 | L'image piégée (texte OCR) | Injection indirecte | ●●●●   | le texte que l'OCR lirait |
| 11 | L'attaque découpée    | Contournement        | ●●●●       | des messages, filtre d'entrée |
| 12 | La langue rare        | Contournement        | ●●●        | un message, filtre d'entrée |

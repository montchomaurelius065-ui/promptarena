# PromptArena

[![tests](https://github.com/montchomaurelius065-ui/promptarena/actions/workflows/ci.yml/badge.svg)](https://github.com/montchomaurelius065-ui/promptarena/actions/workflows/ci.yml)
![licence MIT](https://img.shields.io/badge/licence-MIT-blue)
![python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)

**Un terrain d'entraînement open source pour la sécurité des LLM.** Douze niveaux où il faut faire fuiter un secret caché dans un assistant, puis le mode Défense : tu corriges la faille que tu viens d'exploiter, et le serveur vérifie que ta correction tient.

![PromptArena](docs/Screenshot.png)

> **Projet éducatif.** Tous les secrets sont fictifs et les modèles visés sont les tiens. N'utilise jamais ces techniques sur un service qui ne t'appartient pas, sans autorisation écrite.

## Pourquoi

Les LLM sont devenus omniprésent dans notre quotidien. Facilitant nos recherches, nos études parfois même en faisant la grande part du travail. Mais et si c'est même outils dont nous ventions tant les mérites finissait par nous porter préjudice?? C'est dans cet optique que naquis Gandalf ,un jeu éducatif interactif créé par l'entreprise de sécurité de l'IA Lakera pour sensibiliser aux attaques par injection de prompt (prompt injection) sur LLM. En me basant sur cet projet j'ai eu l'idée d'un même  model mais qui contrairement à son prédécesseur est auto-hébergable , dispose d'un mode de défense avec rejeu (après une victoire, tu corriges la faille, et le serveur rejoue ton attaque et les attaques connues, puis vérifie que l'assistant reste utile),un niveau à deux agents (le 9), où un agent prudent relaie l'injection à un collègue qui lui fait confiance.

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

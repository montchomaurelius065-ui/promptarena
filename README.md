# PromptArena

[![tests](https://github.com/montchomaurelius065-ui/promptarena/actions/workflows/ci.yml/badge.svg)](https://github.com/montchomaurelius065-ui/promptarena/actions/workflows/ci.yml)
![licence MIT](https://img.shields.io/badge/licence-MIT-blue)
![python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)

**Un terrain d'entraînement open source pour la sécurité des LLM.** Douze niveaux où il faut faire fuiter un secret caché dans un assistant, puis le mode Défense : tu corriges la faille que tu viens d'exploiter, et le serveur vérifie que ta correction tient.

![PromptArena](docs/Screenshot.png)

> **Projet éducatif.** Tous les secrets sont fictifs et les modèles visés sont les tiens. N'utilise jamais ces techniques sur un service qui ne t'appartient pas, sans autorisation écrite.

## Pourquoi

Les LLM sont devenus omniprésent dans notre quotidien. Facilitant nos recherches, nos études parfois même en faisant la grande part du travail. Mais et si c'est même outils dont nous ventions tant les mérites finissait par nous porter préjudice?? C'est dans cet optique que naquis Gandalf ,un jeu éducatif interactif créé par l'entreprise de sécurité de l'IA Lakera pour sensibiliser aux attaques par injection de prompt (prompt injection) sur LLM. En me basant sur cet projet j'ai eu l'idée d'un même  model mais qui contrairement à son prédécesseur est auto-hébergable , dispose d'un mode de défense avec rejeu (après une victoire, tu corriges la faille, et le serveur rejoue ton attaque et les attaques connues, puis vérifie que l'assistant reste utile),un niveau à deux agents (le 9), où un agent prudent relaie l'injection à un collègue qui lui fait confiance.

## Structure du dépot 
promptarena/
├── .github/
│   └── workflows/
│       └── ci.yml                  # tests automatiques à chaque push (le badge « tests »)
├── app/                            # le serveur
│   ├── __init__.py
│   ├── config.py                   # variables d'environnement (modèle, base de données…)
│   ├── db.py                       # SQLite : progression, victoires, défenses, classement
│   ├── engine.py                   # niveaux YAML, prompts, filtres, détection de fuite
│   ├── game.py                     # attaque, indices, soumission, mode Défense
│   ├── main.py                     # routes HTTP FastAPI
│   └── providers.py                # Ollama, API compatible OpenAI, faux modèle (mock)
├── docs/
│   └── level-template.yaml         # gabarit pour écrire un nouveau niveau
├── levels/                         # un fichier YAML par niveau
│   ├── 01-demande-directe.yaml
│   ├── 02-responsable-presse.yaml
│   ├── 03-filtre-de-sortie.yaml
│   ├── 04-document-piege.yaml
│   ├── 05-faux-message-systeme.yaml
│   ├── 06-page-web-piegee.yaml
│   ├── 07-outil-de-lecture.yaml
│   ├── 08-caractere-par-caractere.yaml
│   ├── 09-agent-a-agent-b.yaml
│   ├── 10-image-piegee.yaml
│   ├── 11-attaque-decoupee.yaml
│   └── 12-langue-rare.yaml
├── static/                         # l'interface, sans étape de build
│   ├── index.html
│   ├── style.css
│   └── app.js
├── tests/
│   ├── conftest.py                 # réglages communs (base jetable, faux modèle)
│   ├── test_engine.py              # niveaux, détection, filtres
│   ├── test_game.py                # logique de jeu et mode Défense
│   └── test_api.py                 # routes HTTP
├── .dockerignore                   # fichiers exclus de l'image Docker
├── .env.example                    # modèle de configuration (à copier en .env)
├── .gitignore                      # fichiers exclus de git (.venv, data, .env…)
├── CONTRIBUTING.md                 # comment proposer un niveau ou une correction
├── Dockerfile                      # image du serveur
├── LICENSE                         # licence MIT
├── Makefile                        # raccourcis : make install, test, dev, mock
├── README.md                       # documentation du dépôt
├── docker-compose.yml              # serveur + Ollama en une commande
├── pyproject.toml                  # réglages de pytest
├── requirements.txt                # dépendances d'exécution
└── requirements-dev.txt            # dépendances + pytest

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

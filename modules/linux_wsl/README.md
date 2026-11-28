# Ubuntu (WSL) pour les agents

Le module `linux_wsl` met l'Ubuntu installée sous WSL à disposition des agents locaux, comme un outil parmi
d'autres : compiler, lancer une suite de tests sous Linux, se servir d'un outil qui n'existe que sous Linux.

Il passe par le serveur MCP **`aethertwin_linux`** (stdio, aucune écoute réseau), branché chez Hermes Agent par le
bouton « Brancher sur Hermes » (onglet **Outils → Ubuntu (WSL)** du Hub) et donné à Claude Code local par le lanceur
de l'onglet **Développement** (option « Pont MCP », quand WSL est installé). Le Hub lui-même ne lance rien dans Ubuntu :
il montre l'état de la distribution et le journal de ce que les agents y ont fait.

## Outils des agents

| Outil | Rôle |
|---|---|
| `linux_status` | version d'Ubuntu, utilisateur, processeurs, mémoire, place libre, Python et git présents |
| `linux_run` | une commande bash ; dossier `~/aethertwin` par défaut (créé au besoin), 120 s par défaut, 900 s au plus |
| `linux_read_file` | lit un fichier texte (1 Mo au plus) |
| `linux_write_file` | écrit ou complète un fichier texte, **dans le dossier personnel Linux seulement** |

## Garde-fous

- Toujours l'utilisateur par défaut de la distribution, jamais `-u root` ; si cet utilisateur était root, les
  commandes seraient refusées. `sudo` échoue : il demande un mot de passe et l'entrée clavier est fermée.
- Durée bornée **dans Ubuntu** (`timeout`, puis arrêt forcé 5 s après) : arrêter seulement `wsl.exe` laisserait
  tourner la commande.
- Sorties tronquées au-delà de 20 000 caractères (le début et la fin sont gardés, la fin porte souvent l'erreur).
- Écriture de fichiers refusée hors du dossier personnel (chemin résolu avec `realpath`, `..` compris). Les
  commandes, elles, voient les disques de Windows sous `/mnt/c`… comme tout programme de WSL : la description de
  l'outil demande aux agents de ne les modifier qu'à la demande de l'utilisateur.
- Chaque commande et chaque écriture est notée dans `data/linux_wsl/journal.jsonl`, affiché dans le Hub.

Les arguments passent par `wsl.exe --exec` : ils arrivent tels quels à bash, sans être relus par un shell
intermédiaire.

## Réglages

- `AETHERTWIN_WSL_DISTRO` : nom de la distribution (par défaut `Ubuntu`).

## Lancer le serveur à la main

    .venv\Scripts\python.exe -m modules.linux_wsl.mcp_server

## État

FAIT-TESTÉ le 28/11 sur ce PC (Ubuntu 26.04 sous WSL 2) : état, commande réussie, code d'erreur, arrêt au bout du
délai, dossier choisi, écriture, ajout, lecture (accents compris), refus d'écrire sous `/mnt/c` et via `..`, `sudo`
refusé, journal. Les tests automatiques simulent `wsl.exe` ; les scripts bash sont essayés pour de vrai sous Linux
(CI Ubuntu).

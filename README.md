# AetherTwin (I&F Core)

**Un hub d'agents IA qui tourne entièrement en local.** Un démon central observe ce que fait la machine
(un jeu, une page de manga, un cours, un outil de création). Il active le module adapté et partage la VRAM
entre les modèles. Tout s'exécute sous Ollama, sur deux cartes NVIDIA grand public. Aucune requête de
génération ne part vers un cloud (seul WoW Assistant télécharge des images du jeu depuis Battle.net, et
Wowhead s'il est activé).

*À Inoue et Fuma.* Le jeu du Hub, **AetherTwin I&F Hommage**, est dédié à leur mémoire : mes deux compagnons
de vie, partis ensemble après l'été 2026.

> **Démo à télécharger :** [Release `v0.1.0-concours`](https://github.com/Ov3rLoRd-MLEngineer/AetherTwin-IF-Core/releases/tag/v0.1.0-concours)
> (archive `.zip` prête à installer, empreinte SHA-256 et étapes d'installation).

> **Version soumise au concours ASUS Agent Computer Challenge** : le tag `v0.1.0-concours` (branche
> `concours`), du 25/11/2026. Le développement continue sur `main` pendant la période de candidature ; une
> version figée sera posée à sa fin. AetherTwin est un projet **en cours** : ce qui n'est pas fini est dit
> comme tel, ici et dans [`PROJECT_STATUS.md`](PROJECT_STATUS.md).

### Visite en 5 minutes

1. **La thèse** : plusieurs agents locaux se partagent deux cartes de 16 Go sans se marcher dessus. Inoue
   décide qui charge quoi, d'après la mémoire **mesurée** des cartes et de la RAM ; ce qui ne tient pas
   attend, avec sa raison. Code : [`core/guardians/inoue.py`](core/guardians/inoue.py).
2. **Le voir** : onglet **Accueil** du Hub, panneau « État de charge » : une jauge par carte et pour la RAM,
   la file d'attente d'Inoue et ses dernières décisions.
3. **Les agents outillés** : calcul formel, Python en bac à sable, tableur, chimie, voix, servis aussi en
   **MCP** à Claude Code local et à Hermes Agent ([plus bas](#ce-qui-en-fait-un-projet--agentic-ai--local)).
4. **Développé par des agents qui se relaient** : Claude Code dans le cloud, un agent Qwen local en fin de
   quota ([le relais](#développement-24-h24--le-relais-cloud--local)). La vidéo de présentation a été
   filmée et montée par un agent, via les serveurs MCP d'OBS et d'EffectCraft.
5. **Les preuves** : [`docs/HARDWARE_FIT.md`](docs/HARDWARE_FIT.md) (mesures datées) et
   [`PROJECT_STATUS.md`](PROJECT_STATUS.md) (un statut par brique, essais réels datés).

## Le Hub, fenêtre par fenêtre (captures du 07/12/2026)

Le Hub est le tableau de bord d'AetherTwin : chaque onglet ouvre un outil. Les captures ont été prises sur une
instance de test (port 5760), jamais sur le Hub de tous les jours.

### 1. Accueil
<img src="docs/captures/hub/tableau_de_bord.png" alt="Hub : onglet Accueil" width="860">

Charge des deux cartes graphiques et de la RAM, mesurée toutes les 3 secondes. On y voit aussi le budget VRAM
d'Inoue (ce qui tient, ce qui attend et pourquoi), ses dernières décisions et la performance du PC, en direct.

### 2. AetherTwin I&F Hommage
<img src="docs/captures/hub/jeu_hommage.png" alt="Jeu hommage : le Sanctuaire de l'Éther" width="860">

« Fuma & Inoue : Les Gardiens de l'Éther », le jeu dédié à mes deux compagnons. Exploration calme et sans combat
en vue RPG 16 bits : on guide Fuma au clavier ou à la souris, Inoue le suit. Ici, le Sanctuaire de l'Éther avec la
mini-carte (touche M), les sorties encore inconnues et le récit du lieu à droite.

<img src="docs/captures/hub/jeu_hommage_bibliotheque.png" alt="Jeu hommage : un lieu généré, la Bibliothèque des marées calmes" width="860">

Un lieu découvert en passant la sortie est : la « Bibliothèque des marées calmes », avec une stèle et une énigme. Les
lieux et les répliques sont proposés par le modèle local, et le code du jeu vérifie tout avant de l'accepter. Sans
modèle (comme pour cette capture), le jeu génère ses lieux seul à partir de la graine du monde.

### 3. Calculatrice
<img src="docs/captures/hub/calculatrice.png" alt="Hub : Calculatrice CAS" width="860">

Calculatrice CAS (onglet Outils) : calcul symbolique exact (limites, dérivées, valeurs propres) dans un clavier de
type calculatrice. Les mêmes outils sont servis en MCP aux agents locaux.

### 4. Dictionnaire
<img src="docs/captures/hub/dictionnaire.png" alt="Hub : Dictionnaire" width="860">

Entrées japonaises, chinoises, coréennes, vietnamiennes et thaïes, fiches de kanji et cartes de révision.

### 5. Explorateur de données
<img src="docs/captures/hub/tableur_data_lab.png" alt="Hub : Explorateur de données" width="860">

Tableur à formules avec un exemple de prêt immobilier et un panneau de graphique. Un modèle local peut le remplir
par des outils exacts, sans calculer « de tête ».

### 6. Labo de chimie
<img src="docs/captures/hub/labo_chimie.png" alt="Hub : Labo de chimie" width="860">

Tableau périodique coloré par famille, avec la fiche de chaque élément (ici le carbone).

### 7. Atelier circuits
<img src="docs/captures/hub/atelier_circuits.png" alt="Hub : Atelier circuits" width="860">

Console 8 bits à monter composant par composant sur la carte mère. L'atelier propose aussi un banc logique et des
microcontrôleurs (RP2040, AVR).

### 8. Studio pixel
<img src="docs/captures/hub/studio_pixel.png" alt="Hub : Studio pixel" width="860">

Éditeur de sprites avec la palette Æther 32, des calques et un aperçu.

### 9. Studio audio
<img src="docs/captures/hub/studio_audio.png" alt="Hub : Studio audio" width="860">

Séquenceur en rouleau de piano, avec des pistes basse et mélodie et les réglages du synthé.

### 10. ArtCraft
<img src="docs/captures/hub/artcraft.png" alt="Hub : ArtCraft" width="860">

Suite libre de 10 logiciels de création, installée à part et présentée comme une intégration externe : AetherTwin
la lance mais ne la redistribue pas.

### 11. WowDevSandbox
<img src="docs/captures/hub/wowdevsandbox.png" alt="Hub : WowDevSandbox" width="860">

Bac à sable des addons WoW : profils de personnages et combats simulés, erreurs Lua et API manquantes, sans lancer
le jeu. Ses résultats restent des simulations : un essai en jeu reste nécessaire.

### 12. Développement
<img src="docs/captures/hub/developpement.png" alt="Hub : Développement" width="860">

Lancement de Claude Code en local, avec le choix du modèle, du contexte et des options.

### 13. Scantrad
<img src="docs/captures/hub/scantrad.png" alt="Hub : Scantrad" width="860">

Traduction de pages de manga en local, avec le choix de la langue et des pages.

<img src="docs/captures/scantrad_page_test_fr.png" alt="Scantrad : page de test traduite en français" width="420">

Une page de test traduite en français (capture du 17/11/2026).

### 14. Journal
<img src="docs/captures/hub/journal.png" alt="Hub : Journal" width="860">

Événements du Hub (heure, module, détail), le plus récent en haut.

### 15. WoW Assistant
<img src="docs/captures/wow_assistant/personnage.png" alt="WoW Assistant : onglet Personnage" width="860">

L'assistant de jeu d'AetherTwin : une application à côté de World of Warcraft et l'addon HermesAssistant dans le jeu,
pour les cinq versions installées (Retail, Classic Era, Anniversary, MoP Classic, Forever).

**[Toutes les fenêtres de WoW Assistant, onglet par onglet, avec leurs limites connues](modules/gaming_hud/app/README.md)**

## En bref

- **Deux gardiens, pas une décoration.** Inoue garde la VRAM et la RAM : un seul gros modèle chargé à la
  fois, 10 % de réserve, budget calculé sur la mesure réelle des cartes, et une seule carte choisie pour un
  module PyTorch qui ne se répartit pas. Fuma garde la stabilité : il relance
  un module planté, surveille les températures et lance les tâches de nuit.
- **Des modules qui sont de vrais agents outillés.** Les modèles locaux appellent des outils exacts :
  calcul formel, Python en bac à sable, tableur, chimie, pixel art, voix. Ces outils sont aussi servis en
  **MCP** à d'autres agents (Claude Code local, Hermes Agent).
- **Développé par des agents qui se relaient.** Quand le quota de l'agent cloud tombe, un agent local
  (Qwen sous Ollama) reprend avec une passation écrite. Au retour, l'agent cloud relit le diff.
- **Honnête sur ce qui marche.** Chaque brique porte un statut : `FAIT-TESTÉ`, `FAIT-NON-TESTÉ`,
  `SIMULÉ`, `EN COURS`, `À FAIRE`. Les mesures sont datées.

## Architecture

```mermaid
flowchart LR
    subgraph Poste["Poste Windows — tout sur 127.0.0.1"]
        UI["Tableau de bord<br/>(fenêtre du Hub)"]
        subgraph Hub["Démon du Hub — core/daemon.py"]
            API["API locale :5750<br/>+ compatible OpenAI"]
            BUS["Bus d'événements<br/>entre processus"]
            INOUE["Inoue<br/>budget VRAM"]
            FUMA["Fuma<br/>watchdog, nuit"]
            ROUTER["Routeur LLM<br/>un gros modèle à la fois"]
        end
        subgraph Modules["Modules (un processus chacun)"]
            GAME["gaming_hud<br/>WoW Assistant"]
            SCAN["scantrad"]
            PROF["genesis_lab<br/>Professeur"]
            TOOLS["calc_cas, data_lab,<br/>chem_lab, pixel_studio, voice"]
            OTHERS["mangastudio, if_game,<br/>circuit_lab, dev_launcher"]
        end
        OLLAMA[("Ollama<br/>Qwen 27B / 30B, vision 7B")]
        STRATA[("Strata (option)<br/>mélange d'experts")]
        GPU["RTX 5080 16 Go<br/>RTX 5060 Ti 16 Go"]
        MCP["Serveurs MCP<br/>(stdio)"]
        EXT["Claude Code local,<br/>Hermes Agent"]
        OBS["OBS<br/>overlay :5757"]
    end
    UI <--> API
    API <--> BUS
    BUS <--> Modules
    INOUE --> ROUTER
    FUMA --> Modules
    ROUTER --> OLLAMA
    ROUTER --> STRATA
    OLLAMA --> GPU
    INOUE -. mesure .-> GPU
    TOOLS --> MCP --> EXT
    GAME --> OBS
```

Le relais de développement Cloud ⇄ Local est décrit plus bas. Le rôle de chaque fichier et les
signatures des fonctions publiques sont dans [`ARCHITECTURE_MAP.md`](ARCHITECTURE_MAP.md), généré par
`scripts/gen_architecture_map.py`.

> **État soumis au concours** : tag `v0.1.0-concours` (25/11/2026). La branche `main` peut contenir des
> évolutions plus récentes ; `PROJECT_STATUS.md` dit lesquelles.

## Installation

Windows 10 ou 11, **Python 3.11** (`py -0p` liste les versions installées). Ollama est conseillé. Sans
lui, le Hub démarre quand même, en mode dégradé.

**Depuis l'archive de la version** (`AetherTwin-IF-Core-<version>.zip`) : décompresser, double-cliquer
sur `Installer AetherTwin.bat`, puis sur `Lancer AetherTwin.bat`. À la fin de l'installation, une fenêtre
propose de créer les raccourcis du bureau (« AetherTwin » avec son logo, et « WoW Assistant »). Les
dépendances facultatives et les poids des modèles s'installent ensuite depuis le Hub (onglets Studio image
et Développement › Dépendances), ou avec les options ci-dessous.

**Depuis le dépôt** :

```powershell
git clone https://github.com/Ov3rLoRd-MLEngineer/AetherTwin-IF-Core
cd AetherTwin-IF-Core
.\scripts\setup.ps1 -Shortcut
ollama pull qwen3-27b; ollama pull qwen2.5vl:7b; ollama pull nomic-embed-text
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m core.daemon --open
```

Si Windows refuse d'exécuter `setup.ps1`, passer par `Installer AetherTwin.bat`. Il autorise le script
pour ce lancement seulement, sans changer le réglage de Windows. Options du script :

| Option | Ajoute | Taille |
|---|---|---|
| `-Gpu` | PyTorch CUDA 12.8 et segment-anything (`mangastudio`) | environ 3 Go |
| `-Weights` | poids HandSegNet, FootSegNet (Hugging Face) et LaMa (`scantrad`) | 2 × 375 Mo + 198 Mo |
| `-Voice` | reconnaissance vocale locale (faster-whisper) | modèle de 480 Mo au premier usage |
| `-Shortcut` | raccourcis « AetherTwin » et « WoW Assistant » sur le bureau, sans poser la question | — |

Le script n'écrit que dans le dossier du projet (sauf les raccourcis acceptés). Il crée `config/local.yaml` depuis
l'exemple ; ce fichier est ignoré par Git et ne contient aucune clé.

**Construire l'archive soi-même.** Après chaque ajout, la même commande refait le paquet :

```powershell
.\.venv\Scripts\python.exe scripts\build_release.py            # archive dans dist\
.\.venv\Scripts\python.exe scripts\build_release.py --verify   # + installation à neuf et tests
```

Le détail est dans [`docs/RELEASE.md`](docs/RELEASE.md).

### Optionnel : Strata, moteur des gros modèles « mélange d'experts »

[Strata](https://github.com/Niko1221/Strata) (MIT) sert des modèles MoE au format OpenAI sur 127.0.0.1.
Il **s'ajoute** à Ollama. Installation et réglage : section `strata` de `config/local.example.yaml`.
Mesuré le 23/11 : 36 à 48 jetons par seconde sur une seule carte, mais 21 à 24 Go de RAM pris. Avec 32 Go
de RAM, il faut l'arrêter avant un traitement lourd (voir [`docs/HARDWARE_FIT.md`](docs/HARDWARE_FIT.md)).

## Démo en cinq minutes

1. `Lancer AetherTwin.bat` : le Hub s'ouvre dans sa fenêtre, sur `http://127.0.0.1:5750/`.
2. **Accueil** : l'état de charge (une jauge par carte et pour la RAM, file d'attente d'Inoue), le budget
   d'Inoue, les modèles chargés.
3. **Assistant** : poser une question. La réponse s'écrit mot à mot. Les sources de la base locale sont
   citées quand elles existent.
4. **Scantrad** : ouvrir une page libre de droits, lancer la traduction, corriger une zone à la main.
5. **Professeur** : choisir un niveau et un chapitre, « Préparer », puis un exercice corrigé.
6. **Outils** : la calculatrice (résultats exacts), le labo de chimie, le tableur, le studio pixel,
   l'atelier circuits (consoles à monter, banc logique, cartes RP2040 et AVR).
7. **Jeu** (avec World of Warcraft installé) : état du personnage en lecture seule ; overlay OBS sur
   `http://127.0.0.1:5757/obs-hud`.

Le scénario de la vidéo de deux minutes est dans [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md).

## Ce que fait AetherTwin concrètement

AetherTwin est un hub local : chaque module du dossier `modules/` est un outil ou un agent qui tourne sur ce PC,
lancé depuis le tableau de bord (onglet **Outils**). Une ligne par module :

- **`artcraft`** : installe, ouvre et branche sur un agent (MCP) les logiciels libres ArtCraft (intégration externe, non fournie avec AetherTwin).
- **`calc_cas`** : calculatrice à calcul formel (SymPy), graphes et statistiques, et outil de calcul exact pour les agents.
- **`chem_lab`** : labo de chimie (tableau périodique, équilibrage, pH, titrages), calculs exacts en Python.
- **`circuit_lab`** : atelier circuits : consoles 8 et 16 bits à monter, téléviseur cathodique, banc logique, cartes RP2040 et AVR.
- **`data_lab`** : explorateur de données, un tableur local à formules avec graphiques.
- **`dev_launcher`** : Claude Code local (Ollama), terminal du Hub, pont MCP Hermes ⇄ Claude Code.
- **`dict_lab`** : dictionnaire japonais, chinois, coréen, vietnamien et thaï ; chaque réponse cite sa source.
- **`genesis_lab`** : le Professeur, cours, schémas, exercices corrigés et simulations pour les programmes scolaires.
- **`gaming_hud`** : WoW Assistant, compagnon en lecture seule du jeu World of Warcraft, avec son addon HermesAssistant. Détail, captures et limites : [`modules/gaming_hud/app/README.md`](modules/gaming_hud/app/README.md).
- **`if_game`** : AetherTwin I&F Hommage, le jeu façon RPG 16 bits, dédié à Inoue et Fuma.
- **`linux_wsl`** : l'Ubuntu locale (WSL) mise à disposition des agents, utilisateur normal, jamais root.
- **`mangastudio`** : studio de retouche anime, segmentation de mains et de pieds (modèles SAM affinés).
- **`pixel_studio`** : studio de pixel art (sprites, animations, cartes en tuiles, exports).
- **`scantrad`** : traduction locale de pages de manga en VO, pour un usage personnel sur des pages que vous possédez.
- **`voice`** : voix locale (écoute Whisper, synthèse Piper, effets), sans rien envoyer hors du PC.
- **`wow_dev_sandbox`** : bac à sable pour développer et vérifier les addons sans lancer le jeu.

## Les modules

| Module | Ce qu'il fait | État |
|---|---|---|
| `gaming_hud` | WoW Assistant porté dans le Hub : état du jeu en **lecture seule**, assistant, Hermes Agent comme coach, mode Showcase pour OBS avec filtre de confidentialité | testé en réel (jeu, OBS) ; une partie des onglets récents reste à essayer en jeu |
| `scantrad` | Traduction locale de manga (japonais, chinois, coréen, anglais vers le français) : bulles, lecture par un modèle de vision, effacement (LaMa), traduction, réincrustation, mode manuel | testé sur de vraies pages (japonais) |
| `genesis_lab` | Le Professeur : programmes du CP à la terminale, cours, schémas, exercices corrigés, simulations (dont des simulations écrites par le modèle local) ; calculs scientifiques vérifiés | testé en réel |
| `calc_cas` | Calculatrice à calcul formel (SymPy), graphes, géométrie dynamique, Python en bac à sable, outils pour les agents, serveur MCP | testé en réel |
| `data_lab`, `chem_lab` | Tableur à formules et labo de chimie (équilibrage exact, pH, titrages), avec outils MCP | testés ; plusieurs feuilles et cinétique **en cours** |
| `linux_wsl` | L'Ubuntu locale (WSL) comme outil des agents : commandes bash, lecture et écriture de fichiers, serveur MCP ; utilisateur normal, jamais root, journal dans le Hub | testé en réel (28/11) |
| `voice` | Voix locale : synthèse Piper, écoute Whisper, effets, studio audio ; conversion de voix kNN-VC **avec consentement** | testé ; modulateur en direct et micro NVIDIA Broadcast **en cours** |
| `mangastudio` | **Hand & Foot SegNet** (onglet Studio image) : les modèles de segmentation publiés par l'auteur, avec leurs fiches, leurs dépôts ([HandSegNet](https://github.com/Ov3rLoRd-MLEngineer/handsegnet-anime-sdxl), [FootSegNet](https://github.com/Ov3rLoRd-MLEngineer/footsegnet-anime-sdxl)), l'installation des poids en un clic et l'outil de masque ; nœuds ComfyUI | masques réels ; jamais chargé dans un vrai ComfyUI |
| `if_game` | **AetherTwin I&F Hommage** : « Fuma et Inoue : les Gardiens de l'Éther », exploration calme en vue RPG 16 bits, en hommage à Inoue et Fuma ; le modèle propose les lieux, le code valide | Testé par Ov3rLoRd (démo technique) |
| `dev_launcher` | Claude Code local (Ollama), terminal du Hub, pont MCP Hermes ⇄ Claude Code, relais | testé en réel |

### Démonstrations annexes d'agents outillés

Ces modules montrent les mêmes outils d'agents sur d'autres terrains. Ils restent dans le dépôt et dans
le Hub, mais ne font pas partie du cœur (Hub, gardiens, routeur, relais).

| Module | Ce qu'il fait | État |
|---|---|---|
| `pixel_studio` | Studio de pixel art : sprites, animation, cartes en tuiles, exports ; outils pour les agents | testé en réel |
| `circuit_lab` | Atelier circuits : consoles 8 et 16 bits à monter pièce par pièce, téléviseur cathodique, assembleurs, banc logique façon FPGA, cartes RP2040 et AVR | testé ; mappeurs, DMC, périphériques des microcontrôleurs **en cours** |
| `artcraft` | Intégration **externe** des logiciels libres ArtCraft, installés depuis leurs publications officielles | testé |

Le détail brique par brique, avec les dates des essais : [`PROJECT_STATUS.md`](PROJECT_STATUS.md).

## Ce qui en fait un projet « Agentic AI » local

- Les modèles locaux **délèguent** ce qu'ils font mal. Un calcul part vers le moteur exact, un programme
  vers le bac à sable Python (`python_run`), une analyse vers le tableur. La réponse finale reprend le
  résultat réel, pas une estimation du modèle.
- Les mêmes outils sont servis en **MCP** (`aethertwin_calc`, `aethertwin_donnees`, `aethertwin_chimie`,
  `aethertwin_pixel`, `aethertwin_voice`, `aethertwin_linux`). Claude Code local et Hermes Agent s'en servent comme d'outils
  natifs.
- **OBS se pilote aussi en MCP** (`aethertwin-obs`, `modules/gaming_hud/obs_mcp.py`, 25/11) : scènes,
  captures de fenêtre ou d'écran, logo, réglages vidéo, captures d'image et enregistrement, par le serveur
  WebSocket d'OBS sur la boucle locale. Aucune diffusion n'est possible par ces outils. Testé contre un faux
  OBS ; essai avec le vrai OBS **en cours**.
- Le Hub **orchestre la mémoire**. Inoue décide quel modèle peut se charger, d'après la VRAM mesurée, et le
  routeur décharge le gros modèle précédent avant d'en charger un autre.
- Le projet est **développé par des agents qui se relaient**, avec une passation documentée
  (`AGENT_HANDOFF.md`, `logs/CHANGELOG_DEV.md`).

## Mesures réelles et adéquation matérielle

17/11/2026, RTX 5080 16 Go + RTX 5060 Ti 16 Go, Ollama 0.40.16, contexte fixé :

| Modèle | Quantification | `num_ctx` | VRAM occupée | Première réponse |
|---|---|---|---|---|
| `qwen3-27b` | Q4_K_M | 32 768 | 16,77 Gio | 10,9 s |
| `qwen3-coder:30b` | Q4_K_M | 32 768 | 19,69 Gio | 14,0 s |
| `qwen2.5vl:7b` (vision) | — | 4 096 | 6,3 Gio | 16,7 s |

Les deux gros modèles dépassent la VRAM d'une seule carte de 16 Go : Ollama les répartit sur les deux
cartes. [`docs/HARDWARE_FIT.md`](docs/HARDWARE_FIT.md) détaille ce que coûte ce mur de la VRAM, et ce
qu'une seule carte de 32 Go simplifierait (sans l'avoir testé).

## Développement 24 h/24 : le relais Cloud ⇄ Local

Deux agents se relaient, avec une passation écrite :

- un agent **cloud** (Claude Code), limité par une fenêtre de quota ;
- un agent **local** (Qwen sous Ollama), qui reprend pendant la coupure. Par défaut, c'est Claude Code
  lui-même, branché sur Ollama par un routeur local ; Aider et OpenCode sont aussi pris en charge.

```mermaid
stateDiagram-v2
    [*] --> Cloud: lancement, T0 enregistré
    Cloud --> Cloud: 429 transitoire (attente courte)
    Cloud --> Local: limite d'usage, ou 429 persistant
    Local --> Cloud: T0 + fenêtre — arrêt propre, commit wip(local), résumé et diff
    Cloud --> [*]: mission terminée
```

```powershell
.\.venv\Scripts\python.exe scripts\relay_orchestrator.py --dry-run   # simulation complète
.\.venv\Scripts\python.exe scripts\relay_orchestrator.py --status    # état enregistré
```

Une seule instance tourne (fichier verrou). L'état est écrit de façon atomique et relu après un
redémarrage. Ctrl+C arrête proprement. Aucune clé dans le dépôt : les identifiants viennent de
l'environnement.

## Sécurité et vie privée

- Le Hub n'écoute que sur `127.0.0.1`. Une écriture venue d'un autre site, ou d'un hôte non local, est
  refusée (contrôle de l'origine et de l'hôte).
- Les données de jeu sont lues **en lecture seule**. En mode Showcase, tout passe par le filtre de
  confidentialité : ni chemin, ni compte, ni e-mail, ni clé ; or arrondi ; noms masquables.
- Aucune commande issue d'un modèle n'est exécutée hors liste blanche. Le Python des agents tourne dans un
  bac à sable, dans un processus séparé, avec un délai.
- Aucun secret dans le dépôt : `tests/test_repo_hygiene.py` le vérifie à chaque exécution des tests.
- Aucune page de manga protégée dans le dépôt. Ni ROM ni BIOS fournis. Les machines simulées de l'atelier
  ne portent aucun nom commercial.

## Ce qui a été vérifié, et ce qui ne l'a pas été

**Vérifié** (Windows 10, Python 3.11 ; dates dans `PROJECT_STATUS.md`) :

- `pytest` le 07/12/2026 : 1 481 tests réussis, 17 sautés (dont les tests sur GPU réel, ignorés par défaut ;
  `AETHERTWIN_REAL_OLLAMA=1` pour les lancer). `ruff check .` propre. Même suite verte sous WSL (Ubuntu 26.04), et
  CI GitHub verte sous Windows **et** Ubuntu sur `main` (commit `c5f3a81`).
- Installation à neuf depuis l'archive de la version (`setup.ps1`), puis toute la suite de tests dans la
  copie installée (`scripts/build_release.py --verify`, 25/11/2026).
- Installation de l'archive sur une partition Windows 11 où seuls Ollama et le jeu étaient installés, donc
  sans Python préalable (Ov3rLoRd, 25/11/2026, sans capture).
- Bout en bout réel : démon → module `gaming_hud` → données du jeu → modèle local → réponse correcte.
- Mode Showcase avec un vrai OBS, overlay affiché dans OBS (essais de Ov3rLoRd).
- Relais face à une vraie limite de quota (Ov3rLoRd, 25/11/2026, sans capture) : l'agent local a pris le
  relais et a demandé s'il fallait poursuivre ou attendre le retour du quota, comme le voulait la consigne.
- Routeur : deux gros modèles chargés l'un après l'autre, un seul en mémoire à chaque instant.
- `scantrad`, Professeur, calculatrice, outils des agents et serveurs MCP : essais réels avec `qwen3-27b`
  et `qwen2.5vl:7b`.
- Moniteur GPU : lecture réelle des deux cartes par `pynvml`.
- WoW Assistant et ses addons : essais en jeu sur Retail (version découverte, Ov3rLoRd). Les addons passent aussi
  dans WowDevSandbox, le bac à sable qui simule l'API du jeu : 13 profils Retail, aucune erreur (SIMULÉ, 06/12).

**Pas vérifié :**

- La CI du tag `v0.1.0-concours` est rouge : son workflow lançait Ubuntu avant le portage (et avait une erreur de
  YAML). Sur `main`, elle tourne sous Windows et Ubuntu depuis le 28/11 ; les quelques tests propres à Windows
  s'y sautent.
- WoW Assistant sur Classic Era, Anniversary, MoP Classic et Forever : vérifié par simulation et par lecture des
  fichiers du jeu, pas en jeu (essais en jeu limités à Retail depuis le 05/12). Le simulateur de talents Retail
  n'a été vu que sur un arbre fictif.
- Inoue par carte et les commandes GPU des modules : testés, pas encore essayés avec un vrai module PyTorch.
- Les adaptateurs de jeu `log_tail` et `screen_ocr` sur un vrai jeu.
- Les nœuds `mangastudio` dans un vrai ComfyUI.
- Une carte de 32 Go, la topologie à trois cartes, toute carte autre que NVIDIA.

## Feuille de route

Prochaines étapes de WoW Assistant, dans cet ordre :

1. version entièrement anglophone (application, addons, README) ;
2. installateur signé et page de présentation ;
3. adresse dédiée aux retours, serveur MCP de mail, navigateur maison, envoi volontaire des données de quêtes ;
4. sortie publique (au plus tard le 15/12/2026).

Après la sortie : des réponses vérifiées plutôt qu'inventées. Les essais du 07/12/2026 avec un modèle local
montrent qu'il estime un compte au lieu de compter, et qu'il se trompe sur les sorts et les statistiques quand on ne
lui donne pas les données. Pistes, chacune comme outil MCP que l'agent appelle :

- recherche exacte dans les fichiers et les notes (trouver, compter, citer la ligne) ;
- contexte complet du personnage envoyé à l'assistant : version du jeu, sorts, talents, statistiques ;
- base de référence du jeu (sorts, objets, quêtes, recettes) avec le lexique français/anglais, tirée des fichiers du
  jeu installé et de sources dont la licence le permet, toujours citées ;
- priorités de chaque spécialisation d'après les listes d'actions de SimulationCraft (GPL) ;
- référence de code vérifiée : fonctions réellement disponibles (bibliothèques Python installées, API Lua de chaque
  version du jeu) pour lire, traduire et écrire du code sans fonction inventée.

En cours par ailleurs (détail dans `PROJECT_STATUS.md`) :

- Qwen4-35B-A3B en local avec llama.cpp (table « engram » lue sur le SSD NVMe) : banc Claude Code réussi le
  07/12/2026 ; en jeu seulement après la troisième carte graphique (la mémoire vive est pleine) ;
- montage de la troisième carte graphique (achetée) et mesures à 48 Go ; 64 à 128 Go de RAM pour Strata ;
- relais Cloud ⇄ Local : verser au dépôt le journal d'une bascule réelle ;
- interface simplifiée pour un ComfyUI local (workflows `.json`, choix des modèles) ;
- atelier circuits : autres machines, périphériques des microcontrôleurs, jusqu'à un jeu éducatif ;
- labos : plusieurs feuilles, cinétique, titrages d'oxydoréduction.

Le laboratoire dont vient le projet est décrit dans [`research/overlord_notes.md`](research/overlord_notes.md).

## Licence

Apache 2.0 — voir [`LICENSE`](LICENSE), [`NOTICE`](NOTICE) et [`THIRD_PARTY.md`](THIRD_PARTY.md).

# Dépendances tierces et licences

Liste tenue à jour à chaque ajout de dépendance. Licences relevées dans les métadonnées des paquets.

## Exécution

| Paquet | Version | Licence | Usage |
|---|---|---|---|
| PyYAML | 6.0.3 | MIT | lecture des fichiers de configuration |
| nvidia-ml-py | 13.615.71 | BSD-3-Clause | mesure des GPU NVIDIA (`core/hardware/gpu_monitor.py`) |
| psutil | 7.2.2 | BSD-3-Clause | surveillance des processus (`core/daemon.py`) |
| fastapi | 0.163.1 | MIT | API HTTP locale (`core/api.py`) |
| uvicorn | 0.54.0 | BSD-3-Clause | serveur de l'API locale |
| pygame | 2.6.1 | LGPL-2.1 | interface de WoW Assistant / `gaming_hud` ; mode jeu de `calc_cas` ; fenêtre de WowDevSandbox |
| sounddevice (Windows ; inclut PortAudio, licence MIT) | 0.5.6 | MIT | micro de WoW Assistant (`modules/gaming_hud/app/voice.py`) |
| pillow | 13.0.0 | MIT-CMU | captures d'écran, presse-papier image, exports du studio pixel |
| moderngl (avec glcontext, MIT) | 5.13.0 | MIT | rendu OpenGL hors écran du moteur 3D AetherWow3D (`modules/gaming_hud/app/aetherwow3d/render.py`) |

## Optionnelles

| Paquet | Version | Licence | Usage |
|---|---|---|---|
| anthropic | 2.9.0 | MIT | backend `--backend api` du relais de développement uniquement |
| pywebview (Windows : moteur WebView2 de Microsoft déjà présent dans Windows) | 6.2.1 | BSD-3-Clause | fenêtres web de WoW Assistant (Open WebUI, vidéo) ; livré par l'installateur |
| pythonnet (avec `Python.Runtime.dll`) | 3.2.1 | MIT | dépendance Windows de pywebview |
| clr_loader | 0.3.1 | MIT | dépendance de pythonnet |
| cffi | 2.1.1 | MIT | dépendance de clr_loader et de sounddevice |
| pycparser | 3.12 | BSD-3-Clause | dépendance de cffi |
| bottle | 0.13.5 | MIT | dépendance de pywebview |
| proxy_tools | 0.1.0 | MIT | dépendance de pywebview |
| typing_extensions | 4.16.0 | PSF-2.0 | dépendance de pywebview |
| Bibliothèques WebView2 de Microsoft incluses dans pywebview (`Microsoft.Web.WebView2.Core.dll`, `Microsoft.Web.WebView2.WinForms.dll`, `WebView2Loader.dll`) | — | licence du SDK WebView2 de Microsoft (redistribuable) | livrées telles quelles dans le paquet pywebview, non modifiées |

## Développement

| Paquet | Version | Licence | Usage |
|---|---|---|---|
| pytest | 9.2.0 | MIT | tests |
| ruff | 0.17.5 | MIT | lint |
| httpx | 0.28.1 | BSD-3-Clause | client de test de l'API locale |
| playwright | 1.65.2 | Apache-2.0 | capture de rendu de l'overlay OBS (test ignoré si aucun navigateur n'est pilotable) |

FastAPI installe aussi `starlette` (BSD-3-Clause) et `pydantic` (MIT).

| Ajouté le 22/11/2026 | Version | Licence | Usage |
|---|---|---|---|
| onnxruntime | 1.32.0 | MIT | exécute LaMa sur le processeur (Scantrad) |
| faster-whisper (facultatif, `-Voice`) | 1.2.1 | MIT | reconnaissance vocale locale (onglet Traduction, module `voice`) |
| nvidia-cublas-cu12, nvidia-cudnn-cu12, nvidia-cuda-nvrtc-cu12 (facultatifs) | 12.9 / 9.29 / 12.9 | NVIDIA Software License | calcul de faster-whisper sur la carte graphique (bibliothèques non distribuées, installées par pip) |
| lupa (avec Lua 5.1 embarqué, MIT) | 2.8 | MIT | tests : compile l'addon HermesAssistant et exécute ses fonctions sur un faux jeu ; WowDevSandbox : fait tourner nos addons dans une API de jeu simulée |
| sympy (ajouté le 23/11) | 1.14.0 | BSD-3-Clause | calcul formel du module `calc_cas` |
| mpmath (apporté par sympy) | 1.3.0 | BSD-3-Clause | arithmétique multiprécision de SymPy |
| matplotlib (ajouté le 24/11) | 3.10.7 | Matplotlib License (PSF) | `calc_cas` : formules des résultats en PNG (mathtext) |
| contourpy, cycler, kiwisolver (apportés par matplotlib) | 1.3.3, 0.12.1, 1.5.1 | BSD-3-Clause | dépendances de matplotlib |
| fonttools, pyparsing (apportés par matplotlib) | 4.68.0, 3.3.3 | MIT | dépendances de matplotlib |
| python-dateutil, packaging (apportés par matplotlib) | 4.0.0, 26.3 | BSD-3-Clause ; Apache-2.0 ou BSD-2-Clause | dépendances de matplotlib |

| Ajouté le 23/11/2026 (onglet Développement) | Version | Licence | Usage |
|---|---|---|---|
| pywinpty (Windows) | 3.1.2 | MIT | terminal intégré au Hub (pseudo-console, `core/terminals.py`) |
| websockets | 17.4 | BSD-3-Clause | WebSocket du terminal intégré (serveur uvicorn) |
| pypdf (ajouté le 08/12) | 7.3.1 | BSD-3-Clause | texte des PDF pour le navigateur (`modules/browser/pdf.py`, outil `browser_pdf`) |
| xterm.js (`@xterm/xterm`, copié dans `core/web/xterm.*`) | 6.0.0 | MIT (`core/web/LICENSE.xterm.txt`) | affichage du terminal intégré |
| `@xterm/addon-fit` (`core/web/xterm-addon-fit.js`) | 0.11.0 | MIT (`core/web/LICENSE.xterm-addon-fit.txt`) | ajuste le terminal à son cadre |

Services en ligne facultatifs (désactivés tant que l'utilisateur n'y met pas ses identifiants) :

| Service | Conditions | Usage |
|---|---|---|
| API Battle.net (Blizzard) | conditions d'utilisation des API de Blizzard (développeur gratuit) | WoW Assistant : rendus du personnage, images des montures, prix de l'Hôtel des ventes |
| Visionneuse 3D de Wowhead (ZamModelViewer) et ses modèles (`wow.zamimg.com/modelviewer/live/`) | propriété de Wowhead / Blizzard, non redistribués : téléchargés à la demande (option désactivée par défaut), cache local non versionné, usage personnel, mention « Visionneuse 3D : Wowhead » | WoW Assistant : vue 3D facultative (personnage, essayage, montures, mascottes, créatures) |
| Icônes du jeu lues dans l'installation de World of Warcraft du joueur (stockage CASC, format BLP) ; format documenté par la communauté sur wowdev.wiki (CASC, TACT, BLTE, Root, Encoding) | propriété de Blizzard Entertainment, non redistribuées : lues en local, en lecture seule, cache local non versionné, usage personnel ; lecteur écrit pour le projet (`casc_local.py`, aucun code tiers copié), décodage BLP par Pillow (HPND) | WoW Assistant : icônes des talents et du grimoire sans passer par Wowhead |
| Modèles 3D, textures, animations et tables du jeu lus dans l'installation de World of Warcraft du joueur (M2, .skin, .anim, .skel, BLP, DB2) ; formats documentés par la communauté sur wowdev.wiki | propriété de Blizzard Entertainment, non redistribués : lus en local, en lecture seule, rien n'est copié dans le dépôt ; moteur écrit pour le projet (`aetherwow3d/`, aucun code tiers copié) | WoW Assistant : vue 3D locale AetherWow3D (créatures, montures, mascottes, personnages, équipement) |
| WoWDBDefs (`github.com/wowdev/WoWDBDefs`, définitions des tables : données sous CC BY-SA 4.0, code sous BSD-3-Clause) | non redistribuées : téléchargées une fois dans le cache local (non versionné) au premier usage d'AetherWow3D | noms et types des colonnes des tables DB2 selon la version du jeu |
| wow-listfile (`github.com/wowdev/wow-listfile`, liste communautaire « numéro de fichier ; chemin », aucune licence déclarée) | non redistribuée : téléchargée une fois dans le cache local (non versionné) | retrouver les tables (`dbfilesclient/*.db2`) dans le stockage du jeu |
| wow-model-viewer (globales `window.WH` reprises dans `web3d/viewer.html`) | ISC | WoW Assistant : page de la vue 3D |
| jQuery 3.7.1 (cdnjs, téléchargé à la demande, non versionné) | MIT | exigé par la visionneuse de Wowhead |

Modèles téléchargés (non versionnés, dans `models/` ou le cache Hugging Face) :

| Modèle | Licence | Usage |
|---|---|---|
| LaMa (big-lama), export ONNX `Carve/LaMa-ONNX` | Apache-2.0 | effacement par reconstruction (Scantrad) |
| Whisper `small` (OpenAI), conversion CTranslate2 de faster-whisper | MIT | reconnaissance vocale |
| Whisper `large-v3-turbo` (OpenAI), conversion CTranslate2 `mobiuslabsgmbh/faster-whisper-large-v3-turbo` | MIT | dictée de WoW Assistant sur la carte graphique |

## Installateur de WoW Assistant (préparé le 08/12/2026, pas encore compilé)

`scripts/build_installer.py` + `installer/WoWAssistant.iss`. Outil : **Inno Setup 6** (Jordan Russell et Martijn
Laan, licence Inno Setup, gratuite y compris pour un usage commercial ; son programme d'installation est inclus dans
chaque `.exe` produit). Livrés dans l'installateur, en plus de l'appli et des addons :

| Composant | Licence | Remarque |
|---|---|---|
| Python 3.11 « embarqué » 64 bits (archive officielle de python.org) | Python Software Foundation License | interpréteur de l'appli |
| pygame, pillow, sounddevice (avec PortAudio), pywebview et leurs dépendances | voir « Exécution » et « Optionnelles » ci-dessus | installés depuis leurs roues officielles ; pygame (LGPL-2.1) reste un paquet séparé et remplaçable dans `python/Lib/site-packages` |

La liste exacte (nom, version, licence) est écrite à la compilation dans `LICENCES_PYTHON.txt`, installé à côté
de l'appli ; les textes complets restent dans chaque dossier `*.dist-info`. Aucun fichier du jeu n'est livré.

## Page de présentation (`docs/wow-assistant/`)

Textes, mise en page et feuille de style écrits pour le projet (licence du dépôt), sans police, script ni ressource
d'un autre site. Les captures (`docs/captures/wow_assistant/`) montrent WoW Assistant et nos addons ; certaines laissent
voir des éléments du jeu (rendu du personnage, icônes, décor), qui restent la propriété de Blizzard Entertainment
et ne sont montrés qu'à titre d'illustration, avec la mention « non affilié à Blizzard » en bas de page.

## Outils externes (non distribués avec le projet)

| Outil | Usage |
|---|---|
| Ollama | serveur de modèles local |
| Claude Code | agent cloud du relais de développement |
| Aider, OpenCode | agent local du relais de développement |
| Git | gestion de versions |
| Claude Code local (Claude Code avec des modèles Ollama, OmniRoute facultatif) | onglet Développement : lancé depuis le Hub (Windows Terminal ou terminal intégré) ou par Hermes via le pont MCP `aethertwin_dev` |
| Qwen Code (QwenLM, Apache 2.0) et OpenCode (équipe SST, MIT), installés par l'utilisateur (`npm install -g @qwen-code/qwen-code opencode-ai`) | onglet Développement : autres agents de code du lanceur, vers le moteur local (format OpenAI) ; leurs réglages sont écrits par le Hub dans `data/dev_launcher/` ; rien n'est fourni avec AetherTwin |
| Hermes Agent (Nous Research), installé par l'utilisateur | coach de WoW Assistant : appelé par sa CLI ou l'API locale de sa passerelle (127.0.0.1) ; WoW Assistant lui fournit un skill et un serveur MCP (bibliothèque standard) |
| `nestest.nes` et son journal (test de référence du 6502, Kevin Horton) | vérification ponctuelle du processeur de l'atelier circuits (`tests/circuit_lab/nestest_run.js`) ; non fourni |
| Suite ArtCraft (PhotoCraft, VectorCraft, FilmCraft, LightCraft, EffectCraft, DesignCraft, PdfCraft, WordCraft, GridCraft, DeckCraft — équipe ArtCraft, `github.com/storytold`, MIT ou Apache 2.0 ; nom et logos : marques de l'équipe ArtCraft) | intégration externe de l'onglet Outils « ArtCraft » : téléchargée à la demande depuis les publications officielles (empreinte SHA-256 vérifiée), lancée comme programme séparé, serveur MCP `<appli>-cli mcp` ; icônes du kit presse gardées sur le PC ; rien n'est fourni avec AetherTwin |
| ComfyUI (GPL-3.0), modèle Stable Diffusion XL base 1.0 (CreativeML Open RAIL++-M), nœud ComfyUI-seamless-tiling (GPL-3.0) | génération locale, le 06/12/2026, des six textures de WoW Assistant (`modules/gaming_hud/app/textures/` : parchemin, carnet, doublures cuir / tissu / laine, pierre ; consignes et graines dans son LISEZMOI) ; seules les images produites sont dans le dépôt, ni l'outil ni le modèle |
| ComfyUI (GPL-3.0), modèle FLUX.1 schnell (Black Forest Labs, Apache 2.0) | génération locale, le 09/12/2026, du fond de la page de présentation (`docs/wow-assistant/fond-monde.jpg`, panorama médiéval, invite originale, graine 1707) ; 18 propositions faites, une retenue par Ov3rLoRd ; seule l'image produite est dans le dépôt, ni l'outil ni le modèle |
| ComfyUI (GPL-3.0), modèle FLUX.1 schnell (Black Forest Labs, Apache 2.0) | génération locale, le 10/12/2026, du fond du bas de la page de présentation (`docs/wow-assistant/fond-soir.jpg`, campement sur la colline à la nuit tombée, invite originale, graine 2703) ; 6 propositions faites ; seule l'image produite est dans le dépôt, ni l'outil ni le modèle |
| Logo d'AetherTwin (création du projet) | icône d'onglet de la page de présentation (`docs/wow-assistant/favicon.*`, `apple-touch-icon.png`), copies de `core/web/logo*` |

Le produit final ne fait aucune requête de génération vers un service cloud. Le cloud ne sert qu'au
développement du projet.

## Téléchargés à la demande (hors du dépôt, module `voice`)

Installés dans `data/voice/piper/` par le bouton « Installer » du studio audio, depuis des adresses fixes ; aucun
de ces fichiers n'est versionné ni redistribué par AetherTwin.

| Élément | Version | Licence | Usage |
|---|---|---|---|
| Piper (rhasspy/piper, `piper_windows_amd64.zip`) | 2023.11.14-2 | MIT | synthèse vocale, lancée comme programme séparé |
| espeak-ng (inclus dans l'archive de Piper) | — | GPL-3.0 | phonétisation, dans le processus de Piper uniquement (aucune liaison avec AetherTwin) |
| Voix `fr_FR-siwis-medium` (rhasspy/piper-voices v1.0.0) | v1.0.0 | CC-BY 4.0 (corpus SIWIS) | voix « aether », « fuma » ; voix par défaut des packs d'Orihime (fabriqués en local, crédit écrit dans chaque pack, jamais dans le dépôt) |
| Voix `fr_FR-upmc-medium` | v1.0.0 | CC-BY-SA 4.0 | voix « narrateur » |
| Voix `fr_FR-gilles-low` | v1.0.0 | CC0 | voix « inoue », « robot » |
| Voix `fr_FR-mls-medium` | v1.0.0 | CC-BY 4.0 (Multilingual LibriSpeech) | voix « radio », 125 locuteurs |

Conversion de voix (module `voice`, `convert.py`). Les poids sont téléchargés à la demande dans
`data/voice/knnvc/`, depuis les publications de kNN-VC, taille et SHA-256 vérifiés. Le code est repris dans
`modules/voice/vc/` (`LICENSE-knn-vc`) :

| Élément | Version | Licence | Usage |
|---|---|---|---|
| kNN-VC (bshall/knn-vc) : code du modèle WavLM et du générateur HiFi-GAN, repris dans `modules/voice/vc/` | master (2023) | MIT | conversion de voix ; `eval` de la configuration remplacé par un analyseur strict |
| WavLM-Large (`WavLM-Large.pt`, Microsoft, via les publications de kNN-VC v0.1) | v0.1 | MIT (microsoft/unilm) | encodeur de parole (couche 6) |
| Vocodeur `prematch_g_02500000.pt` (kNN-VC v0.1) | v0.1 | MIT | HiFi-GAN entraîné sur LibriSpeech (CC-BY 4.0) |
| PyTorch (déjà présent dans l'environnement) | 2.11.0 | BSD-3-Clause | exécute WavLM et HiFi-GAN |

VB-Cable (VB-Audio, donationware) n'est ni fourni ni téléchargé : la page donne le lien du site officiel et vérifie
seulement s'il est installé.

## Réponses vérifiées : données de SimulationCraft (téléchargées à la demande, hors du dépôt)

Les outils `verif_rotation`, `verif_lexicon` et `verif_game_ref` (module `verif`, code dans
`modules/gaming_hud/app/simc_data.py` et `game_reference.py`) lisent des fichiers du dépôt public de
SimulationCraft, téléchargés à la première question dans `modules/gaming_hud/app/cache/simc/` (adresse fixe
`raw.githubusercontent.com/simulationcraft/simc/midnight/…`, gardés une semaine). Rien n'est versionné ni
redistribué ; chaque réponse cite le fichier et la licence.

| Élément | Licence | Usage |
|---|---|---|
| SimulationCraft, listes d'actions par défaut (`ActionPriorityLists/default/*.simc`) | GPL-3.0 | priorités d'une spécialisation, citées telles quelles |
| SimulationCraft, données générées `sc_spell_data.inc` et `item_data.inc` (build du jeu écrit en tête) | GPL-3.0 | noms anglais des sorts et de l'équipement, reliés par numéro aux noms français des tables du jeu installé |

Les noms français viennent des tables du jeu installé (lecture seule, définitions WoWDBDefs déjà décrites pour
AetherWow3D) et restent sur le PC, en cache par version dans `cache/game_reference/`.

## Navigateur : fenêtre Tauri (`modules/browser/tauri/`, à compiler sur le PC)

Code source seulement dans le dépôt ; le programme compilé (`target/`) n'est pas versionné. Dépendances Rust
téléchargées par `cargo` depuis crates.io à la compilation : Tauri 2 et ses bibliothèques (MIT ou Apache-2.0,
`tauri-apps/tauri`), wry et tao (MIT ou Apache-2.0), webview2-com (MIT), et le moteur WebView2 de Windows déjà
installé avec le système ; serde et serde_json (MIT ou Apache-2.0) pour l'état des onglets. Outils de compilation, installés pour l'utilisateur et non distribués : Rust (rustup,
MIT ou Apache-2.0) et llvm-mingw 20261202 (mstorsjo/llvm-mingw : LLVM Apache-2.0 avec exception LLVM, mingw-w64
ZPL / licences libres), pour `windres` et `dlltool`.

## Dictionnaire Æther (module `dict_lab`)

Bibliothèques facultatives (`requirements-dict.txt`, `scripts\setup.ps1 -Dict`), ajoutées le 03/12/2026 :

| Paquet | Version | Licence | Usage |
|---|---|---|---|
| SudachiPy | 0.7.0 | Apache-2.0 | découpage et forme de base des phrases japonaises |
| SudachiDict-core | 20261015 | Apache-2.0 | dictionnaire de SudachiPy |
| jieba | 0.42.1 | MIT | découpage des phrases chinoises |
| kiwipiepy (+ kiwipiepy_model 0.25.0) | 0.25.1 | Apache-2.0 | découpage et lemmes coréens |
| pythainlp | 5.4.0 | Apache-2.0 | découpage des phrases thaïes (newmm) |

Données téléchargées à la demande (bouton « Installer les dictionnaires » ou `python -m modules.dict_lab.sources`)
dans `data/dict_lab/sources/`, transformées en base locale ; aucune n'est versionnée ni redistribuée par AetherTwin.
Chaque réponse du dictionnaire cite sa source.

| Source | Adresse | Licence | Usage |
|---|---|---|---|
| JMdict, Electronic Dictionary Research and Development Group | http://ftp.edrdg.org/pub/Nihongo/JMdict.gz | CC BY-SA 4.0 | japonais → anglais, français |
| KANJIDIC2, EDRDG | http://ftp.edrdg.org/pub/Nihongo/kanjidic2.xml.gz | CC BY-SA 4.0 | fiches des kanji |
| RADKFILE / KRADFILE (Michael Raine, Jim Breen, EDRDG) | http://ftp.edrdg.org/pub/Nihongo/kradzip.zip | CC BY-SA 4.0 | recherche par clés |
| KanjiVG (Ulrich Apel et contributeurs), version r20260714 | https://github.com/KanjiVG/kanjivg | CC BY-SA 3.0 | tracés, ordre des traits, modèles de l'écriture à la main |
| CC-CEDICT (MDBG) | https://www.mdbg.net/chinese/dictionary?page=cc-cedict | CC BY-SA 4.0 | chinois → anglais |
| Wiktionnaire (fr) et Wiktionary (en), extraits par kaikki.org (Tatu Ylonen, wiktextract) | https://kaikki.org | CC BY-SA 4.0 et GFDL | japonais, chinois, coréen, vietnamien, thaï |
| Tatoeba | https://tatoeba.org | CC BY 2.0 FR | phrases d'exemple et leurs traductions |
| Kanjium (mifunetoshiro), `accents.txt` | https://github.com/mifunetoshiro/kanjium | CC BY-SA 4.0 | accent tonal japonais (ajouté le 03/12/2026) |
| Listes JLPT de Jonathan Waller (tanos.co.uk), mises en CSV par elzup/jlpt-word-list (`out/all.csv`) | https://github.com/elzup/jlpt-word-list | CC BY (listes de J. Waller) | niveau JLPT des mots, indicatif : il n'y a plus de liste officielle |
| complete-hsk-vocabulary (Yanis Zafirópulos), `complete.min.json` | https://github.com/drkameleon/complete-hsk-vocabulary | MIT | niveau HSK 3.0 (sinon HSK 2.0) des mots chinois |

## Addon HermesAssistant (en jeu)

- Textures (`modules/gaming_hud/addon/HermesAssistant/Media/`) : dessinées par `scripts/gen_addon_media.py`, à partir
  du logo du projet ; aucune image du jeu ni d'un autre addon.
- Visages de chats d'Aether Quest et d'Orihime (`AetherQuest/Media/`, `Orihime/Media/`) : dessinés par
  `scripts/gen_cat_icons.py` avec des formes simples, d'après les chats d'Ov3rLoRd ; aucune image reprise.
- Polices : celles du client du jeu (Morpheus, police standard), désignées par leur chemin dans le jeu, jamais copiées.
- Questie : jamais copié (licence « tous droits réservés dans le doute ») ; lu pendant la partie s'il est installé.
- RestedXP : jamais lu ni copié (produit payant, licence fermée), ni ses parcours ni sa base.
- Bases de données d'émulateur : **jamais dans le dépôt**. Merci à leurs contributeurs, dont le travail est cité dans
  chaque paquet généré et affiché en jeu (`/aq quetes`) :
  - cMaNGOS classic-db et tbc-db — GPL-3.0 — https://github.com/cmangos ;
  - AzerothCore — GPL-2.0 — https://github.com/azerothcore/azerothcore-wotlk ;
  - Project SkyFire 5.4.8 (base R24.001) — GPL-3.0 — https://codeberg.org/ProjectSkyfire/database .
  `scripts/aetherquest_data.py` (notre code) lit un vidage que le joueur fournit lui-même et écrit l'addon
  `AetherQuest_Data` sur son PC (dossier ignoré par git) ; ces données ne sont ni livrées ni publiées. Les tests
  n'utilisent que des vidages fictifs.
  Étanchéité : tout ce qui vient d'un paquet est marqué en jeu ; la base apprise (`AetherQuestDB`) en est nettoyée à
  chaque déconnexion et la seule sortie prévue (`NS.Quests.ExportLearned`, future base communautaire) ne copie,
  champ par champ, que ce que le jeu a montré au joueur.
- Base communautaire d'Aether Quest (`modules/gaming_hud/community/aetherquest/`, `AetherQuest/Communaute.lua`) :
  données vues en jeu et envoyées par les joueurs eux-mêmes, sous Apache-2.0 ; citée en jeu (« Communauté Aether
  Quest »), revérifiée par `scripts/aq_community.py`, jamais mélangée aux bases GPL ni à la base apprise.
- Icônes du Cartographe et de l'Artisan (`Cartographe/Media/`, `Artisan/Media/`) : dessinées par
  `scripts/gen_addon_icons.py` (rose des vents, enclume), formes simples, aucune image reprise.

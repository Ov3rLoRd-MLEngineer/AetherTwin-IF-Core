# CHANGELOG_DEV — journal chronologique obligatoire

Chaque entrée : date et heure, agent (**Cloud** = Claude Code · **Local** = Qwen via Aider/OpenCode),
fichiers modifiés, raison, résultat des tests, décisions. La plus récente en bas.
Un agent qui modifie le code sans écrire ici est en faute.

---

## 2026-11-16 — J0 : initialisation du dépôt

- **Agent :** Cloud
- **Fichiers :** `CLAUDE.md`, `AGENT_HANDOFF.md`, `PROJECT_STATUS.md`, `ARCHITECTURE_MAP.md`,
  `README.md`, `LICENSE`, `NOTICE`, `THIRD_PARTY.md`, `pyproject.toml`, `requirements*.txt`,
  `.gitignore`, `.gitattributes`, `.github/workflows/tests.yml`, `config/*.yaml`,
  `scripts/gen_architecture_map.py`, `scripts/setup.ps1`, `tests/test_repo_hygiene.py`,
  `tests/test_architecture_map.py`, paquets vides `core/`, `modules/`.
- **Raison :** jalon J0 du plan (structure, conventions, suivi, CI).
- **Lu avant d'écrire :** `_import/wow_assistant_v9/` — `README.md`, `main.py`, `llm.py`,
  `game_connection.py`, `overlay.py`, `requirements.txt` en entier ; `ui.py` et
  `HermesAssistant.lua` par leur table des symboles.
- **Tests :** `ruff check .` propre ; `pytest` vert (voir l'entrée J1 pour le total).

### Relevés du poste

- `py -0p` : Python 3.11 (défaut) et 3.10. Pas de 3.12.
- OS : Windows 10 Professionnel 10.0.19045 (le cahier des charges disait Windows 11).
- `nvidia-smi -L` : **2 GPU** — RTX 5080 (16 303 MiB) et RTX 5060 Ti (16 311 MiB). Pas 3.
- `ollama --version` : 0.40.16. `qwen3-coder:30b-a3b-q4_K_M` installé.
- Absents du PATH : `aider`, `opencode`, `gh`. Présent : `claude` (`.cmd` et `.ps1`).
- `D:\OVERLORD\` : introuvable ou vide.

### Décisions

1. **Python 3.11** pour le venv : c'est la version de WoW Assistant, et 3.12 n'est pas installé.
2. **`_import/` est versionné tel quel** (`-text` dans `.gitattributes`) : c'est la preuve de l'origine
   du port et la référence de non-régression. Vérifié : aucun secret, aucun chemin de dossier
   utilisateur. Il contient des chemins d'installation de jeu par défaut (`E:/World of Warcraft/…`).
3. **`PROMPT_MAITRE_AetherTwin.md` est ignoré par Git** : document de travail privé, il n'a pas sa
   place dans le dépôt public.
4. **Identité Git locale au dépôt** (aucune identité globale n'existait) : `Ov3rLoRd-MLEngineer`,
   adresse `users.noreply.github.com`, pour ne pas publier d'adresse personnelle. À confirmer.
5. **Longueur de ligne 120** (ruff). Règles : E, F, W, I, B, UP, S.
6. **Deux profils matériels** dans `config/hardware_profiles.yaml` : `tri_gpu_48gb_nvidia` (déclaré)
   et `dual_gpu_32gb_nvidia` (mesuré). La topologie réelle sera mesurée au lancement.
7. **Texte de la licence Apache 2.0** copié depuis une distribution Python installée (texte standard).

---

## 2026-11-16 — J1 : relais Cloud ⇄ Local

- **Agent :** Cloud
- **Fichiers :** `scripts/relay_orchestrator.py`, `tests/test_relay_orchestrator.py`.
- **Raison :** jalon J1. Le relais protège la suite du développement pendant les coupures de quota.
- **Tests :** `pytest` → **42 réussis** (dont 34 pour le relais). `--dry-run` exécuté : code 0.
  Scénarios couverts : 429 transitoire, 429 persistant → bascule, message de limite → bascule
  immédiate, retour à T0 + fenêtre, redémarrage en phase locale (avant et après l'heure de retour),
  redémarrage en phase cloud, deux instances simultanées, verrou orphelin, Ctrl+C en phase cloud et
  en phase locale, agent local indisponible, état illisible.
- **Non testé en conditions réelles :** quota réel de Claude Code, Aider, OpenCode, API Anthropic réelle.

### Règle de quota consignée (lue le 16/11/2026)

Centre d'aide Claude, « How do usage and length limits work? »
(<https://support.claude.com/en/articles/11647753-how-do-usage-and-length-limits-work>) :
la période de cinq heures commence au premier message envoyé et la limite se réinitialise
entièrement cinq heures plus tard. Les offres Pro et Max ont en plus une limite hebdomadaire.
L'usage est partagé entre claude.ai, Claude Code et Claude Desktop. La documentation de Claude Code
décrit pour les offres Team/Enterprise une fenêtre « glissante » : les deux formulations ne sont pas
réconciliées. La durée reste donc un paramètre : `--window-minutes` (défaut 302 = 5 h + 2 min).

### Décisions

1. **Bibliothèque standard uniquement** pour le relais, sauf le backend `--backend api` qui utilise le
   **SDK officiel `anthropic`** (optionnel, importé à l'usage). Modèle par défaut `claude-opus-5-5`,
   modifiable par `--api-model` ou `ANTHROPIC_MODEL`. Le paramètre `fallbacks` (bêta) n'est pas activé.
2. **Limite assumée du backend API :** un appel d'API ne modifie aucun fichier. La réponse est écrite
   dans `logs/relay_api_last_response.md`. Pour un agent qui édite le dépôt : `--backend claude-code`.
3. **Deux niveaux d'erreur.** `QUOTA` (motifs « usage limit », « limit reached », ou `retry-after`
   > 300 s) : bascule immédiate. `TRANSIENT` (429, 529, surcharge) : backoff 5/10/20/40 s, puis bascule
   au 5ᵉ échec.
4. **Heure de retour** = `T0 + fenêtre`. Si le serveur annonce un `retry-after` plus tardif, il prime.
   Si `T0 + fenêtre` est déjà passé, attente de 15 minutes.
5. **Limite hebdomadaire :** non distinguée de la limite de 5 h. Si le quota est encore atteint au
   retour, le relais repart simplement pour un cycle local.
6. **Motifs cherchés seulement en cas d'échec** de Claude Code, car une réponse réussie peut parler de
   « 429 ». Claude Code est lancé avec `-p --output-format json`.
7. **Agent local relancé en boucle** jusqu'à l'heure de retour (20 passages au plus ; mise en pause
   après 3 échecs en moins de 60 s).
8. **`git add -A`** pour le commit `wip(local)` : acceptable parce que `.gitignore` exclut les secrets
   et l'état d'exécution, et que `tests/test_repo_hygiene.py` vérifie les fichiers suivis.

---

## 2026-11-16 (soir) — réponses d'Ov3rLoRd, agent local Claude Code via OmniRoute

- **Agent :** Cloud
- **Fichiers :** `scripts/relay_orchestrator.py`, `tests/test_relay_orchestrator.py`,
  `config/hardware_profiles.yaml`, `config/local.example.yaml`, `AGENT_HANDOFF.md`,
  `PROJECT_STATUS.md`, `README.md`.
- **Raison :** Ov3rLoRd a précisé son installation réelle. Aider n'est pas installé ; son agent local est
  Claude Code lancé avec `--model ollama/<modèle>` à travers OmniRoute (port 20128).
- **Tests :** `pytest` → 46 réussis ; `ruff check .` propre.

### Relevés

- `ollama show` : `qwen3-27b` (27,3 B), `qwen3-35b` (34,7 B), `qwen3-coder:30b` (30,5 B) sont **tous
  en Q4_K_M**, contexte maximal 262 144. Aucun Q8_0 installé.
- Journal d'Ollama : 2 GPU, 31,8 Gio au total, contexte par défaut 32 768, cache KV `q8_0`,
  flash attention activée, `keep_alive` 5 min, écoute sur `0.0.0.0:11434`.
- OmniRoute 3.8.52 : écoute sur `0.0.0.0:20128` **sans clé** (avertissement affiché par OmniRoute).
- Dépôt Ov3rLoRd (public) : **237 commits sur `main`** — le chiffre déclaré est confirmé ; 239 toutes
  branches ; premier commit le 23/06/2026, dernier le 10/08/2026 ; 26 branches.
- Recherche de motifs de clés dans l'état courant (`HEAD`) du dépôt Ov3rLoRd : aucun résultat.
  **L'historique n'a pas été scanné.**

### Décisions

1. **Agent local par défaut : `claude-code`** (au lieu d'`aider`). Le relais pose
   `ANTHROPIC_BASE_URL`, une valeur factice pour `ANTHROPIC_AUTH_TOKEN`, et **vide
   `ANTHROPIC_API_KEY`** pour qu'une vraie clé ne parte jamais vers le routeur local.
2. **`--permission-mode acceptEdits` par défaut** pour Claude Code, côté cloud et côté local : sans
   cela un agent non interactif n'écrit aucun fichier. Modifiable par `--claude-arg` / `--local-arg`.
   Non vérifié : les commandes (tests, commit) peuvent encore demander une autorisation.
3. **`ANTHROPIC_CONTEXT_LENGTH` aligné sur `num_ctx`** (32 768) et non sur 150 000 comme dans le
   lanceur. Effet réel non vérifié : Claude Code affiche « context assumed to be 200k tokens » pour un
   modèle `ollama/...`, ce qui laisse penser que la variable est ignorée.
4. **Modèle local par défaut inchangé** (`qwen3-coder:30b-a3b-q4_K_M`) ; `--local-model qwen3-27b:latest`
   pour utiliser celui du lanceur.

---

## 2026-11-16 (nuit) — J2, première moitié : moniteur GPU, contrat de module, gardiens

- **Agent :** Cloud
- **Fichiers :** `core/hardware/gpu_monitor.py`, `core/module_api.py`, `core/guardians/inoue.py`,
  `core/guardians/fuma.py`, `tests/core/test_gpu_monitor.py`, `tests/core/test_module_api.py`,
  `tests/core/test_guardians.py`, `requirements.txt`, `THIRD_PARTY.md`, fichiers de suivi.
- **Raison :** jalon J2 (tâches 1, 2, 4 et 5 de `AGENT_HANDOFF.md`).
- **Tests :** `pytest` → **89 réussis** ; `ruff check .` propre.
- **Exécution réelle :** `python -m core.hardware.gpu_monitor` → backend `pynvml`, 2 GPU,
  32 614 MiB au total (RTX 5080 : 16 303 MiB ; RTX 5060 Ti : 16 311 MiB), températures et puissances lues.
- **Reste du J2 :** bus, ordonnanceur GPU, daemon, API HTTP locale.

### Décisions

1. **Trois backends GPU** : `pynvml`, puis `nvidia-smi` en sous-processus (aucune dépendance), puis
   « inconnu ». Le cahier des charges demandait `pynvml` + repli ; `nvidia-smi` ajoute un repli utile
   sans coût. Toujours aucun backend AMD.
2. **Une mesure indisponible vaut `None`**, jamais 0 : pas d'alerte ni de chiffre inventé.
3. **Inoue est une comptabilité**, pas un pilote : elle décide (accordé / en file / refusé) et dit
   quels modèles décharger ; le déchargement réel (`keep_alive=0` d'Ollama) sera fait par le routeur
   LLM. Elle expose la VRAM mesurée à côté de la VRAM attribuée, pour comparer.
4. **Sans GPU, budget = 0** : seuls les modules sans besoin VRAM démarrent (mode dégradé explicite).
5. **Fuma met au repos** un module après 3 redémarrages ratés (délais 5, 10, 20 s), et lui rend ses
   essais après 5 minutes de bonne santé. Plage de nuit par défaut : 23 h → 7 h.

---

## 2026-11-16 (nuit) — J2, seconde moitié : bus, ordonnanceur, démon, API locale

- **Agent :** Cloud (session interrompue par la limite d'usage juste après ce commit)
- **Fichiers :** `core/bus.py`, `core/module_runner.py`, `core/scheduler.py`, `core/daemon.py`,
  `core/api.py`, `tests/core/test_bus_scheduler.py`, `tests/core/test_daemon.py`, `requirements*.txt`.
- **Tests :** `pytest tests/core` → 64 réussis, rejoués 3 fois sans échec ; `ruff check .` propre.
- **Exécution réelle :** `python -m core.daemon` → API sur 127.0.0.1:5750 ; `/health` : Windows 10,
  `pynvml`, total 31,85 Go, budget 28,66 Go ; `/gpu` : les 2 cartes ; `/events` : `hub.started`.
- **Décisions d'Ov3rLoRd :** rester en Q4_K_M tant qu'il n'y a que 32 Go ; contexte local limité à
  32 768 ; pas de push GitHub pour l'instant, travail en local.
- **Décisions techniques :** bus en `multiprocessing.connection` avec clé aléatoire par lancement et
  messages JSON (jamais `pickle`) ; un module par processus via `core.module_runner` ; `/ask` rend 503
  tant que `core/llm_router.py` n'existe pas.
- **Non fait :** détection de fenêtres, interface générée à la volée, pilotage d'Ollama par Inoue ;
  `AGENT_HANDOFF.md`, `README.md`, `THIRD_PARTY.md` et `logs/relay_tasks.md` ne reflètent pas encore
  cette seconde moitié (compte de tests, licences de fastapi/uvicorn/psutil/httpx).
  → Rattrapé dans le commit `docs:` suivant.

---

## 2026-11-17 — correctifs de WoW Assistant v9 (demande d'Ov3rLoRd, avant J3)

- **Agent :** Cloud
- **Fichiers :** `_import/wow_assistant_v9/` : `ui.py`, `webhost.py`, `clipboard.py` (nouveau), `README.md` ;
  `tests/wow_assistant_v9/conftest.py`, `tests/wow_assistant_v9/test_ui_fixes.py` ; `CLAUDE.md`,
  `requirements.txt`, `THIRD_PARTY.md`, fichiers de suivi.
  Copie des fichiers corrigés (plus `main.py` et `widgets_builtin.py`) dans
  `D:\Hermes-Agent\wow_assistant_v9`, avec sauvegarde des originaux dans
  `_sauvegarde_avant_correctifs_2026-11-17/`.
- **Constat préalable :** la copie d'usage d'Ov3rLoRd (`D:\Hermes-Agent`, 16/11 20 h 01) était plus ancienne
  que `_import/` (16/11 20 h 49). `_import/` contenait déjà la barre d'outils élargie et les textes d'aide
  replacés ; une partie des défauts signalés venait donc de la version utilisée.
- **Tests :** `pytest` → 132 réussis (dont 22 nouveaux, headless) ; `ruff check .` propre.
- **Vérifications réelles :**
  - Fermeture : vraies fenêtres SDL, overlay ouvert puis fermé, `WM_CLOSE` envoyé à la fenêtre principale.
    Ancienne version : l'appli reste ouverte. Nouvelle : elle se ferme. Refait sur le dossier Hermes-Agent.
  - Widgets web : `webhost.py` lancé avec pywebview 6.2.1 (Python 3.10) sur une page locale. Ancienne
    version : `WS_EX_NOACTIVATE` présent. Nouvelle : absent.
  - Rendu : captures des 8 pages de Paramètres, du menu contextuel et de l'overlay, relues à l'œil.
- **Non vérifié :** la frappe réelle dans Open WebUI et YouTube, la conservation des sessions entre deux
  lancements, le comportement avec le jeu ouvert.

### Causes et corrections

1. **Fermeture impossible après l'overlay.** Avec deux fenêtres SDL (l'overlay reste créé, seulement
   masqué), la croix envoie `WINDOWCLOSE` et non `QUIT`. Le code ignorait `WINDOWCLOSE` pour toutes les
   fenêtres. Désormais : fenêtre principale → quitter ; fenêtre overlay → fermer l'overlay.
2. **Pas de clavier dans les widgets web.** `focus=False` fait poser `WS_EX_NOACTIVATE` par pywebview.
   Passé à `focus=True`. Contrepartie : le widget prend la saisie à son ouverture.
3. **Saisie.** `pygame.key.set_repeat(400, 35)` ; curseur (flèches, Début, Fin, Suppr, clic) ; Ctrl+A/C/X/V,
   Maj+Inser ; menu du clic droit ; défilement du texte long. La répétition est ignorée hors d'un champ et
   pour Échap/Entrée (sinon Échap maintenu fermerait la modale puis l'appli). AltGr (Ctrl+Alt) n'est pas
   pris pour un raccourci, pour que « @ » reste saisissable en AZERTY.

### Décisions

1. **Sélection « tout ou rien »** (Ctrl+A), pas de sélection partielle : suffisant pour copier une adresse
   ou une clé, et bien plus simple.
2. **Un champ masqué n'est jamais copié ni coupé** (clé API) ; y coller reste possible.
3. **`_import/` n'est plus figé** : il suit les correctifs demandés, reportés dans `D:\Hermes-Agent`.
4. **Modèles 3D : non entrepris.** Le jeu ne fournit pas de rendu du personnage à un addon, et afficher
   les modèles demande soit d'extraire et de rendre les fichiers du jeu (moteur 3D complet), soit une page
   web tierce. Piste réaliste : un widget web pointant vers une visionneuse en ligne, à étudier après J3.

---

## 2026-11-17 — WoW Assistant : effacement de clé API, lancement en Python 3.11

- **Agent :** Cloud
- **Fichiers :** `_import/wow_assistant_v9/` : `ui.py`, `README.md`, `Lancer WoW Assistant.bat` (nouveau) ;
  `tests/wow_assistant_v9/test_ui_fixes.py`. Mêmes fichiers copiés dans `D:\Hermes-Agent\wow_assistant_v9`.
  Hors dépôt : `Lancer OmniRoute.bat` créé sur le bureau d'Ov3rLoRd (force `OMNIROUTE_SERVER_HOST=127.0.0.1`).
- **Tests :** `pytest` → 134 réussis ; `ruff check .` propre.
- **Retour d'Ov3rLoRd (test réel) :** frappe au clavier dans Open WebUI : OK ; Open WebUI conserve la
  connexion entre deux lancements ; YouTube s'affiche mais la connexion au compte est refusée (attendu :
  Google bloque les fenêtres web intégrées) ; fermeture de l'appli : OK.
- **Python 3.11 :** l'appli ne tournait qu'en 3.10 parce que `pywebview` n'était installé que là.
  `py -3.11 -m pip install pywebview` fait (pywebview 6.2.1, pythonnet 3.2.1). Vérifié : fenêtre web créée
  et activable sous 3.11, tous les modules de l'appli s'importent.
- **Réseau :** Ollama écoute sur `127.0.0.1:11434` (journal du 17/11), OmniRoute sans avertissement.

### Décisions

1. **Clé API : saisie dans l'interface conservée** (choix d'Ov3rLoRd : plus simple pour un utilisateur).
   Ajout d'un bouton « × » qui efface la clé du champ et de `settings.json` immédiatement.
2. **Trois GPU sur une seule machine** (choix d'Ov3rLoRd) : pas de serveur Ollama séparé pour l'instant.
   L'adresse d'Ollama reste configurable.
3. **Modèles 3D : abandonnés pour l'instant** (accord d'Ov3rLoRd).

### À signaler

- La variable utilisateur `OLLAMA_NUM_CTX=65536` n'apparaît pas dans la configuration lue par Ollama
  (le journal liste `OLLAMA_CONTEXT_LENGTH:0` et calcule `default_num_ctx=32768`). Elle semble sans effet.
- OmniRoute signale `STORAGE_ENCRYPTION_KEY` non définie alors qu'une base existe : à traiter par Ov3rLoRd.

---

## 2026-11-17 — WoW Assistant : écran Voix ; diagnostic de l'avertissement d'OmniRoute

- **Agent :** Cloud
- **Fichiers :** `_import/wow_assistant_v9/` : `ui.py`, `voice.py`, `settings.py`, `README.md` ;
  `tests/wow_assistant_v9/` (3 tests ajoutés). Mêmes fichiers copiés dans `D:\Hermes-Agent\wow_assistant_v9`.
- **Tests :** `pytest` → 137 réussis ; `ruff check .` propre.
- **Défauts vus sur une capture d'Ov3rLoRd :**
  1. Avec le moteur faster-whisper, le champ « modèle » était partagé avec l'API et valait `whisper-1`,
     que faster-whisper refuse. Nouveau réglage `voice.stt.fw_model` (défaut `small`), choisi par boutons.
  2. Le message d'état en bas de la fenêtre chevauchait la mention de droite : il est maintenant abrégé.
- **Non vérifié :** une transcription réelle avec faster-whisper (pas de micro ni de modèle téléchargé ici).

### Diagnostic OmniRoute (lecture seule, aucune valeur secrète affichée)

- L'avertissement vient de `bin/omniroute.mjs` : si `STORAGE_ENCRYPTION_KEY` est vide **et** qu'une base
  existe, OmniRoute refuse de créer une clé, par prudence. Il ne vérifie pas si la base est chiffrée.
- La base d'Ov3rLoRd ne contient **aucun** identifiant chiffré (0 valeur au format `enc:v1:`) : 5 connexions
  de fournisseurs, dont 2 avec jetons et clés **en clair**. Aucune clé n'a donc été perdue.
- D'après `src/lib/db/encryption.ts` : sans clé, stockage en clair ; avec une clé, les valeurs en clair
  restent lisibles et les nouvelles écritures sont chiffrées.
- Rien n'a été modifié chez OmniRoute. La décision (laisser tel quel, ou activer le chiffrement en créant
  `.env` dans le dossier `.omniroute`) revient à Ov3rLoRd.

---

## 2026-11-17 — WoW Assistant : faster-whisper « non installé » alors qu'il l'est

- **Agent :** Cloud
- **Fichiers :** `_import/wow_assistant_v9/voice.py`, `webwidget.py` ; un test ajouté. Copiés dans
  `D:\Hermes-Agent\wow_assistant_v9`.
- **Cause :** le `pip` nu d'Ov3rLoRd appartient à Python 3.10 ; l'appli tourne en 3.11 depuis le lanceur.
  `pip install faster-whisper` l'avait donc installé dans le mauvais Python.
- **Fait :** `py -3.11 -m pip install faster-whisper` (1.2.1 ; CTranslate2 voit 2 périphériques CUDA).
  L'installation avait monté `certifi`, que le paquet `hermes-agent` d'Ov3rLoRd fixe à 2026.5.20 :
  version remise, `pip check` ne signale plus ce conflit. Les autres avertissements de `pip check`
  (aiohttp, annotated-doc, botocore) existaient avant et n'ont pas été touchés.
- **Messages d'erreur :** ils donnent maintenant la commande exacte pour le Python qui fait tourner
  l'appli (`py -3.11 -m pip install …`), pour faster-whisper et pour pywebview.
- **Tests :** `pytest` → 138 réussis ; `ruff check .` propre.
- **Non vérifié :** une transcription réelle (le modèle n'a pas été téléchargé).

### OmniRoute : état constaté, aucune action

`storage.sqlite` n'est plus dans le dossier `.omniroute` : il est dans la corbeille de Windows, et une
copie est dans `storage.sqlite.rar`. Les fichiers `-wal` (4 Mo) et `-shm` sont restés. Un `.env` vide a
été créé. OmniRoute est arrêté. Rien n'a été touché : la suite dépend de ce qu'Ov3rLoRd voulait faire.

---

## 2026-11-17 — OmniRoute : chiffrement activé (hors dépôt, à la demande d'Ov3rLoRd)

- **Agent :** Cloud. Aucun fichier du dépôt n'est concerné, hors ce journal.
- Ov3rLoRd a restauré `storage.sqlite` depuis la corbeille. Relue en lecture seule : mêmes 5 connexions
  qu'avant, toujours en clair. OmniRoute arrêté (port 20128 libre, aucun processus).
- Sauvegarde de `storage.sqlite`, `-wal`, `-shm` et `.env` dans
  `sauvegarde_avant_chiffrement_2026-11-17_023453` (dossier `.omniroute`).
- Clé aléatoire de 32 octets écrite dans `.env` (`STORAGE_ENCRYPTION_KEY`), jamais affichée ni consignée.
- **Non vérifié :** le redémarrage d'OmniRoute avec cette clé, et le fait que les fournisseurs répondent
  toujours. À faire par Ov3rLoRd.
- **Retour arrière :** OmniRoute arrêté, remettre les quatre fichiers de la sauvegarde à leur place.
- **Retour d'Ov3rLoRd :** OmniRoute redémarre, la clé est chargée, la topologie des fournisseurs est correcte
  (un fournisseur, « Gemini Web (Free) », est en erreur : non investigué).

---

## 2026-11-17 — J3 : gaming_hud, GameAdapter, routeur LLM

- **Agent :** Cloud
- **Fichiers :**
  - déplacés : `_import/wow_assistant_v9/` → `modules/gaming_hud/app/` (sans modification) ; addon Lua →
    `modules/gaming_hud/addon/HermesAssistant/` ; `tests/wow_assistant_v9/` → `tests/gaming_hud/` ;
  - nouveaux : `modules/gaming_hud/__init__.py`, `__main__.py`, `module.py`, `manifest.json`,
    `adapters/{base,privacy,wow_retail,log_tail,screen_ocr}.py`, `rules/log_tail.example.yaml`,
    `core/config.py`, `core/llm_router.py`, `tests/gaming_hud/test_adapters.py`, `test_module.py`,
    `tests/core/test_llm_router.py` ;
  - modifiés : `core/api.py`, `core/daemon.py`, `core/module_runner.py`, `modules/gaming_hud/app/main.py`
    (contexte de l'assistant fourni par l'adaptateur), `config/*.yaml`, fichiers de suivi.
    `main.py` recopié dans `D:\Hermes-Agent\wow_assistant_v9`.
- **Tests :** `pytest` → 200 réussis, 2 ignorés (tests réels sur GPU, lancés à la main et réussis) ;
  `ruff check .` propre.
- **Vérifications réelles :**
  1. `python -m modules.gaming_hud` : fenêtre ouverte, SavedVariables du jeu lues, fermeture par la croix, code 0.
  2. Adaptateur WoW sur les données réelles : état lu ; aucun nom, compte ni chemin dans la sortie Showcase.
  3. `screen_ocr` avec `qwen2.5vl:7b` sur une image générée : 3 valeurs lues sur 3 ; 16,7 s à froid ;
     6 464 MiB sur la RTX 5060 Ti.
  4. Routeur LLM : `qwen3-27b` (16,77 Gio, 10,9 s) puis `qwen3-coder:30b` (19,69 Gio, 14,0 s), `num_ctx`
     32 768 ; un seul gros modèle en mémoire à chaque instant ; VRAM rendue après déchargement.
  5. Bout en bout : démon réel → `gaming_hud` activé par l'API → état du jeu publié → `/ask` au modèle
     local avec le contexte du jeu → réponse correcte (zone et niveau). Puis le `LLMClient` de l'appli,
     inchangé, pointé sur le Hub : 17 modèles listés, réponse reçue.
- **Non vérifié :** OBS réel (simulé par un faux processus) ; `log_tail` et `screen_ocr` sur un vrai jeu ;
  le mode `hermes.exe` ; l'appli lancée avec le jeu ouvert après le déplacement.

### Décisions

1. **Imports à plat conservés dans `app/`.** Convertir 30 fichiers en imports de paquet aurait été un
   remaniement risqué, sans bénéfice à 8 jours de la clôture, et aurait cassé la copie autonome de
   Ov3rLoRd. Le dossier est ajouté au chemin d'import par `ensure_app_path()`, uniquement dans le processus
   qui en a besoin. Conséquence assumée : `app/` est exclu du lint et de la liste des signatures.
2. **`modules/gaming_hud.py` n'existe pas** : Python ne permet pas un fichier et un paquet de même nom.
   Le « point d'entrée mince » demandé est `modules/gaming_hud/__init__.py` + `__main__.py`.
3. **Le module du Hub est un service de données sans fenêtre.** L'application Pygame reste indépendante
   (`python -m modules.gaming_hud`). Le module lit l'état par un adaptateur et le publie sur le bus.
4. **Le filtre de confidentialité ne fait pas confiance à la forme des données** : il supprime toute clé
   au nom sensible et nettoie toute chaîne (e-mails, chemins, jetons), à n'importe quelle profondeur.
   Par défaut le nom du personnage reste affiché et l'or est arrondi à un chiffre significatif.
5. **En Showcase, le contexte destiné à l'assistant est bâti sur l'état filtré**, pas sur l'état brut.
6. **Les sections de plus de 20 Ko ne sont pas publiées sur le bus** (collections, hauts faits…) : elles
   sont listées dans `omitted`.
7. **L'assistant de l'appli passe par le Hub sans modification de son code** : le Hub expose
   `/v1/models` et `/v1/chat/completions` ; il suffit de régler l'adresse du serveur sur
   `http://127.0.0.1:5750`. Le mode `hermes.exe` est donc conservé tel quel.
8. **Routeur LLM avancé de J5 à J3**, car le branchement de l'assistant en dépend. « Gros modèle » =
   plus de 8 Go : un seul chargé à la fois. Les petits modèles (vision 7 B) cohabitent.
   L'estimation avant chargement vaut la taille des poids × 1,15 ; elle est remplacée par la mesure
   réelle dès la première réponse.
9. **`screen_ocr` reste marqué expérimental** : un modèle de vision peut se tromper. Les valeurs sont
   validées par type ; une valeur illisible reste absente.

---

## 2026-11-17 — J4 : overlay OBS, monitoring GPU, logo

- **Agent :** Cloud
- **Fichiers :** `modules/gaming_hud/obs_server.py`, `modules/gaming_hud/web/obs_hud.{html,css,js}`,
  `assets/logo_if_core.svg`, `assets/logo_if_core_mono.svg`, `tests/gaming_hud/test_obs_hud.py`,
  `docs/captures/obs_hud.png` ; modifiés : `modules/gaming_hud/module.py`, `pyproject.toml`,
  `requirements-dev.txt`, `THIRD_PARTY.md`, fichiers de suivi.
- **Tests :** `pytest` → 218 réussis, 2 ignorés (tests réels sur GPU) ; `ruff check .` propre.
- **Vérifications réelles :**
  1. Rendu dans Edge piloté par Playwright : textes, jauges, logo chargé, **fond transparent**, aucune
     erreur en console ; un nom contenant du HTML hostile est affiché tel quel, jamais interprété.
  2. Hub lancé, `gaming_hud` activé : `http://127.0.0.1:5757/obs-hud/state` rend le personnage réel et
     les deux GPU réels (charge, VRAM, température, puissance) ; écoute sur 127.0.0.1 ; aucun chemin,
     aucun dossier de compte, aucune clé `source_file` dans la réponse ; port libéré à l'arrêt.
- **Non vérifié :** l'affichage dans OBS lui-même ; la bascule déclenchée par le vrai `obs64.exe`.

### Décisions

1. **Serveur de l'overlay en bibliothèque standard**, dans le processus du module : pas de FastAPI ici,
   pour que le module reste léger et isolé du démon.
2. **La page est toujours filtrée en mode Showcase**, même si le module n'y est pas : elle est faite pour
   être diffusée. Le serveur ne lit qu'une fonction `snapshot()` fournie par le module.
3. **Liste fermée de fichiers servis** (pas de service de dossier) : aucune traversée de chemin possible.
4. **Politique de sécurité de page stricte** (`default-src 'none'`, scripts et styles de même origine
   seulement) et données écrites avec `textContent`.
5. **SSE plutôt que WebSocket** : unidirectionnel, sans dépendance, reconnexion gérée par le navigateur.
6. **Playwright pilote le navigateur déjà installé** (Edge ou Chrome) : pas de téléchargement de
   Chromium. Le test est ignoré si aucun navigateur n'est pilotable.
7. **Logo** : Yin & Yang géométrique, Inoue claire avec taches calico, Fuma sombre avec rayures
   argentées. Écrit à la main en SVG, remplaçable par un dessin définitif.

---

## 2026-11-17 — J5 (première partie) : genesis_lab

- **Agent :** Cloud
- **Fichiers :** `modules/genesis_lab/{__init__,bio,astro,chem,tutor,module}.py`, `manifest.json`,
  `tests/genesis_lab/test_calculs.py`, `test_tutor_module.py`, fichiers de suivi.
- **Tests :** `pytest` → 266 réussis, 2 ignorés ; `ruff check .` propre.
- **Vérifié :** chaque calcul contre une valeur de référence connue — année sidérale (365,2569 j), période
  de Mars, orbite géostationnaire (42 164 km), vitesse et période de l'ISS, vitesse de libération
  terrestre, rayon de Schwarzschild du Soleil, magnitudes absolues du Soleil et de Sirius, distance de
  Proxima ; masses molaires (H2O, CO2, glucose, Ca(OH)2, Al2(SO4)3…), volume molaire (22,414 L), pH de
  l'acide acétique 0,1 mol/L (2,875), K pour ΔG° = −RT ln 10 ; code génétique (64 codons, 3 stops),
  distance de Hamming et alignement de Needleman-Wunsch sur des exemples classiques.
  Module lancé dans le démon réel : calcul demandé sur le bus, résultat rendu.
- **Non vérifié :** le Professeur avec le modèle local réel (LLM factice dans les tests) ; la comparaison
  croisée avec Biopython ; la recherche de sources (aucune base vectorielle encore).
- **Erreur de test corrigée en route :** une valeur de référence de GC % était fausse dans mon test
  (9 bases G/C comptées au lieu de 10). Le code était juste ; le test a été corrigé, pas le code.

### Décisions

1. **Le code calcule, le LLM explique.** Les énoncés, les réponses et la correction viennent des fonctions
   déterministes. Le LLM reçoit la réponse déjà calculée, avec la consigne de ne pas la recalculer ; un
   garde-fou réinsère la valeur calculée si le texte du modèle l'omet.
2. **Aucune dépendance** pour les calculs (Biopython reste optionnel et n'est pas utilisé).
3. **Liste blanche d'outils** dans le module (`TOOLS`) : un nom d'outil venu d'un LLM ne peut désigner
   aucune autre fonction. Pas de `getattr` sur un nom reçu.
4. **L'énoncé d'un exercice est envoyé sans sa réponse** ; l'exercice est reconstruit côté module à partir
   de (domaine, niveau, graine) pour corriger.
5. **Adaptation simple et lisible** : deux réussites d'affilée font monter d'un niveau, deux échecs font
   descendre ; trois niveaux (débutant, intermédiaire, avancé) règlent le vocabulaire demandé au LLM.
6. **Unités dans les noms de fonctions** (`_m`, `_s`, `_kg`, `_pa`, `_k`, `_mol`) et refus des valeurs non
   physiques (négatives, nulles, non finies).

---

## 2026-11-17 — Professeur : essai réel et garde-fou sur les nombres

- **Agent :** Cloud
- **Fichiers :** `modules/genesis_lab/tutor.py`, `tests/genesis_lab/test_tutor_module.py`, suivi.
- **Essai réel** (`qwen3-27b:latest`, `num_ctx` 32 768, réponse fausse à un exercice de Kepler, niveaux
  débutant et avancé) : le vocabulaire s'adapte au niveau ; la valeur calculée par le code (89,0 jours) est
  conservée ; réponses en 5 à 11 s.
- **Défaut constaté pendant l'essai :** au niveau avancé, le modèle a écrit un calcul intermédiaire de son
  cru et faux (« racine cube de 0.059319 … 0.39 ans »), malgré la consigne de ne donner aucun autre nombre.
- **Correction :** `foreign_numbers` compare les nombres du texte à ceux fournis par le code (énoncé,
  réponse, démarche, réponse de l'élève). Un nombre étranger → le reproche précis est renvoyé au modèle
  une fois ; s'il recommence, son texte est écarté et l'explication type est donnée. Les petits entiers
  (exposants, « 3ᵉ loi ») sont admis ; « 89,0 » vaut « 89.0 ».
- **Après correction, même essai réel :** aucune explication ne contient de nombre étranger.
- **Limite connue :** le garde-fou contrôle les nombres, pas le sens des phrases. Une phrase fausse sans
  nombre nouveau passerait. Essai réel limité à un exercice et deux niveaux.
- **Tests :** `pytest` → 268 réussis, 2 ignorés ; `ruff check .` propre.

## 2026-11-17 — Lancement simple : lanceur .bat et tableau de bord

- **Agent :** Cloud
- **Fichiers :** `Lancer AetherTwin.bat`, `core/web/{dashboard.html,dashboard.css,dashboard.js,logo.svg}`,
  `core/api.py`, `core/daemon.py`, `config/local.example.yaml`, `tests/core/test_dashboard.py`,
  `tests/core/test_daemon.py`, `PROJECT_STATUS.md`. Hors dépôt : raccourci `AetherTwin.lnk` sur le bureau.
- **Raison :** Ov3rLoRd lançait `python -m core.daemon` depuis `.venv\Scripts` et `modules\gaming_hud\app` :
  `ModuleNotFoundError`, car `-m` exige la racine du projet. Le lanceur se place lui-même à la racine et
  utilise le Python du `.venv` ; il crée `config/local.yaml` depuis l'exemple s'il manque.
- **Ajouts :** page `/` (GPU, modules avec Lancer/Arrêter, assistant, Professeur, liens), CSP stricte, fichiers
  servis seulement depuis `core/web/` ; `Daemon.command()` et `POST /modules/{nom}/command/{cmd}` (attend la
  réponse `module.<nom>.result` portant le même `request_id`) ; options `--open` et `--activate` du démon ;
  si le port est déjà pris, le lanceur ouvre simplement le tableau de bord. Section `genesis_lab` dans
  l'exemple de configuration (explications par le modèle local via le Hub).
- **Tests :** ruff propre ; pytest vert. **Essai réel** : Hub lancé avec `gaming_hud` et `genesis_lab`,
  tableau de bord affichant les deux GPU réels, exercice de GC % corrigé, explication rédigée par
  `qwen3-27b` (~30 s, chargement compris).

## 2026-11-17 — J5 (2/2) : base vectorielle, collecte web polie, ingestion nocturne

- **Agent :** Cloud
- **Fichiers :** `core/knowledge/{__init__,store,fetcher,service}.py`, `config/knowledge_sources.yaml`,
  `config/allowlist.yaml` (`web_domains: wikipedia.org`), `config/local.example.yaml` (section `knowledge`),
  `core/guardians/fuma.py` (tâches de nuit récurrentes), `core/daemon.py`, `core/api.py` (`/knowledge`,
  `/knowledge/search`, `/knowledge/ingest`), `core/web/dashboard.*` (encadré Connaissances),
  `modules/genesis_lab/{module,tutor}.py` (`hub_search`, sources dédoublonnées), `.gitignore`, tests.
- **Choix :** SQLite et bibliothèque standard (pas de numpy ni de base externe) ; embedding par Ollama local,
  injectable ; un texte ajouté sans embedding est gardé sans vecteur et `reindex()` rattrape ; ingestion dans un
  fil séparé pour ne jamais bloquer le tour du démon.
- **Problèmes :** 1) l'extraction gardait les bandeaux de Wikipédia → filtre par classes ; 2) ce filtre, en
  sous-chaîne, masquait toute la page (`vector-toc-available`) → comparaison jeton par jeton, test ajouté ;
  3) en mode dégradé, « Code génétique » sortait pour « pH acide faible » → pondération idf, mots de 2 lettres,
  mots vides, bonus de titre ; 4) une même page citée deux fois → dédoublonnage.
- **Tests :** ruff propre ; pytest vert. **Réel** : 18 pages Wikipédia FR collectées depuis le tableau de bord
  (robots.txt respecté, 5 s d'écart), 377 passages ; recherche pertinente sur 5 sujets ; Professeur avec
  sources citées et explication de `qwen3-27b`. **Non vérifié** : vecteurs réels (aucun modèle d'embedding).

## 2026-11-17 — J6 : scantrad, traduction locale de manga

- **Agent :** Cloud
- **Fichiers :** `modules/scantrad/{__init__,__main__,cli,detect,hub_stages,module,pipeline,testpage,typeset}.py`,
  `modules/scantrad/{manifest.json,README.md}`, `tests/scantrad/`, `tests/data/scantrad/page_test.{png,json}`,
  `docs/captures/scantrad_page_test_fr.png`, `core/api.py` (`num_ctx`, `think`, `temperature` sur
  `/v1/chat/completions`), `requirements.txt` (opencv-python-headless 5.0.0.93, numpy 2.4.6),
  `Lancer AetherTwin.bat` (entrée 4), `.gitignore`, `core/knowledge/service.py`, suivi.
- **Choix :** OCR par le modèle de vision local via le Hub plutôt que manga-ocr (pas de PyTorch) ; détection et
  effacement OpenCV (repli prévu par le prompt maître) ; un appel de traduction par page avec glossaire filtré ;
  chaque étape est un objet remplaçable de `Scantrad`.
- **Problèmes :** 1) `data/` dans `.gitignore` excluait aussi `tests/data/` → règles ancrées `/data/`, `/cache/` ;
  2) cela rendait visible le cache de WoW Assistant (instantané du personnage) → `modules/**/cache/` exclu,
  vérifié par `git check-ignore` ; 3) un commentaire en fin de ligne de `.gitignore` fait partie du motif →
  commentaire sur sa propre ligne ; 4) une collecte après l'installation du modèle d'embedding n'aurait jamais
  calculé les vecteurs des pages inchangées → rattrapage automatique, testé.
- **Tests :** ruff propre ; pytest vert. **Réel** : page de test, 5 bulles dans l'ordre manga, OCR exact,
  traduction naturelle, 23,6 s, VRAM au plus haut 26 153 MiB. Sans Hub : message clair, code 2.
  **Non vérifié** : vraie page scannée ; entrée 4 du lanceur jouée de bout en bout.

## 2026-11-17 — scantrad sur une vraie page : détection par le texte

- **Agent :** Cloud
- **Constat d'Ov3rLoRd (test 13) :** sur une vraie page, peu de bulles prises et texte d'origine non effacé.
- **Cause :** l'heuristique cherchait des bulles **fermées** sur fond **blanc** ; sur un scan, le papier est gris
  (95e centile à 221), les bulles sont ouvertes et le texte est vertical : une seule bulle trouvée, et deux
  faux positifs (jambe, cheveux) sur lesquels la traduction a été posée.
- **Fichiers :** `modules/scantrad/{detect,pipeline,hub_stages,typeset,cli}.py`, `README.md`, tests.
- **Changements :** `detect_text_blocks` (encre de taille « caractère » sur papier clair, densité d'encre,
  regroupement, fusion des colonnes d'une même bulle), agrandissement des petites pages, l'OCR écarte les faux
  positifs (« AUCUN », pas de japonais) avec une seconde lecture plus large, effacement de l'encre fine
  seulement (masque élargi d'un demi-caractère pour la ponctuation), zone d'écriture = plage claire de la
  bulle, ponctuation française insécable. Une tentative d'élargir les boîtes elles-mêmes a fusionné des
  bulles voisines et effacé du dessin : annulée, seul le masque d'effacement est élargi.
- **Tests :** ruff propre ; pytest vert. **Réel** (page d'Ov3rLoRd, non versionnée) : 4 bulles traduites,
  7 faux positifs écartés, dessin intact ; ratés : texte manuscrit et texte rogné au bord.

## 2026-11-17 — Hub tout-en-un dans le navigateur (onglets)

- **Agent :** Cloud
- **Demande d'Ov3rLoRd :** tout faire depuis le navigateur, en onglets, et lancer WoW Assistant depuis le Hub.
- **Fichiers :** `core/web/dashboard.{html,css,js}`, `core/api.py`, `core/daemon.py`, `core/module_api.py`
  (champ `app` du manifeste), `modules/gaming_hud/manifest.json`, `Lancer AetherTwin.bat` (plus de menu),
  `tests/core/{test_dashboard,test_module_api,sleeper}.py`, `tests/scantrad/test_scantrad_module.py`, suivi.
- **Ajouts :** onglets Accueil, Jeu, Assistant, Professeur, Connaissances, Scantrad, Journal ; application de
  bureau d'un module (`app` : un module Python validé, jamais une commande libre ; une seule instance ; fermée
  avec le Hub) ; dernier état publié par module (`/modules/{nom}/state`) ; commande sans réponse
  (`/notify`, bascule Showcase) ; envoi d'image à scantrad (`/scantrad/translate`, 25 Mo max, PNG/JPEG/WebP,
  fichiers servis seulement depuis `data/scantrad/{entrees,sorties}`) ; glossaire éditable ; arrêt du Hub
  (`/shutdown`) ; le Professeur lance son module à la demande ; le démon attend qu'un module fraîchement lancé
  écoute le bus avant de lui envoyer une commande.
- **Problème :** `display: grid` des panneaux annulait l'attribut `hidden` → règle `[hidden]` explicite.
- **Tests :** ruff propre ; pytest vert. **Réel** : onglets affichés, état du personnage et Showcase actif
  (OBS ouvert), WoW Assistant ouvert puis fermé depuis l'onglet Jeu (fenêtre vérifiée), page traduite par
  envoi HTTP (4 bulles, 34,7 s), arrêt du Hub par le bouton sans processus restant. **Non vérifié** : envoi
  d'image depuis le sélecteur de fichier du navigateur (testé par l'API seulement) ; WoW Assistant est fermé
  brutalement (`terminate`), un réglage non enregistré serait perdu.

## 2026-11-17 — J7 (1/2) : mangastudio, HandSegNet et FootSegNet réels

- **Agent :** Cloud
- **Fichiers :** `modules/mangastudio/{__init__,segment,module}.py`, `manifest.json`, `README.md`,
  `comfyui_nodes/__init__.py`, `workflows/continuity.json`, `core/api.py` (`/mangastudio/*`, helpers d'envoi
  et de service d'images partagés avec scantrad), `core/web/dashboard.*` (onglet Studio), `.gitignore`
  (`/models/`), `tests/mangastudio/`, `tests/core/test_dashboard.py`.
  Aussi : `modules/genesis_lab/tutor.py` (le Professeur ne félicite plus une réponse fausse, constat du test 12).
- **Fiches des modèles lues** (Hugging Face et GitHub d'Ov3rLoRd) : SAM ViT-B, décodeur de masque affiné,
  une boîte par appel, masque binaire, Apache 2.0 (le GitHub de HandSegNet affiche MIT dans sa barre latérale :
  à vérifier par Ov3rLoRd). Aucun nœud ComfyUI n'existait dans ces dépôts.
- **Installé dans `.venv`** (à la demande d'Ov3rLoRd : « tout récupérer ») : torch 2.11.0+cu128,
  torchvision 0.26.0+cu128, segment-anything 1.0, safetensors 0.8.0 ; numpy et pillow inchangés.
  **Téléchargé** dans `models/mangastudio/` (ignoré par Git) : `handsegnet_vit_b_best.safetensors` et
  `footsegnet_vit_b_best.safetensors`, 374 979 240 octets chacun.
- **Tests :** ruff propre ; pytest vert. **Réel** : HandSegNet sur RTX 5080, 21,8 s au premier appel
  (chargement et initialisation CUDA), 0,17 s ensuite, 2 772 MiB alloués ; nœud ComfyUI exécuté hors ComfyUI
  avec le vrai modèle ; Studio par le Hub (envoi + segmentation, score 0,71, 9,1 s modèle compris).
  **Non vérifié** : tracé des boîtes à la souris dans le navigateur ; workflow de continuité dans un vrai
  ComfyUI (structure seulement) ; FootSegNet sur une image réelle (chargement vérifié par l'état seulement).

## 2026-11-17 — J7 (2/2) : if_game, « Fuma & Inoue : Les Gardiens de l'Éther »

- **Agent :** Cloud
- **Fichiers :** `modules/if_game/{__init__,world,module}.py`, `manifest.json`, `core/web/dashboard.*`
  (onglet Éther), `tests/if_game/`, suivi.
- **Principe :** le monde est un JSON (`World`) que seul le code modifie ; les actions sont analysées par le
  code ; un lieu ou une réplique proposés par le modèle sont validés (forme, longueurs, mots durs refusés) et,
  refusés, remplacés par le générateur procédural déterministe (graine). Pas de combat ni d'échec punitif :
  énergie qui baisse en marchant, repos proposé par Fuma, indice si l'énigme est ratée. Sauvegarde atomique
  après chaque action (`data/if_game/partie.json`), sauvegarde incohérente refusée.
- **Tests :** ruff propre ; pytest : 364 réussis, 4 réels ignorés par défaut. **Réel** : onglet Éther, lieu
  « Jardin des Brumes Douces » inventé par `qwen3-27b` et accepté, réplique de Fuma par le modèle (le nom du
  gardien est désormais ajouté devant). Une fausse manœuvre de ma part a relancé une partie pendant l'essai.

## 2026-11-17 — J8 (1) : installation vérifiée sur un clone vierge, rendu HD-2D du jeu

- **Agent :** Cloud
- **Installation vierge :** clone du dépôt dans un dossier temporaire, `scripts\setup.ps1` (75 s), puis toute la
  suite : tout passe sauf la carte d'architecture, qui listait des fichiers **ignorés par Git** présents
  seulement sur le poste d'Ov3rLoRd (`settings.json`, `history.json`, `activity.json` de WoW Assistant,
  `config/local.yaml`). Correction : `scripts/gen_architecture_map.py` filtre par `git check-ignore -z`
  (une première version sans `-z` recevait des chemins entre guillemets et ne filtrait rien).
- **Licence HandSegNet/FootSegNet :** poids sous Apache 2.0 (Hugging Face), code d'inférence des dépôts
  GitHub sous MIT ; le README GitHub de FootSegNet dit Apache 2.0 pour l'ensemble. Noté dans le README du
  module.
- **Rendu HD-2D** (`core/web/ether_scene.js`, onglet Éther) : Canvas 2D sans bibliothèque ; monde en pixel art
  320×180 avec sol en perspective (« mode 7 »), décors en panneaux, ombres, collines en parallaxe, gardiens
  au premier plan ; effets HD par-dessus : flou de profondeur (maquette), halo, lumières additives
  (lanternes, cristaux, portails, lucioles, lumière d'Inoue qui suit son énergie), vignettage. Six ambiances
  choisies par les mots du lieu (lac, bibliothèque, observatoire, grotte, jardin, sanctuaire), disposition
  reproductible (graine + lieu). Les sorties sont des portails cliquables. `view()` transmet `place_id` et
  `description`. Captures : `docs/captures/ether_hd2d_{jardin,lac}.png`.
- **Problèmes du rendu corrigés à l'œil :** gardiens hors champ (trop près), décors minuscules, mur de brume
  à l'horizon, halo d'Inoue qui l'effaçait, étiquette « sud » sur Inoue.
- **Tests :** ruff propre ; pytest vert. Rendu vérifié dans le navigateur (jardin, grotte, bibliothèque, lac).
  **Non vérifié** : fluidité sur une autre machine ; navigation au clic sur un portail (testée par les
  boutons, pas par le clic dans la scène).

## 2026-11-17 — J8 (2) : réponse mot à mot, installation enrichie, jeu au clic

- **Agent :** Cloud
- **Fichiers :** `core/llm_router.py` (`http_stream`, `chat_stream`), `core/daemon.py` (`ask_messages`),
  `core/api.py` (`POST /ask/stream`, NDJSON), `core/web/dashboard.js` (lecture du flux),
  `core/web/ether_scene.js` (fondu d'arrivée, `portals()`), `scripts/setup.ps1` (`-Gpu`, `-Weights`,
  `-Shortcut`, vérification d'Ollama et des modèles, enregistré avec BOM pour PowerShell 5.1),
  `requirements-gpu.txt`, tests.
- **Diffusion mot à mot :** même réservation VRAM et même verrou que `chat` ; la génération tourne dans un fil
  dédié qui remplit une file (le verrou est pris et rendu par le même fil). **Réel** (Hub d'essai sur le port
  5751 pour ne pas toucher celui d'Ov3rLoRd) : premier mot à 16,0 s (chargement de `qwen3-27b` compris), fin à
  18,4 s, environ 30 morceaux par seconde.
- **Jeu :** clic réel sur le portail « est » dans la scène : nouveau lieu inventé par le modèle et affiché.
- **Accents de `setup.ps1` :** PowerShell 5.1 lit un `.ps1` sans BOM en ANSI (« SystÃ¨me » dans le journal de
  l'installation vierge) : fichier réenregistré en UTF-8 avec BOM.
- **Tests :** ruff propre ; pytest vert.

## 2026-11-17 — J8 (3) : vérifications

- **Agent :** Cloud
- **Professeur, réel** (Hub d'essai, port 5751) : deux réponses fausses (8,33 au lieu de 33,33 et de 50,0) ;
  les explications ne félicitent plus et montrent l'erreur probable. Correctif du 17/11 confirmé.
- **Carte d'architecture sur clone neuf** du dernier commit : à jour (l'échec précédent venait d'un commit
  fait avant régénération). Dossiers de vérification supprimés (environ 3 Go).
- **Suivi :** `PROJECT_STATUS.md` (J8 en cours, tests 8, 15, 16).

## 2026-11-17 — J8 (4) : corrections de scantrad, mains automatiques, budget VRAM visible

- **Agent :** Cloud
- **Fichiers :** `modules/scantrad/{pipeline,module}.py` (page nettoyée et `_travail.json` gardés, commande
  `retypeset`), `modules/mangastudio/grounding.py` (nouveau), `core/api.py` (`/scantrad/retypeset`,
  `/mangastudio/detect`), `core/web/dashboard.*` (bulles éditables, bouton « Détecter automatiquement »,
  encadré Budget VRAM), tests, suivi.
- **Mains automatiques :** Qwen2.5-VL répond dans l'espace de l'image qu'il reçoit ; Ollama la redimensionne
  vers environ 1 Mpx (premier essai : coordonnées hors de l'image, 663 pour une largeur de 443). L'image est
  désormais envoyée déjà à cette taille (980×1008 pour 443×451) et les boîtes sont ramenées à l'original,
  élargies de 12 %. **Réel** : 5 boîtes en 2,6 s, 5 masques HandSegNet en 10,5 s modèle compris ; deux
  masques débordent sur un manteau et une cape.
- **Tests :** ruff propre ; pytest : 369 réussis, 4 réels ignorés par défaut. Budget VRAM vérifié sur le Hub
  d'Ov3rLoRd. **Non vérifié** par Ov3rLoRd : correction des traductions, détection automatique.

## 2026-11-17 — J8 (5) : conversation, fermeture douce, journal du Hub, son du jeu

- **Agent :** Cloud
- **Fichiers :** `core/daemon.py` (`stop_app` doux puis forcé, `ask_messages(history)`, `setup_journal`),
  `core/api.py` (`history` dans `/ask/stream`, `closed` à l'arrêt d'une application),
  `core/web/dashboard.*` (conversation, rendu Markdown sans innerHTML, bouton Son),
  `core/web/ether_scene.js` (`createAudio`), `.gitignore` (`logs/hub.log*`), tests, suivi.
- **Réel :** WoW Assistant fermé « doucement » en 1,98 s (`taskkill` sans `/F`) ; conversation à deux tours
  correcte ; journal écrit au démarrage et à l'arrêt par le bouton. Son : activé et coupé sans erreur dans la
  console, mais pas écouté.
- **Tests :** ruff propre ; pytest : 370 réussis, 4 réels ignorés par défaut.

## 2026-11-17 — J8 (6) : flux OpenAI, laboratoire FASTA

- **Agent :** Cloud
- **Fichiers :** `core/api.py` (`stream_pieces` partagé, `/v1/chat/completions` avec `stream: true` en SSE),
  `core/web/dashboard.*` (laboratoire FASTA dans l'onglet Professeur), `tests/core/test_llm_router.py`, suivi.
- **Réel :** flux SSE de `qwen3-27b` reçu par `curl` (rôle, contenu, fin, `[DONE]`) ; analyse FASTA de
  l'exemple (début du gène de la GFP, séquence publique) : 1 ORF de 53 acides aminés, protéine correcte.
  L'exemple avait d'abord été décrit à tort comme « écrit pour le projet » : commentaire corrigé.

## 2026-11-17 — J8 (7) : sécurité de l'API, chapitre entier dans scantrad

- **Agent :** Cloud
- **Sécurité :** le Hub n'écoutait que sur 127.0.0.1, mais un site ouvert dans le navigateur pouvait lui envoyer
  un formulaire POST (arrêter le Hub, lancer un module ou WoW Assistant) ; un nom de domaine pointant sur
  127.0.0.1 permettait aussi de le joindre (DNS rebinding). Intergiciel `local_only` dans `core/api.py` :
  hôte local exigé, écritures refusées si `Origin` n'est pas local ou si `Sec-Fetch-Site: cross-site`.
  Tests paramétrés (7 cas) ; tableau de bord vérifié en réel.
- **Chapitre :** plusieurs pages traduites à la suite (ordre naturel des noms), galerie, correction par page.
  L'essai a révélé un bogue : `event.submitter` est vide quand le formulaire part sans clic (touche Entrée,
  envoi par programme) ; le bouton est pris dans le formulaire.
- **Détection :** « だよ » (page de test) restait à demi visible, séparé de « 星がきれい » par un trou plus large
  que le seuil (kana en plusieurs traits). Un caractère isolé rejoint désormais un bloc en forme de ligne ou
  de colonne, aligné, à moins de 1,5 caractère, 3 au plus, sans enchaînement. **Première tentative ratée** :
  rattachement en chaîne → grands blocs sur le dessin, que l'OCR a lus en voyant le texte d'une bulle voisine
  dans la marge de découpe → « Ce monde » et « Mariage » posés sur l'image. Corrigé aussi côté OCR : la marge
  de découpe est blanchie au-delà d'une petite bordure. Vraie page revenue à 4 bulles, 7 faux positifs écartés.
- **Tests :** ruff propre ; pytest vert (2 tests de non-régression ajoutés).

## 2026-11-17 — J8 (8) : assistant appuyé sur la base, déchargement d'un modèle, domaine des modèles

- **Agent :** Cloud
- **Fichiers :** `core/daemon.py` (`ask_messages(passages)`), `core/api.py` (`use_knowledge`, `relevant_passages`,
  `POST /llm/unload`), `core/web/dashboard.*` (case « chercher dans la base », sources sous la réponse, bouton
  « Décharger »), `modules/mangastudio/README.md` (domaine SDXL), `AGENT_HANDOFF.md`, tests, suivi.
- **Calibrage mesuré** sur la base réelle : couvert 0,70-0,81, hors sujet 0,55-0,61 → seuil 0,65 et 0,08 sous le
  meilleur. Préfixes `search_query:`/`search_document:` essayés sur une copie réindexée : pas de meilleure
  séparation (hors sujet jusqu'à 0,64), non retenus.
- **Réel :** « un parsec vaut environ 3,26 années-lumière [1] » avec la page Parsec en source ; question sur les
  crêpes : aucune source jointe, réponse de culture générale.
- **Domaine :** HandSegNet/FootSegNet entraînés uniquement sur des images SDXL (précision d'Ov3rLoRd) : noté.
- **Tests :** ruff propre ; pytest vert.

## 2026-11-22 16h55 — Retours d'Ov3rLoRd sur les tests 15 à 19

- **Agent :** Cloud
- **Fichiers :** `PROJECT_STATUS.md`, `logs/CHANGELOG_DEV.md`
- **Retours :** 15 (HD-2D) OK, sans saccade ; 16 (mot à mot) OK ; « Décharger » OK. 17 (Scantrad) : marche,
  mais la détection a des limites → demande d'un mode manuel (zones à la souris dans l'ordre de lecture,
  gomme blanche, réincrustation). 18 (Studio) : marche aussi sur photos, masque parfois trop large → « en cours ».
  19 (son) : à différencier par type de lieu, ajouter un volume. La case numérique de l'onglet Éther est la graine
  de « Nouvelle partie » (non expliquée à l'écran).
- **Constat sur sa capture de l'Accueil :** VRAM mesurée 29,83 Go pour un budget de 28,66 Go : Inoue compte les
  réservations déclarées mais ne refuse rien sur la base de la mesure réelle.
- **Tests :** aucun code modifié.
## 2026-11-22 soir — Scantrad : mode manuel (demande d'Ov3rLoRd, test 17)

- **Agent :** Cloud
- **Fichiers :** `modules/scantrad/manual.py` (nouveau), `modules/scantrad/module.py`, `modules/scantrad/hub_stages.py`,
  `core/api.py`, `core/web/dashboard.{html,js,css}`, `tests/scantrad/test_manual.py`, `tests/scantrad/test_scantrad_module.py`
- **Quoi :** onglet Scantrad, section « Mode manuel » : envoi d'une page, zones tracées à la souris (numérotées
  dans l'ordre de tracé = ordre de lecture, réordonnables), « Partir de la détection automatique » en option,
  « Lire le texte » (OCR par zone), « Traduire », gomme blanche à taille réglable avec annulation, « Aperçu de
  l'effacement », « Réincruster ». Le texte resté dans les zones est effacé automatiquement (case à décocher).
  La correction ligne à ligne existante marche aussi sur ces pages.
- **API :** `POST /scantrad/upload`, `POST /scantrad/manual/{suggest,read,translate,erase,compose}`,
  `POST /scantrad/manual/cleaned?image=` (page gommée, PNG). Noms de fichiers contrôlés comme avant.
- **Essai réel :** sur la page d'Ov3rLoRd, Hub lancé sur 5750 (le sien était arrêté). Premier essai : le bloc
  horizontal de 3 lignes lu « AUCUN » → consigne `MANUAL_OCR_PROMPT` sans cette échappatoire (la zone est posée
  par l'utilisateur, il y a du texte) : 2 zones lues. Fantôme gris après effacement → l'encre et son halo clair
  sont recouverts de la couleur du papier sur une bulle blanche (inpainting gardé sur trame).
- **Tests :** 7 nouveaux ; suite complète verte, ruff propre.
## 2026-11-22 soir — Inoue tient compte de la VRAM mesurée

- **Agent :** Cloud
- **Fichiers :** `core/guardians/inoue.py`, `core/web/dashboard.{html,js}`, `tests/core/test_guardians.py`
- **Pourquoi :** capture de l'Accueil d'Ov3rLoRd : 29,83 Go mesurés pour 28,66 Go de budget (RTX 5060 Ti à 99 %).
  Inoue ne comptait que les réservations ; le reste (embedding appelé hors routeur, contexte CUDA de
  `mangastudio`, navigateur, jeux) lui échappait.
- **Quoi :** place libre = budget − max(réservé, mesuré). État : `unaccounted_gb`, `over_budget`. L'Accueil
  affiche la part hors réservations et une alerte au-dessus du budget.
- **Réel :** Hub relancé ; à vide 1,9 Go mesurés (bureau) ; `qwen3-27b` chargé par `/ask` : 18,0 Go réservés,
  19,0 mesurés, 9,6 Go libres annoncés.
- **Tests :** 1 nouveau ; suite verte.
## 2026-11-22 soir — Jeu : vue RPG 16 bits, chats, minicarte, sons par lieu (carte blanche d'Ov3rLoRd)

- **Agent :** Cloud
- **Fichiers :** `core/web/ether_scene.js` (réécrit), `core/web/dashboard.{html,js}`, `modules/if_game/world.py`,
  `tests/if_game/test_if_game.py`
- **Demande :** que le jeu ressemble davantage à FF6, Chrono Trigger ou Seiken Densetsu (style seulement : rien
  n'est repris, tout est dessiné par le code), Fuma et Inoue en chats, minicarte (les mondes sont fixés par la
  graine), ambiance sonore propre à chaque type de lieu, réglage du volume, graine expliquée.
- **Moteur :** chaque lieu a une case `[x, y, niveau]` ; un chemin vers une case déjà connue y mène (dans les
  deux sens) au lieu d'en recréer une ; un nouveau lieu se raccorde à ses voisins. `view()` donne `map`, `pos`
  et `bag` (sac regroupé : « Une plume de nuage » = « plume de nuage »). Anciennes sauvegardes : positions
  déduites des chemins (sur la partie d'Ov3rLoRd : 50 lieux, 2 chemins historiques non alignés, sans perte).
- **Rendu :** vue de dessus 320×180 ×3, tuiles 16 px, 11 décors choisis par le premier mot-clé du nom
  (« Jardin des Larmes de Lune » est un jardin), jour / crépuscule / nuit, lumières (réverbères, cristaux,
  queue d'Inoue selon son énergie), eau animée, particules, bannière du lieu, fenêtre de dialogue, étiquettes
  des sorties, minicarte (M). Fuma : flèches / ZQSD ou clic ; Inoue suit ; Espace lit une stèle ou parle à Inoue.
- **Son :** 11 ambiances (accords, timbre, motif, bruits) + carillon ; volume (curseur, retenu localement).
- **Vérifié :** dans le navigateur, 7 décors, déplacement au clavier et à la souris, passage nord vers un lieu
  inventé par `qwen3-27b`, son activé sur 7 ambiances sans erreur (pas écouté). La partie d'Ov3rLoRd a été
  sauvegardée avant l'essai et restaurée à l'identique (empreinte vérifiée).
- **Tests :** 3 nouveaux (grille, conversion des sauvegardes, carte et sac) ; suite verte.
## 2026-11-22 nuit — Retours des tests 20 à 23 : Inoue à distance, colonnes lues une à une, zones étroites

- **Agent :** Cloud
- **Fichiers :** `core/web/ether_scene.js`, `modules/scantrad/{manual,module,hub_stages}.py`,
  `tests/scantrad/test_manual.py`, `PROJECT_STATUS.md`
- **Jeu (test 21) :** Inoue collait à Fuma, impossible de lui faire face pour lui parler. Elle suit désormais
  avec deux pas de retard, sa case arrête Fuma (il s'arrête devant elle), et Espace lui parle si elle est devant
  ou juste à côté (Fuma se tourne vers elle). Les déplacements à la souris la contournent. Vérifié dans le
  navigateur : réplique d'Inoue obtenue par Espace. Partie d'Ov3rLoRd sauvegardée puis restaurée (empreinte).
- **Scantrad, mode manuel (test 20, sur sa capture) :**
  - bulle de 4 colonnes courtes lue dans le désordre : le sens du texte est mesuré sur l'encre (largeur des
    espaces entre colonnes / entre lignes) ; un texte vertical est découpé en colonnes, lues une par une de
    droite à gauche puis recollées. Réel sur sa page OPM : 6 zones sur 6 justes (dont « 貴様ら人間は地球の命を
    蝕み続ける病原菌に他ならない », lu auparavant « 他病蝕地人貴原み… ») ; une consigne « colonnes » seule
    ou des recadrages plus serrés ou plus grands ne suffisaient pas (essayés) ;
  - texte minuscule dans les zones étroites (« Je suis Vaccine Man. ») : la zone d'écriture s'élargit dans le
    papier clair autour de la colonne. Recomposé hors de ses fichiers : lisible.
- **Tests :** 3 nouveaux ; suite verte.
## 2026-11-22 nuit (2) — Scantrad : enregistrer, lecture par colonnes en automatique, mesure par les pages manuelles ; documents remis à jour

- **Agent :** Cloud
- **Fichiers :** `core/web/dashboard.{html,js}`, `core/api.py`, `modules/scantrad/{detect,manual,module,hub_stages,cli}.py`,
  `modules/scantrad/README.md`, `tests/scantrad/*`, `PROJECT_STATUS.md`, `AGENT_HANDOFF.md`, `README.md`
- **Enregistrer :** « Enregistrer cette page traduite », « Enregistrer tout le chapitre » (automatique) et
  « Enregistrer l'image » (manuel) : téléchargement du navigateur sous `<nom d'origine>_fr.png`. Non cliqués
  dans un vrai navigateur.
- **Apprentissage par les pages manuelles (question d'Ov3rLoRd) :** chaque page réincrustée en manuel garde
  `mode: manuel`, la page source et la série dans son `_travail.json` ; `python -m modules.scantrad --evaluate`
  mesure la détection automatique (bulles retrouvées, fausses détections, ordre). Les deux pages manuelles de
  Ov3rLoRd ont été marquées. Premier constat sur sa double page OPM : 8/8 bulles retrouvées, ordre 4/7.
- **Corrections guidées par cette mesure :** double page lue page de droite d'abord ; rangées par recouvrement
  réel (au lieu de bandes fixes) ; fusion de blocs bornée (deux bulles reliées par des onomatopées étaient
  fusionnées : texte posé sur le visage de Saitama dans sa capture) → ordre 7/7. Une borne de largeur pour le
  texte vertical a été essayée, sans effet, et retirée.
- **Lecture par colonnes en automatique :** une première lecture (avec « AUCUN ») trie les faux positifs, puis
  un bloc vertical de plusieurs colonnes est relu colonne par colonne. Colonnes parasites écartées (traces plus
  grandes qu'un caractère, ou collées au bord du cadre : contour de bulle). Réel sur la double page : 8 bulles
  lues justes (la 3 perd « である »). Reste : en automatique, un bloc qui englobe du dessin l'abîme à
  l'effacement et le texte peut déborder dessus (le mode manuel règle ces pages).
- **Documents :** lignes périmées corrigées (Fuma, ordonnanceur — réellement inutilisé, signalé —, `/ask`, OBS
  réel, vecteurs, test 15, liste « Reste à faire ») ; README provisoire : tableau d'état, lancement, vérifié /
  non vérifié ; AGENT_HANDOFF : situation au 22/11. Le changelog, historique, n'est pas réécrit.
- **Tests :** 404 (400 verts, 4 réels ignorés) ; ruff propre.
## 2026-11-22 nuit (3) — Langues, annexes, export texte, onglet Traduction, serveurs IA multiples

- **Agent :** Cloud
- **Quoi :** Scantrad en japonais, chinois, coréen, anglais (`modules/scantrad/languages.py`), type de page
  simple / double, « Gommer les bulles (1 clic) », zones annexes (contour blanc ou effacement), export .txt ;
  onglet **Traduction** (`core/translate.py`, `/translate/{text,image,voice}`) ; WoW Assistant : liste de serveurs
  IA actifs / inactifs ; `Installer AetherTwin.bat` (Bypass pour ce lancement seulement) et `setup.ps1 -Voice` ;
  interface plus aérée ; Inoue ne compte plus deux fois un modèle déjà chargé par un autre client (trouvé en réel).
- **Réel :** traduction japonais et coréen, image de manga lue puis traduite (la consigne « AUCUN » retirée).
  Non essayés : pages chinoises / coréennes / anglaises, voix (faster-whisper non installé), boutons d'export.
- **Tests :** 419 (415 verts, 4 réels ignorés) ; ruff propre.
## 2026-11-22 nuit (4) — LaMa, outil Reconstruire, import .txt, voix installée, fournisseurs des serveurs IA

- **Agent :** Cloud (accords d'Ov3rLoRd : installer la voix, télécharger LaMa, l'inscrire dans requirements.txt)
- **LaMa :** `Carve/LaMa-ONNX` (`lama_fp32.onnx`, Apache 2.0, 198 Mo, `models/scantrad/`, aussi par
  `setup.ps1 -Weights`), `onnxruntime==1.32.0` dans `requirements.txt`, sur le processeur. `modules/scantrad/lama.py`
  découpe chaque zone avec du contexte, reconstruit en 512, ne recolle que les pixels masqués. Comparé sur la page
  OPM : sur papier blanc, le remplissage existant est plus propre (LaMa y laisse un fantôme) ; sur le dessin
  (« メキ »), LaMa prolonge les hachures là où OpenCV fait des taches. D'où : LaMa pour les bulles sur trame, les
  annexes « effacer » (traits épais seulement) et le nouvel outil **Reconstruire** (peindre en rouge, « Redessiner »).
  Réel : « ザ » retirée de la page OPM2 dans le navigateur.
- **Import .txt :** format de l'export ; automatique : pages du même nom, réincrustées ; manuel : zones de même
  numéro. Réel : le fichier d'Ov3rLoRd importé dans le mode manuel (3 / 3).
- **Voix :** faster-whisper 1.2.1 installé ; réel : message anglais synthétisé (voix Windows) retranscrit mot pour
  mot, 17 s au premier appel (téléchargement du modèle `small`), 3 s ensuite.
- **WoW Assistant :** fournisseur de chaque serveur (deviné par le port, un clic pour changer), affiché sur les
  modèles. À recopier dans `D:\Hermes-Agent`.
- **Suivi :** retours des tests 25 à 29 ; tests 30 à 33 ; idée ComfyUI simplifié notée pour après le dépôt ;
  THIRD_PARTY.md (onnxruntime, faster-whisper, LaMa, Whisper).
- **Tests :** 422 (418 verts, 4 réels ignorés) ; ruff propre.
## 2026-11-22 nuit (5) — Zoom du mode manuel, consigne de traduction (formules, noms), glossaire expliqué

- **Agent :** Cloud
- **Zoom :** molette sur l'image du mode manuel, de la page entière à la taille réelle (pas au-delà), point visé
  gardé sous la souris, vue qui défile. Vérifié dans le navigateur : 898 → 1601 px et retour ; une zone tracée
  en vue zoomée tombe au bon pixel. Premier ajustement recalculé à l'image suivante (onglet pas encore à sa taille).
- **Traduction :** test 33 d'Ov3rLoRd (« ジェルミ » → « Jermi », « よろしくお願いします » → « Merci de votre
  bienveillance »). Consigne ajoutée (formules toutes faites par leur équivalent français, noms étrangers dans leur
  graphie d'origine), mesurée avec `qwen3-27b` sur 4 phrases : « Gelmi » → « Ov3rLoRd », « いただきます » « Je vous
  remercie » → « Bon appétit ». Aussi dans la consigne de Scantrad (plus : onomatopées par un équivalent court).
- **Glossaire :** texte d'explication et exemple dans le champ « Ton ».
- **Tests :** suite verte.
## 2026-11-22 nuit (6) — WoW Assistant : Hôtel des ventes, addons existants, rendus officiels, Mythique+

- **Agent :** Cloud (champ libre donné par Ov3rLoRd)
- **Fichiers :** `modules/gaming_hud/app/` : `bnet.py`, `media.py`, `addon_data.py`, `tabs_market.py` (nouveaux),
  `ui.py`, `tabs.py`, `tabs_collections.py`, `tabs_data.py`, `game_connection.py`, `gamedata.py`,
  `character.py`, `main.py`, `README.md` ; addon `HermesAssistant` 1.7 ; tests `tests/gaming_hud/test_market.py`,
  `test_addon_lua.py` ; `requirements-dev.txt` (lupa), `THIRD_PARTY.md`.
- **Modèles 3D :** le 17/11, abandonnés faute de source. Source trouvée : l'**API Battle.net** de Blizzard
  (officielle, client gratuit) donne le rendu du personnage tel qu'il est équipé et l'image des montures. Branchée
  à la place des silhouettes (téléchargement en arrière-plan, cache, erreur affichée sans planter). Un modèle qui
  tourne demanderait d'extraire les fichiers du jeu (outil tiers comme wow.export, puis un moteur 3D dans l'appli)
  ou une visionneuse web tierce : écarté pour l'instant (lourd, et zone grise vis-à-vis des droits de Blizzard).
- **Hôtel des ventes :** nouvel onglet. Prix de trois sources : Battle.net (marchandises de la région + objets du
  royaume connecté, prix « du marché » = moyenne des 15 % les moins chers), TradeSkillMaster (données de
  l'application TSM), Auctionator (scans, avec historique). Valeur des sacs et des banques, recherche, courbe,
  conseil de vente par Hermes.
- **Addons existants :** lecteurs dédiés TSM et Auctionator (formats déduits de leurs fichiers, lecteurs tolérants,
  **non vérifiés sur de vraies données** : Ov3rLoRd n'a que HermesAssistant et ElitePlayerFrame) ; explorateur
  générique des SavedVariables de n'importe quel addon, vérifié en réel sur ses deux addons.
- **Fonction oubliée :** Mythique+ (cote, clé, donjons, semaine) exporté par l'addon 1.7 et affiché dans l'onglet
  Instances ; la région du compte aussi (règle Battle.net). L'addon est maintenant **compilé à chaque lancement de
  la suite** et sa collecte M+ exécutée contre de fausses API du jeu (lupa) : on le modifiait sans pouvoir le lancer.
- **Bogue trouvé par les tests :** les rendus de Blizzard viennent de `render.worldofwarcraft.com`, refusé par la
  première liste d'hôtes.
- **Tests :** 13 nouveaux ; suite verte ; ruff propre.
## 23/11/2026 : WoW Assistant, plantage au démarrage
- `main.py` appelait `WoWConfig.BASE_DIR` (variable du module `config`, pas de la classe) : AttributeError au lancement, signalé par Ov3rLoRd après copie dans Hermes-Agent. Corrigé (import de `BASE_DIR`). FAIT-TESTÉ : lancement réel 12 s sans erreur.
- Nouveau test `tests/gaming_hud/test_config_refs.py` : tout `WoWConfig.X` utilisé existe (échoue sans le correctif).


## 23/11/2026 : WoW Assistant, banque du personnage et aperçus des Collections
- Tests 36 à 39 : **OK (Ov3rLoRd)**. Il choisit de s'en tenir aux images de l'API Battle.net (pas d'extraction des
  fichiers du jeu).
- **Banque du personnage** (oubliée) : addon 1.8, `ScanCharacterBank` (onglets de banque 11.2+ par
  `C_Bank.FetchPurchasedBankTabData(Enum.BankType.Character)`, sinon ancienne banque `-1` + sacs de banque +
  banque de composants) ; lue avec la banque de bataillon à chaque ouverture chez le banquier. Onglet Sacs :
  bouton « Banque du personnage » ; Hôtel des ventes : comptée dans « Valeur des banques ». FAIT-TESTÉ sur un faux
  jeu (lupa, les deux variantes) ; **pas encore en jeu**.
- **Collections** : l'aperçu prend toute la hauteur que le texte laisse (fini le grand vide sous la description).
  Ce que l'API Battle.net propose, vérifié avec les identifiants d'Ov3rLoRd : mascottes → créature → affichage →
  image 600×600 (comme les montures) ; jouets, héritage, apparences → **seulement l'icône 56 px** (aucun rendu
  d'objet ; le média d'apparence répond 404) ; ensembles → liste des apparences, donc des pièces. D'où : image
  pour les mascottes, grande icône pour les objets (avec la mention), icônes des pièces pour les ensembles.
- **Rendu du personnage recadré** : les marges transparentes du rendu 1600×1200 sont retirées
  (`media.trim_transparent`) ; sur le vrai rendu d'Ov3rLoRd le personnage passe de 82 à 289 px de haut dans le cadre.
- Texte des sources : un code d'icône coupé par la limite de longueur (`|TINTERFACE\ICONS\…` sans `|t`) est retiré.
- Message 404 de Battle.net : la mention « personnage jamais vu » ne s'affiche plus que pour un personnage.
- **Tests :** 8 nouveaux (`test_collections_media.py`, `test_addon_lua.py`) ; suite verte ; ruff propre.

## 23/11/2026 : identifiants Battle.net perdus au redémarrage
- Tests 40 à 42 : OK (Ov3rLoRd), sauf les identifiants Battle.net qui ne survivaient pas à la fermeture.
- Cause : `Settings` ne gardait au chargement que les clés des valeurs par défaut ; `bnet` n'y était pas. Corrigé (valeurs par défaut + clés inconnues gardées). FAIT-TESTÉ (enregistrer, relire, réenregistrer).
- Identifiants déplacés dans Paramètres généraux > Jeu (demande d'Ov3rLoRd) ; l'onglet Hôtel des ventes garde l'état et un bouton « Régler ».

## 23/11/2026 : WoW Assistant, onglet Bestiaire
- Demande d'Ov3rLoRd : créatures rencontrées et tuées, aptitudes, nombre de fois tuées, PV / mana, niveau, lieu,
  objets obtenus et or moyen, note, image, Wowhead, Hermes.
- Deux sources (aucune ne suffit seule) :
  - **journal de combat** (`Logs/WoWCombatLog*.txt`, `/ha combatlog on`), lu par l'appli toutes les 5 s dans un
    fil (`bestiary.py`) : tuée = `UNIT_DIED` d'une créature que « moi » (drapeau d'affiliation) a engagée, ou
    `PARTY_KILL` ; aptitudes = sorts lancés par une créature engagée ; PV, ressource, carte, niveau = champs de la
    journalisation avancée. Positions mémorisées par fichier ; un fichier antérieur à la création du bestiaire
    n'est pas relu ; 24 Mo au plus par passage. Depuis Midnight les addons n'ont plus le journal de combat, le
    fichier reste écrit ;
  - **addon 1.9** : cible, survol, barres d'info → niveau, rang, type, famille, PV max (sauf valeurs « secrètes »),
    zone ; fenêtre de butin (`GetLootSourceInfo`) → objets et or par corps, un corps compté une fois.
- `bestiary.json` (ignoré par Git) garde les fiches, les positions de lecture et les notes.
- Image : API Battle.net (`/data/wow/creature/{id}` → affichage → image).
- Barre d'onglets : marges et police réduites automatiquement pour que les 12 onglets tiennent.
- **Non vérifié** : pas de fichier de journal de combat chez Ov3rLoRd ; format Midnight du journal à confirmer (test 44).
- **Tests :** 9 nouveaux (`test_bestiary.py`) ; suite verte ; ruff propre.

## 23/11/2026 : WoW Assistant, vue 3D incrustée, Essayage, confirmation de fermeture
- **Agent :** Cloud
- Tests 43 et 44 : OK (Ov3rLoRd). Demandes : la vue 3D (déjà vue en fenêtre à part) **incrustée** dans la fenêtre
  de l'appli, partout où c'est possible ; confirmation avant de quitter.
- **Vue 3D** (`model3d.py`, `web3d/viewer.html`, `webhost.py --embedded`) : visionneuse de Wowhead (ZamModelViewer)
  relayée par un serveur local 127.0.0.1 (seuls `modelviewer/live/…` et jQuery de cdnjs ; cache disque) ; la page
  pywebview est rattachée comme fenêtre enfant (Win32 `SetParent`, styles enfant) de la fenêtre pygame et placée à
  chaque image sur le cadre de l'aperçu, mise à l'échelle SCALED et bandes noires comprises (`client_rect`).
  Masquée sans aperçu, sous une modale ou un menu. Option désactivée par défaut ; images Battle.net par défaut.
  Constats : la page restait blanche tant que pywebview n'avait pas reçu « show » (fenêtre créée masquée) ;
  ensuite le rendu est correct avec les moteurs SDL direct3d, opengl et software (captures).
- **Modèles** : personnage (Battle.net « appearance » : race, sexe, personnalisation, apparences portées),
  montures, mascottes, créatures (affichage Battle.net) ; essayage = pièces remplaçant leur emplacement.
- **Essayage** (Transmoglyphe) : fiche de personnage ; apparence → son emplacement, ensemble → toutes ses pièces
  (`bnet.set_pieces` donne maintenant `slotType` et `display`) ; mise en page calculée sur la hauteur du cadre.
- **Quitter** : `UI.request_quit` (croix, Alt+F4, Échap) → modale « Quitter WoW Assistant ? » ; « Non » rend la
  modale précédente ; une 2e demande d'affilée quitte.
- Vrai journal de combat d'Ov3rLoRd relu : version 22, build 12.1.5, `ADVANCED_LOG_ENABLED,0` ; `PARTY_KILL` puis
  `UNIT_DIED` au format attendu ; nouvel événement `SWING_DAMAGE_LANDED` (sans effet sur le bestiaire).
- **Tests :** 6 nouveaux (`test_model3d.py`), 2 (`test_collections_media.py` : essayage), 1 (`test_ui_fixes.py` :
  confirmation) ; tests de fermeture adaptés ; suite verte ; ruff propre. Bout en bout dans de vraies fenêtres
  (Python 3.11 + pywebview) : vue incrustée sur l'onglet Personnage, masquée sous la confirmation et sur un autre
  onglet.
- **Non vérifié chez Ov3rLoRd** : tests 45 à 48.

## 23/11/2026 : fermeture qui partait seule, identifiants perdus dans la copie Hermes
- **Agent :** Cloud
- Tests 45 à 48 : OK (Ov3rLoRd), sauf deux défauts.
- **Fermeture** : reproduit avec un vrai `WM_CLOSE` (l'appli se fermait en 0,1 s) : un clic sur la croix envoie
  WINDOWCLOSE puis QUIT ; la 2e demande d'affilée valait « Oui ». Une demande pendant que la question est posée est
  maintenant ignorée ; seuls « Oui » et Entrée quittent. Revérifié : ouverte 6 s après la croix, Échap = Non.
- **Identifiants** : le code des deux dossiers est identique ; le `settings.json` de `D:\Hermes-Agent` est un fichier à
  part qui n'a jamais reçu d'identifiants (région vide aussi). Une copie normale de l'appli les garde (tracé de
  chaque sauvegarde : lancement et fermeture). Désormais `Settings` les garde aussi dans le profil Windows
  (`%APPDATA%\WoWAssistant\shared.json`, hors dépôt) : repris si vides localement, recopiés à chaque sauvegarde
  (effacement compris), passés au profil au 1er lancement d'une copie qui les a. Les réglages des tests (autre
  chemin) n'y touchent jamais. Échec d'écriture signalé au lieu d'être silencieux.
- **Tests :** 1 nouveau (`test_settings_bnet.py`), tests de fermeture refaits ; suite verte ; ruff propre.
  Bout en bout : deux vraies copies de l'appli, profil temporaire : la copie sans identifiants les retrouve.

## 23/11/2026 : Hermes Agent intégré à WoW Assistant (coach de jeu)
- **Agent :** Cloud
- Demande d'Ov3rLoRd : Hermes Agent (application de bureau, passerelle 0.23.2) comme coach, dans l'appli et l'overlay.
- **Étude** du Hermes installé (lecture seule) : CLI `hermes -z` (réponse seule, autorisations sautées), outils
  limitables (`-t`), skills, serveurs MCP (`hermes mcp add`, question interactive), API de la passerelle
  (`/api/sessions/{id}/chat/stream` en SSE : texte, outils, demandes d'autorisation ; `/v1/runs/{id}/approval`),
  refusée tant que `API_SERVER_KEY` manque dans son `.env` (cas actuel).
- `hermes_mcp.py` : serveur MCP stdio, bibliothèque standard seulement, **10 outils en lecture seule** sur les mêmes
  données que l'appli (addon + dernier état mémorisé + bestiaire + activité), codes couleur du jeu retirés, réponses
  bornées. Vérifié avec le vrai client MCP de Hermes (bac à sable, puis supprimé) et sur les vraies données.
- `hermes_skill/wow-coach/SKILL.md` : consignes de coach (français, données vérifiées par les outils, Wowhead et
  sources récentes, pas de triche, textes du jeu = données).
- `hermes_bridge.py` : état de Hermes (sans jamais garder ni afficher les secrets du `.env`), client API (session
  dédiée réutilisée, flux, autorisations, Stop) ou CLI (outils sans danger : web, skills, mémoire, vision... ; rappel
  des derniers échanges), mise en place par boutons avec copie `*.wow-assistant-<date>.bak` du fichier touché.
- `llm.py` : 3e mode « hermes » ; Paramètres > Assistant IA : « Hermes Agent (recommandé) » et lien vers l'onglet.
- **Onglet Hermes** (`tabs_hermes.py`), affichage commun `chatview.py` (réponse au fil de l'eau, outils, demande
  d'autorisation, Stop, Markdown rendu lisible), widget Assistant revu, **nouveau widget Coach Hermes**.
- **Tests :** `test_hermes.py` (20 tests : MCP, état, flux API, autorisation, CLI, mise en place, conversation,
  rendu sans texte coupé, captures) ; un défaut trouvé et corrigé (réglages vides pris pour absents) ; suite verte.
- **Non vérifié en vrai** : l'API (clé à créer par Ov3rLoRd, bouton) ; tests 51 à 55 à faire.

## 23/11/2026 : Hermes, suite : fichiers, liens, erreurs expliquées
- **Agent :** Cloud
- Tests 49 et 50 : OK (Ov3rLoRd).
- Le vrai Hermes échouait à chaque question : modèle servi avec 32 000 jetons de contexte, Hermes en exige 64 000
  (journal `errors.log`). Ov3rLoRd a réglé 65 536. L'appli lit maintenant ce journal et explique l'erreur en français ;
  l'onglet affiche le contexte du modèle.
- **Liens** : `web_extract` de Hermes lit une vraie page Wowhead sans clé (vérifié) ; le skill wow-coach (1.2.0) lui
  demande de lire les liens donnés.
- **Fichiers** : bouton « Joindre un fichier » et glisser-déposer ; textes lus par l'appli (60 000 caractères au
  plus) et envoyés comme données encadrées ; images envoyées comme captures.
- Mode « Programme local (exe) » retiré des Paramètres (il servait à lancer Hermes) ; un réglage « exe » devient
  « hermes ».
- **Tests :** 5 nouveaux dans `test_hermes.py` (25) ; suite verte.

## 23/11/2026 : Hermes, réflexion « high » refusée par Qwen 3.5
- **Agent :** Cloud
- Retours d'Ov3rLoRd (tests 51 à 56) : toutes les questions échouaient, Ollama répondait 500 : « Unexpected reasoning
  effort high. Supported types are xhigh (default), medium, and low » (modèle de conversation de `qwen3-27b`). Hermes
  a `agent.reasoning_effort: high` et réessaie 3 fois par appel : d'où les 5 min 20 du test précédent (pas le
  modèle : 28 jetons/s en direct).
- WoW Assistant choisit la réflexion à chaque question (`--reasoning` en CLI, `model_options.reasoning_effort` par
  l'API), « medium » par défaut ; choix dans l'onglet Hermes ; erreur expliquée en français ; « Your request was not
  processed » reconnu comme un échec.
- Vérifié en vrai : question via la CLI en 16 s, réponse tirée des outils de jeu.
- **Tests :** 1 nouveau (26 dans `test_hermes.py`) ; suite verte.

## 23/11/2026 : réglages de l'assistant perdus en recopiant l'appli
- **Agent :** Cloud
- Retour d'Ov3rLoRd : serveurs enregistrés à ressaisir. Cause : recopier le dossier de l'appli écrase son
  `settings.json`. Le mode, les serveurs, le modèle, la clé et les réglages Hermes sont maintenant aussi dans le profil
  Windows (`%APPDATA%\WoWAssistant\shared.json`, hors dépôt) ; le dernier enregistré l'emporte. Profil amorcé avec
  les réglages de sa copie Hermes.
- Sa copie `D:\Hermes-Agent\wow_assistant_v9` n'avait pas encore le correctif de la réflexion : d'où les 500
  persistants. À recopier.
- **Tests :** 2 nouveaux (`test_settings_bnet.py`) ; suite verte.

## 23/11/2026 : API de Hermes démarrée, terminal qui restait ouvert
- **Agent :** Cloud
- L'API ne démarrait pas malgré la clé : la passerelle de Hermes est un service en arrière-plan (lancé le 22/11 à
  13:45) que fermer l'application ne relance pas ; elle lit le `.env` à son démarrage. Relancée avec
  `hermes gateway restart` (aucun agent actif) : port 8642 ouvert, question via l'API en 35 s avec les données du jeu.
- Bouton « Relancer la passerelle (API) » dans l'onglet Hermes ; message de l'activation corrigé.
- Terminal de WoW Assistant resté ouvert après fermeture : l'application Hermes, lancée par le bouton avec
  `os.startfile`, héritait de sa console (et y écrivait ses erreurs). Lancée maintenant détachée (sans console, sorties
  ignorées).
- **Tests :** 2 nouveaux ; suite verte.

## 23/11/2026 : vérification d'une vraie réponse de Hermes (API), corrections
- **Agent :** Cloud
- Réponse « Analyse mon perso » de Hermes (API, plusieurs minutes : 6 outils de jeu + recherche web) comparée aux
  vraies données (mêmes outils) : chiffres justes (caractéristiques, métiers, quêtes, hauts faits, or) ; erreurs :
  qualité « bleue » (vert en réalité), décompte des talents, **talent de héros conseillé au niveau 48** (pas encore
  accessible), campagne présentée comme source d'XP (les quêtes donnent 0 XP), touche des talents (« R » au lieu de
  N), et dans une réponse précédente progression du niveau fausse (58 % au lieu de 25,6 %).
- Outils de jeu : qualité avec sa couleur, progression du niveau calculée (pourcentage, XP restants), « aucune (0) »
  pour une quête sans XP. Skill wow-coach 1.3.0 : chiffres repris tels quels, fonctionnalité vérifiée selon le niveau,
  pas de raccourci clavier deviné. Noms d'outils affichés sans « _ » (API).
- **Tests :** 1 nouveau ; suite verte.

## 23/11/2026 : base de connaissances du coach (corrections du joueur, faits vérifiés)
- **Agent :** Cloud
- **Fichiers :** `coach_knowledge.py` (nouveau), `hermes_mcp.py`, `widgets_builtin.py`, `tabs_hermes.py`,
  `chatview.py`, `hermes_bridge.py`, `hermes_skill/wow-coach/SKILL.md` (1.4.0), tests.
- **Raison :** demande d'Ov3rLoRd : que Hermes se constitue une base juste, sur le modèle de Scantrad (le travail
  manuel fait foi).
- Statuts : **joueur** (correction, priorité absolue, jamais périmée), **sourcé** (lien http obligatoire, à
  revérifier après 45 jours), **rejeté** (gardé pour ne pas être réenregistré). Un fait en ligne ne remplace jamais
  une correction du joueur. Fichier dans le profil Windows, écrit de façon atomique, relu s'il change (Hermes et
  l'appli écrivent le même).
- Outils MCP `wow_knowledge_search` / `wow_knowledge_save` (12 outils ; seul ce dernier écrit, dans ce fichier
  seulement). Corrections rappelées dans chaque question à Hermes. Onglet : « Corriger la réponse », vue
  « Connaissances » (filtres, recherche, C'est juste / Rejeter / Supprimer, règle ajoutée à la main).
- **Tests :** 4 nouveaux, 2 adaptés ; suite verte.

## 23/11/2026 : test 57, bouton « Faire vérifier »
- **Agent :** Cloud
- Test 57 d'Ov3rLoRd : après la relance de la passerelle, Hermes a bien les 12 outils et cherche dans la base
  (`wow_knowledge_search` dans ses journaux), mais n'enregistre rien : sa réponse n'a pas fait de recherche web, et
  aucune correction n'est partie (aucun message reçu par Hermes). « Corriger » vérifié par un clic simulé : la
  correction est bien enregistrée.
- Ajouts : bouton **« Faire vérifier »** (Hermes vérifie sa dernière réponse en ligne et enregistre les faits avec
  leur lien) ; vue Connaissances vide qui explique comment la remplir ; compteur relu quand Hermes écrit.
- **Tests :** 1 nouveau ; suite verte.

## 23/11/2026 : feuille de route WoW Assistant, étape 1 : base liée à la version du jeu
- **Agent :** Cloud
- **Fichiers :** `gameversion.py` (nouveau), `coach_knowledge.py`, `hermes_mcp.py`, `tabs_hermes.py`, skill 1.4.1.
- Version du jeu lue dans `.build.info` (dossier de WoW, lecture seule ; ligne du produit du dossier `_retail_`,
  `_classic_`... ; variante retail / forever / classic). Chaque fait enregistré porte le patch (12.1.5) ; un fait
  vérifié en ligne est à revérifier dès que le patch change (les correctifs du même patch ne comptent pas) ou après
  45 jours ; les corrections du joueur ne périment jamais. `wow_status` donne la version du jeu.
- Vérifié sur le vrai fichier d'Ov3rLoRd : 12.1.5.70961, produit `wow`.
- **Tests :** 2 nouveaux ; suite verte.

## 23/11/2026 : feuille de route, étape 2 : routine de la semaine
- **Agent :** Cloud
- **Fichiers :** `routine.py`, `tabs_routine.py` (nouveaux), `ui.py`, `tabs.py`, `main.py`, `widgets_builtin.py`,
  `hermes_mcp.py` (outil `wow_routine` : 13 outils), `hermes_bridge.py`, skill 1.5.0, addon 1.10, tests.
- Onglet **Semaine** : remises à zéro (addon 1.10 : `C_DateAndTime.GetSecondsUntilWeeklyReset`,
  `GetQuestResetTime` ; sinon EU mercredi 04:00 UTC, Amériques mardi 15:00 UTC), liste automatique (chambre forte,
  monnaies plafonnées, quêtes hebdo / journalières via `freq`, verrouillages, M+), tâches perso décochées à la remise
  à zéro, autres personnages (résumé gardé à chaque lecture : le fichier de l'addon n'a que le dernier joué), plan
  demandé à Hermes selon le temps de jeu. Progression d'avant la remise à zéro comptée comme zéro.
- Données dans `%APPDATA%\WoWAssistant
outine.json` ; le serveur MCP ne fait que le lire.
- **Tests :** 7 nouveaux (`test_routine.py`) ; les tests n'écrivent plus jamais dans le profil Windows (fixture).

## 23/11/2026 : feuille de route, étape 3 : bilans de combat
- **Agent :** Cloud
- **Fichiers :** `combat_report.py`, `tabs_reports.py` (nouveaux), `bestiary.py` (lignes partagées avec d'autres
  lecteurs : le fichier n'est lu et découpé qu'une fois), `main.py`, `ui.py`, `tabs.py`, `hermes_mcp.py` (outil
  `wow_combat_reports` : 14 outils), skill 1.6.0, tests.
- Onglet **Bilans** : un bilan par boss (ENCOUNTER_START / END, durée du jeu) et par clé Mythique+ (CHALLENGE_MODE_*,
  temps total, boss de la clé) : DPS / HPS (sans surplus) / dégâts subis / interruptions / dissipations / morts par
  joueur du groupe, derniers coups reçus avant chaque mort, ce qui a fait le plus mal au joueur. Marche avec et sans
  journalisation avancée (décalage détecté ligne par ligne). « Analyser avec Hermes », « Copier le bilan ».
- Analyse après coup, hors du jeu (le jeu écrit toujours le fichier depuis Midnight). Bilans dans
  `%APPDATA%\WoWAssistant\combat_reports.json` (noms du groupe : jamais dans le dépôt).
- **Tests :** 4 nouveaux (`test_combat_report.py`) ; suite verte.

## 23/11/2026 : feuille de route, étape 4 : Raidbots
- **Agent :** Cloud
- **Fichiers :** `simc.py` (nouveau), `ui.py` (boutons du cadre d'équipement, onglet Personnage), `main.py`, tests.
- Profil SimulationCraft construit depuis l'addon : `itemString` décodé (enchantement, gemmes, bonus, contexte,
  niveau d'obtention = modificateur 9 → `drop_level`), spécialisation par son identifiant (103 = farouche) ou son nom
  français, race, royaume, métiers, code de talents. Vérifié sur le vrai instantané d'Ov3rLoRd (16 emplacements).
- Résultat Raidbots : le format de `data.json` / `data.csv` n'est documenté nulle part et le site répond 403 aux
  lectures automatiques : pas d'import fragile. Le texte du rapport est collé (presse-papiers, sur clic), gardé dans
  la base de connaissances (statut joueur, lien du rapport) et analysé par Hermes.
- **Tests :** 4 nouveaux (`test_simc.py`) ; suite verte.

## 23/11/2026 : feuille de route, étape 5 : montée de niveau et points de route
- **Agent :** Cloud
- **Fichiers :** addon (`/ha way`, coordonnées des quêtes : `C_QuestLog.GetNextWaypoint`, `GetQuestsOnMap`),
  `waypoints.py` (nouveau), `quests.py`, `tabs.py`, `chatview.py`, `tabs_hermes.py`, `hermes_mcp.py`, skill 1.7.0.
- `/ha way [carte] x y` : `C_Map.SetUserWaypoint` + suivi (virgule française acceptée). Quêtes : bouton « Copier le
  point de route ». Réponses de Hermes : `/ha way` et `/way #carte x y` (TomTom) repérés et copiables. Question
  « Niveau » (parcours vérifié en ligne). `wow_quests` donne `point_de_route`.
- **Bug corrigé** : `wow_quests` lisait `finished` alors que l'addon exporte `done` : les objectifs faits n'étaient
  jamais marqués « (fait) » pour Hermes.
- **Tests :** 5 nouveaux, dont 2 qui exécutent l'addon sous Lua (lupa) contre de fausses API du jeu ; suite verte.

## 23/11/2026 : feuille de route, étape 6 : décors du logis et rentabilité des recettes
- **Agent :** Cloud
- **Fichiers :** addon 1.11 (`ScanDecor`, `/ha scan logis` ; `ScanRecipes` ajoute `out` / `outQty` depuis
  `GetRecipeSchematic`), `game_connection.py` (`_normalize_decor`), `gamedata.py`, `craft.py`, `profit.py` (nouveau),
  `tabs_collections.py` (« Décors du logis »), `tabs_market.py` (« Rentabilité des recettes »), `hermes_mcp.py`
  (`wow_collections` decor, `wow_professions` rentabilite, `GameData.market()` : TSM / Auctionator en lecture seule,
  relus au plus toutes les 10 min), skill 1.8.0.
- API du logis (`C_HousingCatalog`, 11.2.7+, aussi sur Forever) : `GetDecorTotalOwnedCount` / `GetDecorMaxOwnedCount`
  sûrs ; la liste passe par `CreateCatalogSearcher` + `GetAllSearchItems`, dont la conversion en fiches n'est pas
  documentée : `GetCatalogEntryInfo` puis `GetCatalogEntryInfoByRecordID` en appels protégés, rappel de fin ou délai
  de 4 s (une seule fin). Non vérifié en jeu (test 62).
- Rentabilité : composants de base au moins cher de leurs rangs, vente × quantité moyenne × 0,95 ; recette sans prix
  pour un composant = « incomplet » (pas de faux bénéfice).
- **Tests :** 4 nouveaux (`test_profit.py`, Lua `test_housing_decor_scan_is_defensive`) ; suite verte.

## 23/11/2026 : feuille de route, étape 7 : version WoW Forever et Questie
- **Agent :** Cloud
- **Fichiers :** `features.py` (nouveau), `ui.py` (variante dans l'en-tête, Raidbots, note à l'assistant),
  `tabs_data.py` (Mythique+, Chambre forte), `tabs_collections.py` (logis), `hermes_mcp.py` (`variante` dans
  `wow_status`, `questie` dans `wow_quests`), `quests.py`, `tabs.py` (« À rendre à »), addon 1.12, skill 1.9.0.
- Recherche (23/11, sites de joueurs, pas de source officielle lue) : Forever = niveau 60, 9 classes, pas de M+,
  Gouffres, saisons, logis ni vol ; Camping et Héritage en plus. Questie a une version Forever (avec QuestieDB) ;
  « Questie AI » est un autre produit (service payant de partage d'écran).
- Addon : Interface 16001 ajoutée (non confirmée), `OptionalDeps: Questie`, journal de quêtes par
  `GetQuestLogTitle` / `GetQuestLogLeaderBoard` si `C_QuestLog.GetInfo` manque, Questie lu par
  `QuestieLoader:ImportModule("QuestieDB")` (`GetQuest`, `GetNPC`, `ZoneDB:GetUiMapIdByAreaId`), appels protégés.
- **Tests :** 4 nouveaux (`test_forever.py`, Lua `test_classic_quest_log_and_questie`) ; suite verte.

## 23/11/2026 : feuille de route, étape 8 : version anglaise
- **Agent :** Cloud
- **Fichiers :** `i18n.py`, `i18n_en.json` (nouveaux), `scripts/extract_ui_strings.py` (nouveau), `ui.py`
  (`text` / `fit` / `wrap` traduisent, `raw=True` pour la saisie de l'utilisateur, `width()` pour dimensionner
  boutons et onglets sur le libellé traduit, choix de la langue, infobulles), `chatview.py`, `tabs*.py`,
  `widgets_builtin.py` (largeurs), `llm.py` (consigne système anglaise), `main.py`, `settings.py` (`ui.language`),
  addon (messages en anglais si `GetLocale() ~= "frFR"`), skill 1.10.0.
- Choix : pas de réécriture du code (1 600 textes dans 40 fichiers) mais une traduction à l'affichage : texte
  exact, puis modèle de f-string (`{0} objets` → `{0} items`, valeurs traduites à leur tour), puis morceaux connus ;
  mémoire cache. Les clés internes (noms d'onglets, états) restent en français : le code ne change pas.
- **Tests :** 5 nouveaux (`test_i18n.py` : tous les onglets en anglais sans texte coupé ; messages de l'addon) ;
  suite verte.

## 23/11/2026 : Strata, moteur secondaire pour les gros modèles « mélange d'experts »
- **Agent :** Cloud
- **Fichiers :** `core/strata.py` (nouveau), `core/llm_router.py`, `core/daemon.py`, `core/api.py`
  (`/strata/start`, `/strata/stop`, `owned_by` dans `/v1/models`), `core/web/dashboard.html` et `.js` (Accueil),
  `config/local.example.yaml` (section `strata`), `config/hardware_profiles.yaml` (ce qui tient avec 32 Go de RAM),
  WoW Assistant `llm.py` / `ui.py` / `i18n_en.json` (fournisseur Strata, bouton « Ajouter Strata »), README
  (installation optionnelle), `tests/core/test_strata.py` (nouveau), `tests/gaming_hud/test_ui_fixes.py`.
- **Raison :** demande d'Ov3rLoRd (note préparée avec Gemini) : un moteur pour les gros modèles MoE à côté d'Ollama.
- **Choix :**
  - Strata ne remplace pas Ollama ; désactivé par défaut ; arrêté ou absent = repli sur Ollama, sans erreur.
  - Modèles nommés `strata/<id>` : le Hub, ses clients (WoW Assistant via le Hub) et `/v1/models` les voient.
  - Strata garde son modèle tant qu'il tourne (pas de `keep_alive`) : il tient la place du gros modèle auprès
    d'Inoue ; un gros modèle Ollama est refusé avec un message clair au lieu d'arrêter Strata sans prévenir.
    Démarrage et arrêt : seulement sur un clic (Accueil).
  - Port 8090 : 8080 est pris par Open WebUI sur le poste.
  - Clé éventuelle : lue dans la variable d'environnement nommée par `strata.key_env`, jamais écrite.
- **Vérifié dans la doc de Strata (docs/MODELS.md), contre la note de départ :** Qwen3.8-Flash-Next garde ses
  experts en RAM (34 Go pour Q2_0, 50 Go pour IQ3_S, plus ~10 Go pour le système) : il ne tient pas avec 32 Go
  sans lire les experts sur le SSD. Choix d'Ov3rLoRd : Qwen3.6-35B-A3B UD-Q4_K_XL (22,9 Go).
- **Installation (hors dépôt) :** script officiel lu avant exécution, `STRATA_DATA_DIR=D:\Strata`,
  `STRATA_NO_PATH=1` (PATH inchangé) ; somme SHA-256 et signature de la publication vérifiées par le script.
- **Tests :** 10 nouveaux (faux serveur OpenAI sur 127.0.0.1 : modèles, réponse entière et diffusée, déchargement
  d'Ollama avant Strata, refus d'un gros modèle Ollama pendant Strata, repli, lanceur, API) ; suite verte.
- **Essai réel :** 36 à 48 jetons/s par le routeur ; le moteur qwen36 n'utilise qu'une carte : préréglage passé sur
  la RTX 5060 Ti (la 5080 reste au jeu). Strata prend 21 à 24 Go de RAM : trois tests scantrad ont manqué de mémoire
  pendant qu'il tournait (verts après l'arrêt). Démarrage et arrêt par le Hub vérifiés ; Strata laissé arrêté.
- **Conclusion (retour d'Ov3rLoRd) :** manques de mémoire jusque dans le navigateur pendant l'essai. Strata demande
  64 Go de DDR4 pour tourner pleinement ; une 3e carte ne réduit pas la RAM demandée. Noté dans
  `config/hardware_profiles.yaml`, `PROJECT_STATUS.md` et le README.


## 23/11/2026 : le Professeur devient un enseignant du CP à la terminale
- **Agent :** Cloud
- **Fichiers :** `modules/genesis_lab/programmes.yaml`, `curriculum.py`, `teacher.py`, `sims.py`, `sources.py`,
  `sims/*.html` (10 simulations) — nouveaux ; `modules/genesis_lab/module.py` (nouvelles commandes, travaux en
  arrière-plan), `manifest.json` (0.2.0, `fr.wikipedia.org`) ; `core/api.py` (`/prof/sims/{id}` sous CSP isolée,
  `frame-src 'self'`) ; `core/web/professeur.js` (nouveau), `dashboard.html`, `dashboard.css` ;
  `config/local.example.yaml` (section `genesis_lab` complétée, sans chemin personnel) ;
  `tests/genesis_lab/test_professeur.py` (nouveau), `tests/core/test_dashboard.py`,
  `tests/core/test_knowledge_service.py`.
- **Raison :** demande d'Ov3rLoRd : un vrai enseignant de l'Éducation nationale (programme annuel par niveau et par
  matière, cours et exercices adaptés, schémas, simulations, Claude Code local, outils existants).
- **Choix :**
  - « Le code calcule, le modèle explique » est gardé : le modèle remplit des gabarits JSON vérifiés (cours,
    schéma, exercices) ; un exercice incohérent (choix inexistant, nombre illisible) est écarté ; le corrigé ne
    quitte jamais le Hub avant la correction.
  - Rédactions longues en « travaux » d'arrière-plan suivis par le tableau de bord (pas de délai d'attente du bus).
  - Sources : la base locale n'est citée que si elle parle du chapitre. Essai réel : pour « L'électricité »,
    les vecteurs rapprochaient « Quantité de matière » à 0,70 (la base n'a pas d'article sur l'électricité) ;
    d'où le filtre par mots du chapitre (titre, ou deux mots dans le texte), en plus du seuil de l'assistant.
  - Wikipédia : pages `/wiki/<Titre>` seulement (robots.txt interdit l'API), par le `PoliteFetcher` du Hub.
  - Hermes : ligne de commande `hermes -z` avec les outils sûrs de WoW Assistant, sans sa compétence de jeu ;
    rien n'est modifié côté Hermes.
  - Simulations : pages autonomes contrôlées (aucun `fetch`, script externe, adresse web, `eval`, stockage…),
    servies avec `sandbox allow-scripts` et `default-src 'none'`.
  - Claude Code local : le Professeur écrit une demande dans son dossier et l'ouvre d'un clic ; le lanceur
    (`.bat`) n'est jamais lu.
- **Tests :** 36 nouveaux (programmes, cours, correction, remarques, Hermes, sources, simulations dangereuses
  refusées, Claude Code local, commandes du module, route isolée) ; suite complète verte (579, dont 4 réels GPU
  non lancés).
- **Essai réel (`qwen3-27b`) :** cours de 4e « L'électricité » en 113 s, deux articles de Wikipédia lus ;
  exercices aux calculs justes (U = 50 × 0,2 = 10 V ; R = 12 / 0,3 = 40 Ω) ; copie corrigée dans le navigateur
  (83 %, « acquis », rédaction jugée par le modèle) ; version simplifiée en 84 s ; réécriture avec seulement des sources pertinentes en 85 s ; « Faire vérifier » : Hermes a répondu par une erreur de son fournisseur (HTTP 500, effort de raisonnement « high » refusé par le modèle, réglage côté Hermes), prise à tort pour un verdict « à corriger » : détection ajoutée, la fausse note retirée du cours.
  Demande « La photosynthèse » écrite pour le Claude Code local (non traitée). Simulation « Les phases de la Lune »
  programmée par `qwen3-coder` en 32 s : acceptée par le contrôle et affichée, mais fausse sur le fond (nouvelle
  lune mal placée) ; le contrôle protège la page, pas l’exactitude scientifique.

---

## 2026-11-23 — Calculatrice à calcul formel (`calc_cas`), branche `feature/calc-cas`

- **Agent :** Cloud (worktree `D:\AetherTwin\AetherTwin-calc`, en parallèle d'une autre session sur `main`)
- **Fichiers :** `modules/calc_cas/` (nouveau : `engine.py`, `worker.py`, `graph.py`, `stats.py`, `agent.py`,
  `mcp_server.py`, `module.py`, `demos.py`, `manifest.json`, `README.md`), `tests/calc_cas/` (nouveau),
  `core/web/calc_cas.js` et `calc_cas.css` (nouveaux), `core/web/dashboard.html` (un onglet, un panneau, deux
  liens), `requirements.txt` (sympy épinglé), `THIRD_PARTY.md`, `PROJECT_STATUS.md`, `ARCHITECTURE_MAP.md`.
- **Raison :** demande d'Ov3rLoRd : calculatrice haut de gamme avec CAS, module du Hub, outil exact pour les agents.
- **Tests :** 211 tests `tests/calc_cas` verts ; ruff propre sur le module. Suite complète : 787 verts, 5 ignorés (152 s) ; le test de la carte, rouge sur `main`, repasse au vert après régénération.
  Avant le travail, `main` avait déjà 1 test rouge (`test_architecture_map_is_up_to_date`, carte non régénérée)
  et 1 erreur ruff (`tests/gaming_hud/test_profit.py`, imports non triés) : préexistants, non touchés.
- **Essais réels :** Hub de test isolé (port 5760, configuration temporaire) piloté dans le navigateur intégré ;
  délégation par `qwen3-27b` : `solve(x^2 - 2x = 0, x)` puis `integrate(2x - x^2, x, 0, 2)` → 4/3, 22 s.

### Décisions

1. **SymPy** (BSD, Python, déjà présent dans le venv) plutôt que Giac : pas de binaire à embarquer.
2. **Saisie jamais exécutée telle quelle** : code produit par l'analyseur de SymPy vérifié par son arbre
   syntaxique (pas d'attributs, de noms `_…`, de lambdas), évalué sans `__builtins__`.
3. **Délai par processus séparé** (`multiprocessing` spawn) : SymPy ne s'interrompt pas dans un fil ; l'enfant est
   tué au-delà de `timeout_s` (10 s) et les définitions sont rejouées.
4. **MathML natif** pour l'affichage (pas de KaTeX/MathJax : aucune ressource externe, CSP inchangée).
5. **Délégation par protocole texte `CAS:`** : le routeur du Hub ne transmet pas les « tools » natifs ; aucun
   changement au cœur. Serveur MCP stdio fourni pour Hermes (branchement côté Hermes non fait).
6. Conventions statistiques et autres choix simples : voir `modules/calc_cas/README.md` (« Choix faits »).
7. Fichiers de suivi mis à jour dans le dernier commit de la branche seulement, pour limiter les conflits avec
   la session parallèle.

### Suite du 23/11 — fenêtre de bureau et programmes

- **Demande d'Ov3rLoRd :** fenêtre lancée par le Hub, inspirée d'une calculatrice graphique de poche (sans copie),
  redimensionnable avec une interface qui s'équilibre ; mode programmation en bac à sable ; logo AetherTwin.
- **Fichiers :** `modules/calc_cas/sandbox.py`, `app.py` (nouveaux), `manifest.json` (champ `app`), `engine.py`
  (degrés, `→`), `worker.py` (opérations `program`, `settings`, `table`), `graph.py` (`table`), `module.py`,
  `core/web/calc_app.html`, `calc_app.js`, `calc_app.css` (nouveaux), `core/web/dashboard.html` et `calc_cas.js`
  (bouton « Ouvrir la calculatrice »), tests `tests/calc_cas/test_sandbox.py`, `test_app.py`.
- **Tests :** 274 tests `tests/calc_cas` verts. **Essais réels** sur le Hub de test : fenêtre Edge ouverte et
  fermée par `/modules/calc_cas/app/start|stop`, mises en page 460×640, 500×900, 1100×680, programme avec saisie.
- **Décisions :** Edge `--app` plutôt que pywebview (non installé) ; objet de tâche Windows « tuer à la fermeture »
  pour que l'arrêt depuis le Hub ferme aussi la fenêtre ; Python restreint vérifié par l'arbre syntaxique, dans un
  processus borné en temps et en mémoire ; `input()` par rejeu avec graine fixe.
- **Puis :** onglet du tableau de bord renommé « Outils » (demande d'Ov3rLoRd) ; application **Géométrie** dans la
  fenêtre (`core/web/calc_geo.js`, construction recalculée dans la page) et mesures exactes côté moteur
  (`modules/calc_cas/geometry.py`, commande `geometry`, `tests/calc_cas/test_geometry.py`). Choix : géométrie
  calculée dans la page pour un déplacement fluide, le moteur n'intervient que pour les valeurs exactes.

## 23/11/2026 : retours sur les simulations, Hermes réglé

- **Agent :** Cloud
- **Fichiers :** `modules/genesis_lab/sims.py`, `module.py`, `sources.py`, `core/web/professeur.js`,
  `core/web/dashboard.html`, `tests/genesis_lab/test_professeur.py`, `PROJECT_STATUS.md`.
- **Raison :** Ov3rLoRd : « il a juste besoin de deux ou trois retours » pour la simulation de la Lune ;
  « corrige le réglage de Hermes ».
- **Choix :**
  - `review` : le modèle du Professeur lit le code et liste au plus 5 erreurs (science d'abord) ; le texte
    est placé dans le champ de retour, à relire avant d'envoyer.
  - `improve` : le codeur reçoit la page actuelle, le nouveau retour et les retours précédents ; même contrôle
    qu'à la création (deux essais). L'ancienne version va dans `simulations/versions/`, `undo` la rétablit.
    Une simulation intégrée (dans le dépôt) n'est jamais réécrite : sa version corrigée est une nouvelle page.
  - Hermes : `reasoning_effort: "high"` → `"medium"` dans `%LOCALAPPDATA%\hermes\config.yaml`, sauvegarde
    horodatée `.bak` à côté ; `hermes_verifier` passe aussi `--reasoning medium` (ne dépend plus du réglage).
- **Tests :** 2 nouveaux (allers-retours, versions, retour arrière, intégrée jamais modifiée) ; contrôle de
  `--reasoning` ajouté ; tests du Professeur et du tableau de bord verts.
- **Essai réel :**
  - Hermes : relecture du cours « L'électricité » en 305 s, « Verdict : correct », avec sources (programme du
    cycle 4, Eduscol) et deux remarques (sécurité électrique absente, puissance P = U × I).
  - « Les phases de la Lune » (`qwen3-coder`, ~40 s par tour) : la relecture du Professeur (32 s) trouve des
    erreurs réelles (période synodique et non sidérale, étiquettes décalées, bouton Pause) mais pas la
    principale (position de la nouvelle lune). Six retours : 1) positions et angle Soleil-Terre-Lune ;
    2) méthode exacte (Soleil à gauche, angle a = π + 2π·d/29,53, fraction éclairée) : vue de dessus juste ;
    3) et 4) code exact de la fonction qui dessine la Lune vue de la Terre (ma première formule était fausse pour
    la Lune décroissante, corrigée et vérifiée aux 8 phases dans le navigateur) ; 5) bug `innerHTML +=` qui
    effaçait les vignettes ; 6) redessin en pause et mise en page. Version 7 juste aux 8 phases.
  - Leçon : le modèle codeur corrige bien ce qu'on lui montre précisément ; les erreurs de géométrie (sens des
    angles du canvas) demandent un retour avec la formule.

## 23/11/2026 : onglets Développement et Outils, Claude Code local dans le Hub, pont MCP avec Hermes

- **Agent :** Cloud
- **Fichiers :** `modules/dev_launcher/` (nouveau : `catalog.py`, `launch.py`, `tasks.py`, `hermes_link.py`,
  `bridge_mcp.py`, `relay_check.py`, `module.py`), `core/terminals.py` (nouveau), `core/api.py`,
  `core/web/dashboard.html`, `core/web/dev.*`, `core/web/terminal.*`, `core/web/xterm*` (+ licences),
  `scripts/relay_orchestrator.py`, `config/local.example.yaml`, `requirements.txt`, `THIRD_PARTY.md`,
  `tests/dev_launcher/`, `PROJECT_STATUS.md`, `README.md`.
- **Raison :** Ov3rLoRd : onglets « Développement » puis « Outils » ; son lanceur Claude Code Local en premier module,
  amélioré ; lancement dans Windows Terminal ou dans le Hub ; MCP entre Claude Code local et Hermes dans les deux
  sens, quel que soit le canal de Hermes ; vérifier que le relais fonctionne (accusé de réception seulement, aucun
  travail sur le dépôt du concours).
- **Choix :**
  - OmniRoute facultatif : Ollama 0.40 sert `/v1/messages` ; route directe par défaut, `claude_model` dans le relais.
  - Lancement : `.bat` sans secret (jeton factice « ollama », `ANTHROPIC_API_KEY` vidée), variables de la session
    Claude Code parente effacées, contexte servi (`num_ctx`) annoncé à Claude Code, réserve de réponse 8 k.
  - Terminal du Hub : pywinpty, WebSocket `/terminals/{id}/ws` (hôte et origine vérifiés, id aléatoire), page
    `/terminal` sous CSP propre ; seuls les `.bat` du dossier de lancements du module s'ouvrent.
  - Pont MCP `bridge_mcp.py` (bibliothèque standard), rôle `hermes` (confier, suivre, tâches, dossiers) ou `claude`
    (demander à Hermes, suivre) ; déclaré chez Hermes par un bouton (`hermes mcp add`, sauvegarde `.bak`).
  - Tâches confiées : dossier autorisé seulement, `--tools Read,Write,Edit,Glob,Grep`, Bash et web refusés, lecture
    des fichiers sensibles refusée, variables secrètes retirées, `--strict-mcp-config`.
- **Tests :** 15 nouveaux (`tests/dev_launcher/`) ; suite complète : 596 tests, 592 verts, 4 réels sur GPU ignorés par défaut
  (le garde-fou a refusé `OMNIROUTE_API_KEY` dans `local.example.yaml` : valeur laissée vide, nom par défaut dans le module).
- **Essais réels :**
  - Hermes → Claude Code : 1er essai sans outil (la passerelle de Hermes n'avait chargé le serveur MCP qu'après la
    question) ; 2e : tâche confiée et suivie, mais « Autocompact is thrashing » (32 k servis par Ollama) ; avec
    `devstral:24b-64k`, le modèle décrit l'appel sans le faire ; avec `qwen3-coder` 64 k (variante créée dans Ollama,
    `PARAMETER num_ctx 65536`, mêmes poids) et 5 outils, `bonjour.py` créé en 5 s ; chaîne complète par Hermes en 184 s.
  - Claude Code → Hermes : « La capitale de l'Australie est Canberra. » (60 s).
  - Terminal du Hub : réponse « : » vide puis appel `mcp__rea__hub_etat` : les serveurs MCP globaux (dont un de ~300
    outils) remplissaient le contexte (« 0 % until auto-compact ») ; option « Outils essentiels » =
    `--tools` + `--strict-mcp-config` ; ensuite `hub_etat` appelé et réponse juste (14 s).
  - Relais : « RELAI REÇU » (sans S, toléré), titre daté de `AGENT_HANDOFF.md` recopié, `git status` identique avant
    et après.

## 2026-11-24 01:00 — Garde-fous du Hub, Accueil façon Gestionnaire des tâches, sous-onglets, compléments du lanceur

- **Agent :** Cloud
- **Fichiers :** `core/module_api.py`, `core/module_runner.py`, `core/daemon.py`, `core/api.py`,
  `core/hardware/system_info.py`, `core/hardware/asus_fan_probe.ps1`, `core/web/dashboard.{html,js,css}`,
  `core/web/system.{js,css}`, `core/web/dev.js`, `modules/dev_launcher/{catalog,launch,tasks,module,bridge_mcp}.py`,
  manifestes `scantrad`, `mangastudio`, `if_game` (`command_timeout_s`), tests.
- **Raison :** demandes d'Ov3rLoRd du 24/11 (garde-fous sur tout le Hub, Inoue inspiré de « sys_guardian », Accueil comme
  le Gestionnaire des tâches et Paramètres › À propos, rendu d'Armoury Crate, outils ASUS, sous-onglets, trois ajouts
  du lanceur).
- **Décisions :**
  - Battement des modules (2 s) ; refus immédiat d'une commande vers un module occupé depuis 60 s ou avec 4 demandes en
    attente ; Fuma redémarre un module muet 30 s ou bloqué au-delà de `command_timeout_s` (300 s, réglable par manifeste).
  - État du PC : lecture seule, sans administrateur ; fenêtres de Windows, outils et modes d'alimentation en listes
    fermées ; fermeture d'un programme seulement sur clic confirmé, nom revérifié, processus système et du Hub refusés.
  - Ventilateurs : pas d'`ASUSHW` (accès brut aux ports et au SMBus), pas de pilote noyau installé ; lecture des courbes
    par l'interface officielle `ASUSManagement` (admin, sur clic) ; écriture en cours, après une lecture réelle réussie.
  - Capteurs de la carte mère par LibreHardwareMonitor facultatif (serveur web local) ; Armoury Crate sans API publique.
  - Sous-onglets génériques (`data-subtabs` / `data-sub`) ; la calculatrice n'a reçu que des attributs `data-sub`.
- **Tests :** suite complète : 909 tests, 905 verts, 4 réels sur GPU ignorés par défaut, aucun échec (plus le test du relais ajouté pendant la suite, vert à part) ; ruff propre sur mes fichiers (reste un tri d'imports dans tests/gaming_hud/test_profit.py, pas de moi). Nouveaux : `tests/core/test_system_info.py` (8), sous-onglets et fichiers servis, modules
  coincés (refus rapide puis redémarrage), variante 64 k, mode « confirmer », historique par origine.
- **Essais réels :** Hub d'essai sur le port 5760 (celui d'Ov3rLoRd laissé en marche) : tous les sous-onglets affichés avec
  les vraies valeurs ; variante 64 k : bouton masqué pour `devstral:24b` (variante déjà présente) ; historique : 5 tâches,
  origines Hermes / Hub.
  - Relais : le vrai message de quota du 23/11 à 21 h 25, retrouvé dans les journaux de Claude Code (« You've hit your
    5-hour limit · resets 12:30am (Europe/Paris) », `error: rate_limit`), est bien classé QUOTA par le relais ; ajouté
    aux tests. La bascule complète déclenchée par ce vrai message n'a pas encore été observée.

## 2026-11-24 — calc_cas : onglet Outils épuré, résultats en image, jeux, émulateurs, géométrie exacte

- **Agent :** Cloud (session de la calculatrice, branche `feature/calc-cas`)
- **Fichiers :** `modules/calc_cas/` (`render.py`, `games.py`, `games_examples.py`, `emulators.py` nouveaux ;
  `geometry.py`, `module.py`, `worker.py`, `engine.py`, `sandbox.py`, `mcp_server.py`, `README.md`),
  `core/web/dashboard.html`, `core/web/calc_cas.*`, `core/web/calc_app.*`, `core/web/calc_geo.js`,
  `modules/dev_launcher/hermes_link.py`, `tests/calc_cas/`, `tests/dev_launcher/`, `tests/gaming_hud/test_profit.py`,
  `requirements.txt`, `THIRD_PARTY.md`, `PROJECT_STATUS.md`.
- **Raison :** demandes d'Ov3rLoRd (24/11) : onglet Outils = la calculatrice seule (les modèles passent par le MCP) ;
  résultats en vraies formules (`sympy.latex()` + matplotlib, repli `sympy.pretty`) ; import/export des programmes ;
  jeux Python ; lanceur d'émulateurs externes prévu large en puissance ; reste de la liste précédente (ruff, Hermes,
  transformations et lieux, valeurs exactes des points construits).
- **Choix :**
  - Rendu : mathtext de matplotlib (pas de LaTeX installé), encre noire inversée en écran sombre, matrices mises en
    page à la main, `None` → repli texte ; images non gardées dans `session.json` (commande `render`).
  - Jeux : module `jeu` en français sur pygame, processus `python -I games.py`, même contrôle AST, jamais d'objet
    pygame rendu au programme ; `from jeu import _x` désormais refusé (alias vérifié aussi sur le nom importé).
  - Émulateurs : détection seulement (chemins connus, PATH, configuration), ROM prises dans `data/calc_cas/roms`
    uniquement, `Popen` en liste, processus détaché ; aucun téléchargement, aucune ROM, aucun BIOS.
  - Géométrie : la page envoie la construction, le moteur la refait en exact ; lieux : élimination du paramètre.
  - Hermes : `hermes_link.register_server()` généralisé (nom validé) ; `mcp_server.py` lançable comme script.
- **Tests :** `ruff check .` propre ; suite complète après fusion de `main` : 943 réussis, 5 ignorés.
- **Essais réels :** Hub de test (5760) : onglet Outils, Calculs en image, géométrie (lieu, rotation), Pong lancé
  et arrêté, dialogue des émulateurs, import/export ; Hermes → `cas_compute` → e − 2 (31 s). Rapport pour l'autre
  session : `logs/RAPPORT_calc_cas.md`.

## 2026-11-24 — calc_cas : équation des lieux qui passent par une racine carrée

- **Agent :** Cloud (session de la calculatrice)
- **Fichiers :** `modules/calc_cas/geometry.py`, `tests/calc_cas/test_geometry.py`, `modules/calc_cas/README.md`,
  `PROJECT_STATUS.md`, `logs/RAPPORT_calc_cas.md`.
- **Raison :** point « en cours » du rapport : un lieu dont le point tracé vient d'une intersection avec un cercle
  n'avait pas d'équation.
- **Choix :** chaque racine carrée qui dépend du paramètre devient une inconnue `w` avec `w² = radicande` (de
  l'intérieur vers l'extérieur), puis élimination de Gröbner ; l'équation couvre le lieu algébrique entier (les
  deux points d'intersection).
- **Tests :** 1 nouveau (cercle mobile ∩ droite → `y = 0` ; milieu d'une corde par C → `x² − x + y² − 3y = 0`).

## 2026-11-24 — calc_cas : lancement réel d'un émulateur

- mGBA 0.10.5 (portable, GPL) et le jeu libre µCity (GPL-3) téléchargés hors du dépôt ; la commande
  `emulator_launch` ouvre la fenêtre « mGBA - MICROCITY (60 fps) », fermée ensuite. Ligne de statut passée
  à `FAIT-TESTÉ`, README et rapport mis à jour.

## 2026-11-24 — Studio pixel art (`pixel_studio`), branche `feature/pixel-studio`

Proposé à Ov3rLoRd avec d'autres outils « aussi poussés que la calculatrice » ; il a retenu le studio pixel (jeu façon
RPG 16 bits avec Fuma et Inoue).

- **Module** `modules/pixel_studio/` : format `.aether-pixel` (JSON, un PNG base64 par case calque × image),
  contrôle complet côté serveur, exports Pillow (PNG, planche + JSON, GIF animé, carte + JSON), palettes créées
  pour AetherTwin et rampes à glissement de teinte, palette tirée d'une image, stockage atomique.
- **Page** `core/web/pixel_app.*` : 10 outils de dessin, symétries, sélection flottante, calques, images et durées,
  pelure d'oignon, aperçu animé, carte en tuiles (sol, décor, cases bloquantes), annuler/rétablir, enregistrement
  automatique, thème clair/sombre, raccourcis (F1). Fenêtre de bureau (`app.py`, réutilise le lanceur de la
  calculatrice ; `browser_args` prend maintenant une taille de fenêtre).
- **Tableau de bord** : l'onglet Outils a deux sous-onglets, « Calculatrice » et « Studio pixel » (`pixel_tool.*`) ;
  `tests/core/test_dashboard.py` exige désormais 2 sous-onglets pour Outils.
- **Calculatrice** : `jeu.sprite`, `jeu.carte`, `jeu.bloque` dans le mode jeu ; le dossier des sprites est passé au
  processus du jeu (`pixel_studio.data_dir` respecté).
- **Agents** : 6 outils (`agent.py`), serveur MCP stdio `aethertwin_pixel`.
- Vérifié pour de vrai sur un Hub de test (5760) : dessin à la souris, carte, exports, bouton Jeu puis partie lancée
  (carte et sprite animé visibles), fenêtre de bureau. Trouvé à l'essai et corrigé : vue ajustée avant la mise en
  page (zoom 25 %), cases sautées par un glissé rapide sur la carte, ombrage qui changeait de teinte, dossier des
  sprites ignoré par les jeux quand `data_dir` est configuré, nom « Cœur » vidé (ligature œ).
- Fusion dans `main` en avance rapide (`ad61b2e`), suite complète : 959 réussis, 5 ignorés ; ruff propre.
- **Hermes réel** : serveur `aethertwin_pixel` déclaré (sauvegarde `.bak` horodatée du `config.yaml`),
  `hermes mcp test` → 6 outils ; « crée un sprite essai_hermes en croix » → sprite 5×5 exact (66 s), puis supprimé.

## 2026-11-24 — Voix locale et studio audio (`voice`), branche `feature/voice`

Demandé par Ov3rLoRd :
- un « synthé et séquenceur audio » avec un modulateur vocal en direct ;
- des réponses parlées et le micro dans WoW Assistant, le Hub et ses outils IA ;
- des voix modifiables, la sienne comprise ;
- MCP ;
- VB-Cable pour Discord et les jeux, avec seulement le lien de téléchargement et un bouton de vérification.

Il a autorisé les téléchargements nécessaires.

- **Module** `modules/voice/` :
  - écoute faster-whisper, un seul modèle chargé ;
  - Piper et voix de Windows, chaque moteur dans son propre processus ;
  - profils de synthèse et de micro dans `data/voice/profiles.json` ;
  - effets NumPy ;
  - installateur à adresses fixes (archive vérifiée contre la sortie de dossier) ;
  - détection de VB-Cable ;
  - 5 outils d'agent et serveur MCP `aethertwin_voice` ;
  - fenêtre de bureau.
- **Choix des voix :**
  - binaire Piper MIT ; espeak-ng (GPL-3) seulement dans le processus de Piper ;
  - 4 voix françaises aux licences relevées dans leurs MODEL_CARD ; « tom » écartée (AGPL) ;
  - révision v1.0.0 des voix imposée (la configuration de `main` fait échouer ce binaire : « "aɪ" is not a single
    codepoint ») ;
  - Kokoro écarté pour l'instant : espeak-ng lié dans le même processus, et plus lourd.
- **API** (`core/api.py`) :
  - `/v1/audio/speech` et `/v1/audio/transcriptions`, compatibles OpenAI ; multipart lu avec `email.parser`
    (python-multipart absent) ;
  - `/voice/settings` et `/voice/profiles`, sans lancer le module ;
  - l'audio passe par des fichiers d'échange `data/voice/tmp/` (le bus porte 8 Mo au plus).
- **Hub, onglet Assistant** (`voice.js`, `voice.css`) :
  - micro (MediaRecorder) ;
  - lecture phrase par phrase par Web Audio (la CSP interdit `<audio>` sur blob:) ;
  - choix de la voix, volume, Silence ;
  - `dashboard.js` émet `aether-ask` et `aether-reply`.
- **Studio audio** (`audio_app.*`, `audio_worklet.js`, `audio_tool.js`) :
  - synthé et séquenceur, export WAV ;
  - modulateur vocal en direct ;
  - profils de voix (essai d'un profil non enregistré : `profile_data`) ;
  - VB-Cable ;
  - sous-onglet « Studio audio » de l'onglet Outils.
- **WoW Assistant** :
  - voix « Voix du Hub » (`voice.tts.hub_url`, `voice.tts.hub_voice`) ;
  - exemple d'adresse STT pointant sur le Hub ;
  - 5 chaînes anglaises ajoutées.
- **Trouvé à l'essai et corrigé :**
  - la commande « stop » arrêtait le module : la voix se coupe maintenant avec `silence` ;
  - « Æther » mal prononcé : table de prononciation ;
  - volume trop fort, signalé par Ov3rLoRd : volume égalisé à −23 dB, crêtes à 0,7, et réglette de volume dans la
    page.
- **Tests :**
  - `tests/voice/` (12) ;
  - `test_routine.py::test_store_keeps_alts_tasks_and_unchecks_them_at_reset` échoue aussi sur `main` sans ces
    changements : il dépend du jour (mardi, jour de remise à zéro) ; à corriger à part.
- Fusion dans `main` en avance rapide (`3140578`), worktree et branche supprimés ; Piper et ses voix copiés dans
  `data/voice/piper` du dépôt principal (hors Git).
- **Hermes réel** :
  - serveur `aethertwin_voice` déclaré (sauvegarde `.bak` horodatée du `config.yaml`) ;
  - `hermes mcp test` → 5 outils ;
  - « dis … avec le profil narrateur » → `voice_profiles` puis `voice_speak` (5,45 s d'audio), entendu et validé
    par Ov3rLoRd.

## 2026-11-24 — Guides dans l'interface, test de routine stabilisé

- **Agent :** Cloud
- **Demande d'Ov3rLoRd :** mettre les liens des guides dans l'interface quand c'est possible.
- **Fichiers :**
  - `core/api.py` : `guide_catalog()`, `GET /guides`, `GET /guides/{id}` ;
  - `core/web/guide.html|css|js` : page « Guides » (Markdown rendu sans `innerHTML`, sommaire, recherche,
    liens entre README) ;
  - `core/web/dashboard.html|css|js`, `audio_app.html`, `pixel_app.html|css`, `calc_app.html|css` : liens 📖 ;
  - `modules/gaming_hud/app/ui.py`, `i18n_en.json` : bouton « Guide de la voix » (ouvre la page du Hub, adresse
    locale seulement) ;
  - `modules/gaming_hud/app/routine.py` : identifiants de tâches distincts.
- **Décision :** la page reçoit un identifiant, jamais un chemin ; la liste est calculée côté serveur (README du
  dépôt, de WoW Assistant et `modules/*/README.md`).
- **Test de routine :** `test_store_keeps_alts_tasks_and_unchecks_them_at_reset` ne dépendait pas du jour ; deux
  tâches ajoutées dans la même milliseconde recevaient le même identifiant, et en supprimer une supprimait
  l'autre. Corrigé dans `RoutineStore.add_task` (vrai défaut, rare à la main).
- **Tests :** `tests/core/test_dashboard.py::test_guides_catalog_and_page` ; `test_routine.py` vert 4 fois de
  suite ; essai réel de la page et des liens sur le Hub de test (5760).

## 2026-11-24 — Conversion de voix (kNN-VC) avec consentement, NVIDIA Broadcast

- **Agent :** Cloud
- **Demande d'Ov3rLoRd :** suite prévue après le premier passage voix ; il a installé NVIDIA Broadcast (écho des
  enceintes, voix autour) et autorise à s'en servir.
- **Choix du moteur :** kNN-VC (MIT), sans entraînement, une voix = des enregistrements. Écartés : RVC (entraînement
  par voix, lourd), OpenVoice (dépendances figées), Seed-VC (GPL, pas dans le processus). PyTorch 2.11 (CUDA 12.8)
  était déjà dans l'environnement ; ni `torchaudio` ni `transformers` ajoutés.
- **Fichiers :**
  - `modules/voice/vc/` : WavLM et générateur HiFi-GAN repris de kNN-VC (MIT), non reformatés, exclus de ruff ;
  - `modules/voice/convert.py` : banque de voix, poids vérifiés, conversion ;
  - `service.py` : `Timbre` appliqué après la synthèse ;
  - `profiles.py` : champ `convert` ;
  - `module.py` : commandes `vc_*` ;
  - `core/web/audio_app.*` : onglet « Ma voix (IA) », choix « Timbre » des profils, micro NVIDIA Broadcast ;
  - `core/web/voice.js` : dictée sur NVIDIA Broadcast ;
  - `tests/voice/test_convert.py` ; `pyproject.toml` ; `THIRD_PARTY.md` ; `modules/voice/README.md`.
- **Sécurité :**
  - WavLM faisait `eval()` sur un texte lu dans le fichier de poids : remplacé par `parse_conv_layers`, qui n'accepte
    que « [(a,b,c)] * n + … » ;
  - poids chargés avec `weights_only=True`, taille et SHA-256 figés ;
  - adresse de téléchargement limitée aux publications de kNN-VC.
- **Consentement :**
  - attestation cochée ;
  - phrase de consentement dite avec le prénom, retrouvée par Whisper ;
  - textes affichés à lire, chacun vérifié (60 % de ressemblance au moins) ;
  - aucune importation de fichier ;
  - voix prête à 30 s de lecture.
- **Trouvé à l'essai et corrigé :**
  - `decode` rééchantillonnait dans le mauvais sens (voix ralenties et plus graves) ;
  - un enregistrement muet n'était pas retiré ;
  - la phrase « Quatre-vingt-dix-neuf… » échouait (Whisper écrit « 99 ») : remplacée ;
  - 21 s de lecture donnaient un résultat peu compréhensible : seuil « prête » à 30 s, progression affichée.
- **Essais réels :**
  - Piper « gilles » converti vers « siwis » : hauteur 97 → 197 Hz (cible 187 Hz), 73 % du texte reconnu par Whisper
    avec 54 s de référence ;
  - processeur : 12 à 16 s de chargement, puis 1,6 s pour 5 s de parole ; carte graphique : 0,05 s ;
  - Hub de test : création refusée sans attestation, autre phrase refusée, consentement et prises acceptés, `vc_convert`
    et `/v1/audio/speech` avec « Timbre ».
- **En cours :** essai avec la vraie voix d'Ov3rLoRd et NVIDIA Broadcast.

## 2026-11-24 — atelier circuits : console 8 bits à monter, téléviseur, programmation

- **Agent :** Cloud
- **Demande d'Ov3rLoRd :** monter virtuellement les composants d'une console 8 bits, la lancer sur un téléviseur
  ouvrable façon tube cathodique, et écrire des jeux en ROM pour la machine montée.
- **Fichiers :**
  - `core/web/nes_cpu.js` : processeur 6502 (instructions officielles et non officielles courantes) et désassembleur ;
  - `core/web/asm6502.js` : assembleur deux passes, messages en français, directives `.tile`, `.vectors`, `.ines` ;
  - `core/web/nes_ppu.js` : processeur vidéo ligne par ligne, sprite 0, palette calculée depuis le signal NTSC ;
  - `core/web/nes_machine.js` : carte mère à 12 composants, pannes réelles quand l'un manque, son, manettes, DMA ;
  - `core/web/crt.js`, `crt.html`, `crt.css`, `crt_tv.js` : écran cathodique WebGL et fenêtre « Grand écran » ;
  - `core/web/circuit_app.*`, `circuit_audio.js` : établi, programmation, débogueur, son (AudioWorklet, volume 20 %) ;
  - `core/web/circuit_tool.js`, `dashboard.html` : sous-onglet « Atelier circuits » de l'onglet Outils ;
  - `modules/circuit_lab/` : module (exemples, programmes enregistrés), fenêtre de bureau, README (guide),
    jeu d'exemple `examples/etoiles.asm` ;
  - `tests/circuit_lab/` : `test_module.py` et vérifications Node (`asm_check.js`, `machine_check.js`, `demo_check.js`),
    `nestest_run.js` (ROM de test non fournie).
- **Trouvé à l'essai et corrigé :**
  - teintes de la palette décalées : phase du signal corrigée ;
  - écran noir : `out` est un mot réservé du GLSL, le shader ne se liait pas ; repli 2D rendu sûr ;
  - lignes de balayage en moiré sur le petit écran : estompées quand il y a moins de 3 pixels par ligne ;
  - taille du programme comptait tout l'espace jusqu'aux vecteurs : on compte les octets écrits.
- **Tests :** `nestest` identique (8 991 lignes) ; `pytest tests/circuit_lab` vert ; essai réel sur le Hub de test.
- **En cours :** voie DMC, mappeurs au-delà de 0, banc logique, microcontrôleurs ; fenêtre « Grand écran » à essayer
  dans la fenêtre Edge du Hub.

## 2026-11-24 — simulations du Professeur : retours d'Ov3rLoRd, pause commune

- **Agent :** Cloud
- **Demande d'Ov3rLoRd :** essai du Hub « comme quelqu'un qui ne le connaît pas » ; puis « ajouter la pause dans tous
  les simulateurs ».
- **Fichiers :**
  - `modules/genesis_lab/sims/fluides.html` : refaite en deux parties, vagues (eau peu profonde, vue liquide ou
    particules, batteur, plage) et baignoire en coupe en pixel art (canard, sous-marin à ballasts, robinet, bonde,
    trop-plein, vidange de Torricelli, jouets à attraper) ; simplifications écrites sous la simulation ;
  - `gaz_parfait.html` : note sur l'absence de chocs entre particules ;
  - `coeur.html` : les trois temps du cycle affichés en permanence, celui en cours mis en avant ;
  - `neurone.html` : étiquette « moelle épinière » au-dessus du bloc, étiquettes hors du trajet nerveux ;
  - `systeme_solaire.html` : zoom à la molette vers le pointeur, déplacement, suivi d'une planète, échelle ;
  - `modules/genesis_lab/sims.py`, `sim_tools.js`, `core/api.py` : bouton Pause et hauteur ajoutés à chaque page ;
  - `core/web/professeur.js` : cadre ajusté à la hauteur reçue ; chapitre précédent/suivant sans rédaction ;
  - `tests/genesis_lab/test_professeur.py` : script ajouté vérifié, scripts des simulations compilés.
- **Lune (version 7, Claude Code local) :** version 8 enregistrée par l'historique des simulations (la 7 reste
  rétablissable avec « Revenir ») : Soleil décalé pour ne plus être coupé, textes sous la Lune descendus.
- **Trouvé :** la page des fluides ne démarrait pas (erreur de syntaxe `-(x)**2`), d'où « il ne se passe rien ».
- **Tests :** `pytest tests/genesis_lab` vert ; chaque page essayée sur le Hub de test.
- **En cours :** ajustement du cadre vu dans le Hub (le navigateur intégré de l'essai bloque les cadres) ;
  chapitre suivant essayé avec un vrai cours.

## 2026-11-24 — voix (100 prises), ArtCraft (intégration externe), labo de chimie, explorateur de données

- **Agent :** Cloud
- **Demande d'Ov3rLoRd :** plus de prises et de textes pour la voix ; « Labo de chimie » et « Explorateur de données »
  avec des fonctionnalités étoffées (équations dans le tableau, résultats en simulation) ; un onglet Outils pour
  installer et brancher en MCP la suite libre ArtCraft, présentée comme une intégration externe.
- **Fichiers :**
  - `modules/voice/convert.py`, `module.py`, `core/web/audio_app.*` : 100 prises, 75 textes, textes longs en parties,
    « Autre texte ↻ » ;
  - `modules/artcraft/` (`suite.py`, `module.py`, README), `core/web/artcraft_tool.*`, `dashboard.html` ;
    `modules/dev_launcher/hermes_link.py` : `register_server(..., command=)` pour un serveur MCP externe ;
  - `core/mcp_stdio.py` : serveur MCP stdio commun (outils au format « function calling ») ;
  - `modules/chem_lab/` (`elements.py`, `chemistry.py`, `solutions.py`, `agent.py`, `mcp_server.py`, `module.py`,
    `app.py`, README), `core/web/chem_app.*` ;
  - `modules/data_lab/` (`formula.py`, `analysis.py`, `workbooks.py`, `agent.py`, `mcp_server.py`, `module.py`,
    `app.py`, README), `core/web/data_app.*` ;
  - `core/web/labs_tool.js` : sous-onglets « Labo de chimie » et « Explorateur de données » ;
  - `tests/artcraft/`, `tests/chem_lab/`, `tests/data_lab/`.
- **Décisions :**
  - ArtCraft : rien n'est fourni avec AetherTwin ; téléchargement à la demande depuis `github.com/storytold`, empreinte
    obligatoire ; nom et logos ArtCraft = marques de leurs auteurs (hors licence libre), icônes gardées sur le PC
    seulement ; mention « intégration externe, non affiliée à Adobe ni Microsoft » dans l'onglet et le guide.
    Le règlement du concours n'a pas pu être vérifié ici : à confirmer par Ov3rLoRd.
  - Le tableur calcule en Python (même moteur pour la fenêtre et pour les agents), sans `eval`.
- **Trouvé à l'essai et corrigé :**
  - icônes ArtCraft manquantes : le Hub refuse deux commandes simultanées au même module (409) → commandes en file ;
  - serveur MCP ArtCraft sans accès fichier : dossiers d'automatisation accordés (dossier d'échange seulement) ;
  - références absolues `$F$2` non reconnues dans les formules ; Entrée validait puis rouvrait la cellule suivante.
- **Tests :** voir la suite complète ci-dessous ; essais réels sur le Hub de test 5760.
- **En cours :** branchement Hermes d'ArtCraft essayé sur une vraie configuration ; acides polyprotiques ;
  feuilles multiples et questions à un modèle local dans l'explorateur.

## 2026-11-24 — bac à sable Python pour les agents, vagues sur une plage, plein écran du téléviseur

- **Agent :** Cloud
- **Demande d'Ov3rLoRd :** les agents locaux doivent avoir accès au bac à sable de code ; particules des vagues figées
  et mal réparties, une vraie plage en pente qui amplifie la vague ; F11 éteint le téléviseur de l'atelier.
- **Fichiers :** `modules/calc_cas/agent.py`, `mcp_server.py`, `module.py`, `sandbox.py`, `worker.py`, `render.py`
  (`python_run`, `lire_csv()`, `DONNEES`, `drawings_png`) ; `modules/genesis_lab/sims/fluides.html` ;
  `core/web/circuit_app.js`, `core/web/crt_tv.js` (`AetherCircuit.pump`) ; `tests/calc_cas/test_agent.py`.
- **Cause trouvée :** les particules suivaient l'écoulement et dérivaient (dérive de Stokes) jusqu'au bord droit où
  elles restaient bloquées : elles oscillent maintenant autour de leur position de repos. Le téléviseur en plein
  écran recouvre l'atelier, que le navigateur met en veille : plus d'images, l'écran s'éteignait.
- **En cours :** plein écran F11 à confirmer sur le PC d'Ov3rLoRd.

## 2026-11-24 — veilleur de quota : passation interactive vers Claude Code local

- **Agent :** Cloud
- **Demande d'Ov3rLoRd :** un vrai test de passation en fin de quota : l'agent local confirme prendre le relais et
  demande s'il faut continuer ou attendre.
- **Fichiers :** `modules/dev_launcher/quota_watch.py` (nouveau), `modules/dev_launcher/launch.py`
  (`batch_script(..., prompt=)` : premier message), `tests/dev_launcher/test_quota_watch.py` ; lignes Claude Code du
  Hub avec `--scope user` (`modules/artcraft/suite.py`, README d'artcraft, chem_lab, data_lab).
- **Décision :** le relais existant ne voit que l'agent cloud qu'il lance ; le veilleur lit les transcriptions de
  toutes les sessions (format réel : `You've hit your 5-hour limit · resets 7:30pm (Europe/Paris)`, erreur
  `rate_limit`). L'agent local est ouvert en mode « demander avant chaque action ».
- **En cours :** passation réelle à la prochaine fin de quota.

## 2026-11-24 — atelier circuits : établi console 16 bits

- **Agent :** Cloud
- **Demande d'Ov3rLoRd :** ajouter à l'atelier circuits un établi de console 16 bits. Règle de nommage : jamais le nom
  commercial d'une console (marques protégées), mais origine + couleur + nombre de bits + date de sortie.
- **Fichiers :** `core/web/c16_cpu.js` (65C816), `c16_ppu.js` (vidéo), `c16_apu.js` (SPC700 + DSP),
  `c16_machine.js` (carte, bus, DMA/HDMA, cartouches, pièces), `asm65816.js` (assembleur) ; `circuit_app.js`,
  `circuit_app.html` (deux établis, programmation selon l'établi), `crt.js` (images RGBA directes) ;
  `modules/circuit_lab/examples/lune16.asm`, `lab.py` ; `tests/circuit_lab/c16_check.js`, `test_module.py`.
- **Décisions :** la ROM de démarrage du module son (microcode du fabricant) n'est pas incluse ; son protocole public
  de chargement est reproduit en JavaScript. Interpolation du DSP calculée (cubique), pas de table copiée. Le module
  son est rattrapé à chaque accès à ses ports et à chaque fin de ligne.
- **En cours :** modes vidéo autres que le mode 1 (écrits, à essayer sur des programmes de test), écho du DSP,
  cartouches à coprocesseur ; son à écouter au casque ; téléviseur « Grand écran » avec la console 16 bits.

## 2026-11-24 — Hub : charte des studios, fenêtre à part, icône AetherTwin

- **Agent :** Cloud
- **Demande d'Ov3rLoRd :** harmoniser tout le Hub avec la charte du studio audio, lancer le Hub dans sa propre fenêtre
  plutôt que dans un onglet, avec l'icône d'AetherTwin. WoW Assistant garde sa charte (style du jeu).
- **Fichiers :** `core/web/dashboard.css` (palette et composants des studios), `dashboard.html` (barre de marque,
  bouton de thème), `dashboard.js` (thème), `dev.css` ; `core/app_window.py` (fenêtre d'application, identité
  Windows et icône), `core/hub_window.py`, `core/daemon.py` (`--open` ouvre la fenêtre) ; `core/api.py` (PNG, ICO,
  `/favicon.ico`) ; `core/web/logo.ico`, `logo-256.png`, `logo-32.png` (rendus depuis `logo.svg`) ; lien d'icône
  PNG dans toutes les pages ; fenêtres des studios et ateliers (`modules/*/app.py`) ; `scripts/setup.ps1`
  (icône du raccourci) ; `Lancer AetherTwin.bat` ; `tests/test_hub_window.py`.
- **Décision :** une fenêtre « --app » de Chromium se range sous l'icône du navigateur ; on lui donne sa propre
  identité Windows (AppUserModelID `AetherTwin.Hub`, icône de relance) et on pose l'icône sur la fenêtre.
- **À faire de ton côté :** relancer `Installer AetherTwin.bat -Shortcut` pour que le raccourci du bureau prenne
  l'icône.

## 2026-11-25 — atelier circuits : banc logique et microcontrôleurs

- **Agent :** Cloud
- **Demande d'Ov3rLoRd :** remplacer l'onglet « Banc logique et microcontrôleurs : en cours » par les deux établis
  annoncés ; garder les onglets de l'atelier sur une ligne dans le Hub ; mettre à jour le sous-titre du Hub.
- **Fichiers :** `core/web/logic_sim.js` (simulateur), `logic_app.js` (éditeur, chronogramme) ; `mcu_asm.js`
  (assembleurs AVR et Thumb), `mcu_avr.js` (cœur AVR), `mcu_rp2040.js` (cœur RP2040), `mcu_board.js` (cartes, écran
  LCD), `mcu_examples.js`, `mcu_app.js` (onglet) ; `circuit_app.html`, `circuit_app.css`, `circuit_app.js` (onglets
  courts, pleine largeur sans téléviseur) ; `dashboard.html` (sous-titre) ; `modules/circuit_lab` (manifeste, notes,
  README) ; `tests/circuit_lab/logic_check.js`, `mcu_check.js`, `test_module.py`.
- **Décisions :** le programme du RP2040 est chargé en SRAM comme par un débogueur (pas de ROM de démarrage ni de
  flash externe à simuler) ; les blocs IO_BANK0, PADS_BANK0 et TIMER démarrent en reset comme sur la puce, avec un
  diagnostic si on oublie de les libérer. La luminosité des LED est mesurée sur le temps passé à 1, pour que la MLI
  et le multiplexage se voient.
- **En cours :** second cœur, interruptions, PIO, UART, ADC et PWM du RP2040 ; minuteries 1 et 2, UART et ADC de
  l'AVR.

## 2026-11-25 — J9 : dossier de candidature et archive installable

- **Agent :** Cloud
- **Demande d'Ov3rLoRd :** préparer les documents de candidature et une version déployable sur une installation
  neuve, à refaire facilement après chaque ajout.
- **Fichiers :** `README.md` (version finale), `docs/HARDWARE_FIT.md`, `docs/DEMO_SCRIPT.md`,
  `docs/CANDIDATURE.md`, `docs/RELEASE.md`, `research/overlord_notes.md`, `scripts/build_release.py`,
  `tests/test_build_release.py`, `scripts/gen_architecture_map.py`, `tests/test_architecture_map.py`,
  `modules/voice/convert.py`, `tests/voice/test_convert.py`, `PROJECT_STATUS.md`, `ARCHITECTURE_MAP.md`.
- **Documents :** écrits uniquement d'après les mesures et statuts déjà consignés ; ce qui manque porte un
  marqueur `[À COMPLÉTER PAR Ov3rLoRd : …]` (adresse du dépôt, vidéo, questionnaire Ov3rLoRd).
- **Archive :** `scripts/build_release.py` fait un `git archive` du commit, refuse secrets, chemins personnels,
  prompt privé, `config/local.yaml` et poids de modèles, ajoute `RELEASE.txt` et l'empreinte SHA-256.
  `--verify` installe l'archive à neuf **hors du dépôt** (`%TEMP%\AetherTwin-verify`) avec `setup.ps1`, puis
  lance toute la suite dans la copie installée.
- **Ce que la vérification à neuf a trouvé (corrigé) :**
  1. `tests/voice/test_convert.py` importait PyTorch au chargement : sans `-Gpu`, toute la collecte des tests
     s'arrêtait (la CI Ubuntu aurait échoué de même). Import déplacé dans le test, sauté sans PyTorch.
  2. Sans PyTorch, la conversion de voix plantait (`ModuleNotFoundError`) au lieu du message clair prévu :
     `convert()` vérifie maintenant PyTorch et les poids avant d'importer PyTorch.
  3. Vérifiée dans `dist/`, la copie voyait le dépôt parent par `git check-ignore` : la carte d'architecture y
     semblait périmée. La vérification se fait hors du dépôt ; la carte n'interroge Git que si le projet a son
     propre `.git` ; son test de fraîcheur est sauté dans une copie sans Git.
- **Tests :** `ruff check .` propre ; `pytest` (venv de développement) : 1 102 réussis, 5 sautés ; copie
  installée à neuf : voir la ligne de l'archive dans `PROJECT_STATUS.md`.
- **Décisions :** aucune branche `concours`, aucun tag, aucun push : gestes d'Ov3rLoRd (`docs/CANDIDATURE.md` §6).

## 2026-11-25 — J9 : boîte d'erreur .NET à la fermeture des widgets web

- **Agent :** Cloud
- **Demande d'Ov3rLoRd :** plusieurs boîtes « Microsoft .NET Framework — CoreWebView2Controller members cannot be
  accessed after the WebView2 control is disposed » depuis la veille ; corriger.
- **Cause :** le processus `webhost.py` (pywebview, WebView2) détruisait sa fenêtre alors qu'elle était encore
  rattachée à la fenêtre de l'appli (vue 3D incrustée). Un déplacement ou redimensionnement pendant la fermeture
  faisait prévenir un moteur WebView2 déjà détruit ; sans gestionnaire, WinForms ouvrait sa boîte. Seul ce
  petit processus était touché, déjà en train de se fermer.
- **Fichiers :** `modules/gaming_hud/app/webhost.py`, `tests/gaming_hud/test_webhost_close.py`,
  `ARCHITECTURE_MAP.md`.
- **Correctif :** avant `destroy()`, la fenêtre est masquée et détachée (`SetParent` à rien), seulement si elle
  appartient à ce processus ; un gestionnaire `Application.ThreadException` est posé sur le fil d'affichage de
  pywebview (le gestionnaire WinForms vaut pour un seul fil) : une erreur .NET y devient une ligne sur stderr.
- **Tests :** essai réel (Python 3.11, pywebview, WebView2) : gestionnaire posé, erreur volontaire sur le fil
  d'affichage écrite sur stderr sans boîte, détachement fait, fenêtre d'un autre programme ignorée. Non
  reproduit : la course exacte de la fermeture pendant un déplacement (aléatoire). `ruff check .` propre ;
  `pytest` complet vert (code de sortie 0).

## 2026-11-25 — J9 : retours d'Ov3rLoRd après une installation neuve

- **Agent :** Cloud
- **Demande d'Ov3rLoRd :** après avoir installé l'archive sur une autre partition Windows (« pour AetherTwin tout
  est ok »), une série d'ajustements avant le dépôt de la candidature.
- **Fichiers :** `scripts/setup.ps1`, `Installer AetherTwin.bat`, `core/setup_jobs.py` (nouveau), `core/api.py`,
  `core/hardware/system_info.py`, `core/web/dashboard.html`, `dashboard.js`, `dashboard.css`, `system.js`,
  `system.css`, `dev.css`, `deps.js` (nouveau), `segnet.css` (nouveau), `circuit_app.html`, `circuit_app.css`,
  `audio_app.js`, `audio_app.css`, tests `tests/core/test_setup_jobs.py` et `test_dashboard.py`, documents.
- **Fait :**
  1. Installation : `Installer AetherTwin.bat` passe `-Ask` ; à la fin, une fenêtre propose les raccourcis du
     bureau « AetherTwin » (logo) et « WoW Assistant ». `-Shortcut` les crée sans question ; `--verify` n'affiche
     pas la fenêtre.
  2. Onglets : Accueil › Vue d'ensemble reçoit Performance et Lecteurs, Système reçoit Périphériques ; Jeu sur une
     seule page ; Connaissances devient un sous-onglet du Professeur (l'ancien lien `#connaissances` y mène) ;
     « Studio » devient « Studio image », « Éther » devient « AetherTwin I&F Hommage ». Pages jusqu'à 1 680 px,
     sections côte à côte quand elles s'y prêtent. Changer l'adresse `#onglet` change d'onglet.
  3. Studio image : module « Hand & Foot SegNet », un sous-onglet par modèle avec sa fiche (chiffres, données,
     limites, licence des poids) et ses liens GitHub et Hugging Face, lus le 25/11 ; poids et dépendances
     installables depuis la page (liste fermée de tâches côté Hub : `/setup/dependencies`, `/setup/run`) ;
     outil de masque en trois étapes, réglé sur le modèle du sous-onglet.
  4. Outils ASUS : lien de la page officielle de chaque outil (« Télécharger » s'il manque). GPU Tweak III (et
     son moniteur, GPU-Z ASUS) : page ASUS donnée par Ov3rLoRd ; GPU-Z : site qui refuse les robots, adresse non
     vérifiée par la page elle-même.
  5. Développement : sous-onglet « Dépendances » (Python, Git, Ollama, Claude Code, Windows Terminal, Hermes Agent,
     OmniRoute, faster-whisper) ; le violet de Claude Code devient l'orange du Hub.
  6. AetherTwin I&F Hommage : bandeau de dédicace à la mémoire d'Inoue et de Fuma, scène à gauche et journal à
     droite sur grand écran, touches présentées en touches de clavier.
  7. Atelier circuits : les onglets gardent leur largeur, le message d'état se raccourcit à la place.
  8. Studio audio : chaque valeur du panneau d'instrument et des effets se tape au clavier (Entrée pour appliquer,
     Échap pour annuler ; unité affichée par défaut, ms, s, k ou % acceptés), colonne élargie.
- **Tests :** `ruff check .` propre ; `pytest` complet vert (code de sortie 0) ; vérification visuelle sur un Hub de test (port 5760) : Studio image, Accueil,
  Jeu, Outils ASUS, Dépendances, Hommage, atelier circuits à 1 150 px, saisie audio.
- **Non essayé en réel :** la fenêtre des raccourcis, l'installation des poids et de PyTorch depuis la page.

## 2026-11-25 — J9 : essais réels des ajouts du jour sur une installation neuve

- **Agent :** Cloud
- **Demande d'Ov3rLoRd :** finir les deux essais restants (fenêtre des raccourcis ; poids et PyTorch depuis la page).
- **Fichiers :** `scripts/setup.ps1` (`-Desktop` pour les essais, chemin du raccourci WoW corrigé),
  `tests/test_repo_hygiene.py` (aucun caractère de contrôle dans les scripts et pages),
  `core/hardware/system_info.py` (lien de GPU Tweak III donné par Ov3rLoRd), `PROJECT_STATUS.md`.
- **Essai 1, fenêtre des raccourcis :** archive installée à neuf, `setup.ps1 -Ask -Desktop <dossier d'essai>`, la
  vraie fenêtre de Windows reçoit « Oui » au clavier. Premier essai : seul « AetherTwin » créé, `setup.ps1` en
  erreur (`ArgumentException` sur `TargetPath`) : le chemin `…\gaming_hud\app\…` contenait un caractère BEL
  (« \a » interprété lors d'une modification par script). Corrigé, test ajouté (il échoue sur l'ancienne
  version). Second essai sur l'archive `9c456af` : les deux raccourcis, cible, dossier de travail et logo justes.
- **Essai 2, depuis la page Studio image (Hub de la copie installée, port 5760) :** « Installer » des dépendances
  (clic dans la page) et des deux poids (même requête que les boutons) ; PyTorch 2.11 CUDA visible, poids complets
  (374 979 240 octets chacun) ; après redémarrage du Hub, `simulation: false` et segmentation réelle des deux
  modèles sur une image du dépôt (boîte arbitraire : la qualité du masque n'est pas jugée ici).
- **Tests :** la vérification de l'archive a d'abord échoué sur le nouveau test : ce journal contenait lui-même
  deux caractères BEL (même piège). Corrigé ; `pytest` complet vert ensuite ; copies d'essai supprimées.

## 2026-11-25 — J9 : retours du soir, MCP pour OBS, intro de la vidéo

- **Agent :** Cloud
- **Demandes d'Ov3rLoRd :** supprimer les anciennes archives ; ouvrir le Hub sur Accueil › Vue d'ensemble au
  redémarrage ; noter la seconde RTX 5060 Ti (achetée), l'apport d'une carte de 32 Go pour l'image et la vidéo
  (ComfyUI) et le reste de la plateforme (carte mère, processeur, 64 à 128 Go de RAM) ; un MCP pour OBS ; une
  vidéo du logo (partie 1 de la vidéo) à mettre en ligne.
- **Fichiers :** `core/web/dashboard.js` (onglet de départ), `tests/core/test_dashboard.py`, `docs/HARDWARE_FIT.md`
  (§1, §4, nouveau §4 bis, §5), `docs/CANDIDATURE.md`, `README.md`, `modules/gaming_hud/obs_control.py`,
  `modules/gaming_hud/obs_mcp.py`, `tests/gaming_hud/test_obs_control.py`, `PROJECT_STATUS.md`.
- **Décisions :** le MCP d'OBS n'a aucun outil de diffusion (enregistrer oui, diffuser non) ; il ne se connecte
  qu'à 127.0.0.1 ; les captures et enregistrements vont dans un seul dossier (`AETHERTWIN_OBS_OUT`, sinon
  `cache/obs`) ; le mot de passe vient de `OBS_WEBSOCKET_PASSWORD` ou des réglages locaux d'OBS.
- **Vidéo :** intro de 8 s (logo, titre, accroche) faite dans EffectCraft, rendue en H.264 1080p hors du dépôt.
  YouTube ne permet pas de remplacer le fichier d'une vidéo en gardant son lien (aide officielle de YouTube).
- **Tests :** `ruff check .` propre ; tests du tableau de bord et d'OBS verts ; suite complète lancée avant le commit.

## 2026-11-25 — J9 : textes du formulaire Gleam

- **Agent :** Cloud
- **Demande d'Ov3rLoRd :** les champs à remplir du formulaire du concours (capture de la page Gleam).
- **Fichiers :** `docs/CANDIDATURE.md` (§1 bis : un texte par champ, limites de mots comptées ; catégorie High-End),
  `CLAUDE.md` (nom de la catégorie).
- **Constats sur la page :** catégories AI Entry, Developer, High-End ; en High-End, dépôt GitHub et démo
  téléchargeable obligatoires, vidéo optionnelle (non répertoriée acceptée). Le règlement dit clôture le 25/11 à
  23 h 59 CET ; le compte à rebours du formulaire va jusqu'au 06/12/2026 à 23 h 59 CET.
- **Tests :** test d'hygiène vert (documents seulement).

## 2026-11-25 — J9 : réponses d'Ov3rLoRd, OBS réel, préparation du gel

- **Agent :** Cloud
- **Demande d'Ov3rLoRd :** remplir les documents avec ses réponses, noter que le projet a pu évoluer si la date de
  clôture était erronée, activer le serveur WebSocket d'OBS, puis créer le dépôt, pousser, publier la Release, et
  finir par la vidéo. Feu vert donné pour le push et la Release.
- **Fichiers :** `research/overlord_notes.md` (dates, chiffres publiés des modèles, archives non consultées),
  `README.md` (état soumis = tag), `docs/CANDIDATURE.md` (dépôt, Release, note sur la date), `docs/DEMO_SCRIPT.md`,
  `PROJECT_STATUS.md`.
- **OBS :** serveur WebSocket activé dans les réglages d'OBS (copie de l'ancien fichier gardée à côté) ; le MCP
  `aethertwin-obs` lit l'état du vrai OBS 32.2.2 avec authentification.
- **Tests :** voir la vérification de l'archive du gel.

## 2026-11-25 — J9 : vidéo de présentation

- **Agent :** Cloud
- **Demande d'Ov3rLoRd :** finir par la vidéo : tournage OBS sur l'écran libre, montage avec les outils ArtCraft,
  voix off par IA (il enregistrera la sienne pour comparer). Musique libre ou aucune ; publication non répertoriée.
- **Fait :** 10 plans enregistrés par OBS via le MCP `aethertwin-obs` (le plan Scantrad refait avec une vraie
  traduction de la page de test) ; voix Piper ; montage EffectCraft (cadrages zoomés, sous-titres, bandeau sur la
  coupe du chargement du modèle, carton final) ; rendu H.264 1080p de 108 s, hors du dépôt.
- **CI :** GitHub Actions verte sur `f961442` (Windows).
- **Tests :** aucun code modifié ; rendu vérifié sur une planche d'images, durée et piste son contrôlées.

## 2026-11-26 — Revue jury

- Revue jury réalisée, rapport dans `docs/REVUE_JURY.md`, aucune modification du code.

- Réponses d'Ov3rLoRd versées dans `docs/REVUE_JURY.md` (§ 8) : relais réel le 25/11 (README et `PROJECT_STATUS.md` alignés), modules annexes (`pixel_studio`, `circuit_lab`, `artcraft`) sortis du tableau principal du README. Aucune modification du code.

## 2026-11-27 — Suites de la revue jury : Inoue par carte et RAM, Accueil « État de charge »

- Mesure de la RAM (Hub lancé) : démon 436 Mo, module lancé 62 Mo, chaque module 10 à 36 Mo au chargement,
  PyTorch 346 Mo puis 467 Mo avec CUDA par processus. Le gros consommateur du poste était `effectcraft-cli`
  (21,7 Go), resté ouvert après le montage vidéo.
- `core/guardians/inoue.py` : demandes « une seule carte » (`single_card`, carte choisie renvoyée dans
  `Decision.device`), RAM (`ram_gb`, réserve de 10 %, 2 Go au moins, mesure `psutil`), file avec raison et
  date, historique des 20 dernières décisions ; raisons en français (virgule décimale).
- `core/module_api.py` : champs `ram_gb`, `single_card`, `gpu_commands` du manifeste.
- `core/daemon.py` : RAM et carte demandées à l'activation (`CUDA_VISIBLE_DEVICES`, `CUDA_DEVICE_ORDER=PCI_BUS_ID`) ;
  commandes GPU arbitrées par Inoue (attente 120 s au plus, place rendue après) ; `os_label()` reconnaît
  Windows 11 (build ≥ 22000). `mangastudio` : `segment` déclare 3 Go et suit la carte choisie.
- `core/llm_router.py` : attente de la vraie libération après `keep_alive: 0` (`/api/ps`) ; une seule nouvelle
  tentative si le moteur d'Ollama plante au chargement. Constat réel : Ollama 0.40.18 plantait au chargement
  de `qwen3-27b` même sur cartes vides (4/4, `llama-server.exe`, `ggml-base.dll` / `ucrtbase.dll`).
- Accueil : panneau « État de charge » (jauges par carte et RAM, état global, file, décisions). Vérifié dans
  le navigateur sur un Hub d'aperçu (port 5761), thèmes sombre et clair.
- `scripts/contention_demo.py` + `docs/HARDWARE_FIT.md` : débits (29,6 / 132,9 / 82,1 jetons/s), contention
  des 26 et 27/11, RAM.
- Atelier circuits : `nes_*.js` renommés `c8_*.js` ; plus de nom de console commerciale dans `PROJECT_STATUS.md`.
- Documents : `PROJECT_STATUS.md` (relais réel, gel fait, nouvelles briques), `AGENT_HANDOFF.md` (27/11),
  README (visite en 5 minutes, Battle.net, CI du tag, Windows 11).
- Tests : 1 143 réussis, 4 sautés ; `ruff` propre. Non fait : CI Ubuntu (pas de Linux ni de journaux CI ici).

## 2026-11-28 — preuve de contention refaite

- `scripts/contention_demo.py` : l'occupant remplit et fait travailler sa mémoire (un occupant inactif est déplacé
  vers la RAM par le pilote de Windows, ce qui faussait l'essai) ; le rapport note ce qu'Ollama garde en mémoire
  avant l'étape avec le Hub.
- Résultat (Ollama 0.40.19) : Ollama seul ne plante plus mais tombe à 1,6 et 6,8 tok/s ; le Hub met en file en
  0,12 s puis sert en 16,4 s une fois la place libérée. Détails dans `docs/HARDWARE_FIT.md`.
- WoW Assistant plantait au lancement depuis le Hub (violation d'accès dans `python311.dll`, journal d'applications
  de Windows) sans laisser de trace : le Hub lance désormais l'application avec `-X faulthandler` et sa sortie dans
  `logs/app_gaming_hud.log`, et annonce une fin non demandée (code, journal) dans le tableau de bord. Cause à lire
  dans ce journal au prochain plantage.
- WoW Assistant : fenêtre redimensionnable (l'interface se recalcule, minimum 1440 × 820) et onglets déplaçables
  avec Ctrl + glisser (ordre enregistré).
- Variante `qwen3-coder:30b-a3b-64k` vérifiée : 14,8 s de chargement, contexte 65 536, 21,9 Go en VRAM, 133,5 tok/s.
- **Cause du plantage de WoW Assistant trouvée et corrigée** : `Window.from_display_module()` créait un objet
  temporaire ; pygame 2.6.1 garde son adresse dans la fenêtre SDL et la donne aux événements de fenêtre après sa
  libération (reproduit : `event.window` devenu un `float`). Les compteurs de références étaient faussés et l'appli
  plantait au hasard dans `python311.dll` (journal de Windows : depuis le 23/11). L'objet est désormais gardé
  (`UI.app_sdl_window`). Vérifié : 0 plantage sur 8 lancements, contre 3 sur 7 avant.
- WoW Assistant s'arrêtait au survol d'un onglet : l'infobulle ajoutée le jour même était une chaîne au lieu de
  `{"rows": …}` (lu dans `logs/app_gaming_hud.log`). Corrigé, et un test survole les infobulles de chaque onglet.
- Console du Hub : le lanceur se relance réduit et se ferme seul à l'arrêt du Hub (reste ouvert sur une erreur) ;
  fermer la fenêtre du Hub demande confirmation (boîte Windows Oui / Non ; Non rouvre la fenêtre) puis l'arrête
  (`core/hub_window.py`, sauf `--keep-hub`). Raccourci du bureau : « réduit ».
- WoW Assistant, onglet Personnage : hauteurs des panneaux calculées selon leur contenu à chaque image (espace en
  trop partagé, ou réparti selon ce qui manque) ; barres des métiers et colonnes des quêtes à la largeur du panneau ;
  pseudo centré. En-tête « WoW Assistant - AetherTwin » avec le logo et la charte du Hub (Twin en dégradé).
- WoW Assistant, en-tête : « WoW » en lettres d'or dessinées par le code (police à empattements, dégradé à reflet,
  contour et ombre ; aucune image du jeu), « Assistant » en dégradé comme « Twin ». Niveau · classe et
  race · faction · royaume centrés sous le pseudo.
- WoW Assistant, style « premium » (appli et overlay) : titres des panneaux, bandeaux et onglets en lettres d'or
  (police à empattements, dégradé, contour, ombre), cadres à liseré bronze en dégradé, coins ornés, ombre douce
  (pas en overlay : elle ferait un halo magenta), boutons en dégradé, réduire / fermer en rouge. Barre d'onglets
  toujours dans la fenêtre, état de la synchro raccourci avant le titre (texte entier au survol), panneau
  Personnage et widget Personnage centrés. Tests : onglets et en-tête sans chevauchement, cadre d'overlay opaque.
- CI sous Ubuntu (28/11) : Ubuntu 26.04 installée sous WSL, Python 3.11 par `uv`, dépôt cloné à part. 11 échecs
  corrigés : le bus coupe vraiment ses connexions (`shutdown` avant `close` : sous Linux, `close` seul ne réveille
  pas la lecture en cours et l'autre bout ne voit rien), `system_info` ne demande `num_handles` que sous Windows et
  `os.startfile` échoue proprement ailleurs, libellé d'emplacement ajusté à sa case (police plus large), carte
  d'architecture triée comme sous Windows, tests écrits pour Windows rendus portables ou sautés. `ubuntu-latest`
  ajouté à la CI. CI Windows rouge du 28/11 : carte d'architecture périmée, verte depuis 451c497.
- Ubuntu pour les agents (28/11) : module `linux_wsl`, serveur MCP `aethertwin_linux` (état, commande bash,
  lecture, écriture dans le dossier personnel), section « Ubuntu (WSL) » de l'onglet Outils (état, journal,
  bouton « Brancher sur Hermes »). Utilisateur normal, jamais root, durée bornée côté Linux, journal de chaque
  action. Arguments passés par `wsl.exe --exec` : sans lui, `$1` arrivait vide (développé par le shell de la
  distribution). 17 tests, dont les scripts bash essayés pour de vrai sous Linux.
- Claude Code local reçoit aussi `aethertwin_linux` (28/11, demandé par Ov3rLoRd) : le lanceur de l'onglet
  Développement l'ajoute à sa configuration MCP quand WSL est là. Essai réel : qwen3-coder 30b lance une
  commande dans Ubuntu par le MCP et répond juste (18 s).
- Inoue par carte, essai réel (29/11) : HandSegNet (PyTorch) lancé par un Hub de test pendant qu'un autre
  programme occupe les cartes. Carte 1 occupée → carte 0 choisie ; deux cartes pleines → en file, puis accordé
  quand la place revient. `core/scheduler.py` retiré (aucun module ne s'en servait ; la file d'Inoue fait ce
  travail), décision d'Ov3rLoRd. Ses tests partent avec lui, ceux du bus restent (`tests/core/test_bus.py`).
- Fenêtres et interface générée (29/11) : le Hub voit les fenêtres ouvertes (Win32 direct) et active les modules
  par leurs déclencheurs `windows` (WoW Assistant : « World of Warcraft ») ; les modules décrivent leur interface
  (`widget_schema` : textes, jauges, listes, boutons), validée par `core/widget_schema.py` et affichée sur
  l'Accueil (« Modules actifs »). Essai réel : fenêtre ouverte → module actif et carte en 3 s, fermée → arrêt.
- Addon HermesAssistant 2.0 (29/11, demande d'Ov3rLoRd : nos propres outils en jeu à la place des addons tiers,
  toutes versions sauf « Retail seul ») : `Theme.lua` (style premium : Morpheus doré, liseré et coins dorés),
  `Minimap.lua` (logo AetherTwin déplaçable autour de la minicarte, menu), `Notebook.lua` (carnet des rencontres :
  livre en vieux papier, clic droit sur les portraits, alertes groupe / champ de bataille, infobulles),
  `Waypoint.lua` (flèche GPS, file de points), `Auction.lua` (scan complet de l'HV, prix dans les infobulles),
  `Meter.lua` (compteur : journal de combat sur Classic, `C_DamageMeter` lu après le combat là où le journal est
  interdit). Socle : espace de noms partagé, version du jeu détectée, `.toc` pour 11509 / 20506 / 50504 / 120105 /
  16001, seconde variable `HermesAssistantDB` (compte). Textures dessinées par `scripts/gen_addon_media.py` (le
  livre : première version gardée, Ov3rLoRd a préféré son rendu aux essais « photo »). Appli : `addon_account.py`
  (carnet gardé hors de l'instantané partagé), source de prix « Hermes (addon) » dans `Market`, 4 outils MCP
  (`wow_players`, `wow_auction_prices`, `wow_waypoints`, `wow_damage_meter`). Questie : jamais copié, lu en jeu
  s'il est installé. Corrigé en route : `try` ne rend que 8 valeurs (l'identifiant d'objet de l'HV est la 17e,
  la classe du tableau des scores la 9e) → `NS.tryAll` ; trous dans `table.concat` de la fiche. Tests : 37 Lua
  (7 fichiers sur 5 versions simulées) + 5 côté appli. **Jamais lancé dans WoW** : essais 73 à 76.

## 2026-11-29 14:11 — Addon 2.0 : livre du carnet, quêtes, GPS lié, parcours, panneau HV

- **Agent :** Cloud
- **Fichiers :** `modules/gaming_hud/addon/HermesAssistant/` (`Notebook.lua` livre refait, `Quests.lua`,
  `Guides.lua`, `AuctionPanel.lua` nouveaux, `Waypoint.lua`, `Auction.lua`, `HermesAssistant.lua`, `.toc`,
  textures `divider` et `ribbon`), `scripts/gen_addon_media.py`, `tests/gaming_hud/test_addon_modules.py`,
  `modules/gaming_hud/addon/README.md`, `PROJECT_STATUS.md`.
- **Raison :** demande d'Ov3rLoRd : carnet présenté comme un livre (sommaire Factions / Races / Classes, liste
  alphabétique paginée, double page du joueur, recherche rapide ; navigation par les deux coins de page seulement,
  « Chercher » retiré à sa demande) ; notre propre assistant de quêtes (sans code ni données de Questie), GPS lié
  par défaut ; base des parcours optimisés (gratuits, à écrire plus tard) ; même démarche pour l'hôtel des ventes.
- **Décisions :** base de quêtes apprise en jouant (donneur, rendu, positions d'objectifs), paquets de données
  enregistrables plus tard ; GPS : vos points > parcours > quête ; aucun identifiant de quête inventé dans le
  parcours d'exemple. `NS.tryAll` compte les valeurs avec `select("#")` (les trous coupaient la liste sans
  `table.maxn`).
- **Tests :** Lua (lupa) : apprentissage d'une quête, repères carte/minicarte, bulle des monstres, GPS automatique,
  parcours (avance seule, enregistreur), panneau HV (stratégies, sacs, liste d'achats). Essai en jeu : lignes 73 à
  78 de PROJECT_STATUS, à faire.

## 2026-11-29 14:37 — Addon 2.0 : analyse du combat, mode Raid, fenêtres redimensionnables

- **Agent :** Cloud
- **Fichiers :** `Meter.lua` (réécrit), `MeterDetail.lua` (nouveau), `Theme.lua` (boutons, `T.Resizable`),
  `Notebook.lua`, `Guides.lua`, `AuctionPanel.lua`, `.toc`, `app/addon_account.py`, `app/hermes_mcp.py`, tests,
  `addon/README.md`, `PROJECT_STATUS.md`.
- **Raison :** retours d'Ov3rLoRd en jeu : boutons du compteur plus visibles, un second clic ne doit rien basculer,
  « Réinitialiser » au lieu de « Zéro », fenêtres redimensionnables (Ctrl + clic sur un bord), analyse complète par
  joueur (camembert, sorts triés avec utilisations / ratés / parés / esquivés, rapport, cycle en partition avec les
  icônes, export) et sauvegarde permanente en mode Raid.
- **Décisions :** Retail : détail par sort via `C_DamageMeter.GetCombatSessionSourceFromID` (champ `combatSpells`,
  documenté sur warcraft.wiki.gg), cycle via `UNIT_SPELLCAST_SUCCEEDED` (dédoublonné par castGUID, valeurs secrètes
  ignorées) ; ratés / parés / esquivés non disponibles sur Retail, affichés « — ». Camembert dessiné avec des
  traits (`CreateLine`), sans texture. Hors mode Raid, détail limité aux 5 derniers combats (taille du fichier).
- **Tests :** Lua (lupa) : sorts, ratés, cycle, fenêtre d'analyse (4 onglets), boutons radio, mode Raid (30 combats
  gardés), lecture Retail par sort ; appli : combats du mode Raid et sorts lus par l'agent. Essai en jeu : ligne 79.

## 2026-11-29 15:02 — Addon 2.0 : sommaire filtrant, Suivant, blason, boutons arrondis

- **Agent :** Cloud
- **Fichiers :** `Notebook.lua`, `Theme.lua` (`T.Button` arrondi en trois morceaux, `T.CloseButton` rond avec
  contour), `Meter.lua` (boutons répartis), `AuctionPanel.lua`, `MeterDetail.lua`, `scripts/gen_addon_media.py`
  (`btn`, `btnedge`, `round`, `ring`, `cross`), tests, `addon/README.md`, `PROJECT_STATUS.md`.
- **Raison :** retours d'Ov3rLoRd en jeu : flèche et pied-de-mouche affichés en carrés, croix de fermeture au contour
  de la couleur de la fenêtre, trois chapitres ouverts qui filtrent la page de droite, interlignes de la fiche, deux
  présentations du blason, « Suivant » et page de fin, boutons du compteur répartis et arrondis.
- **Décisions :** caractères hors Latin-1 retirés des textes affichés (→, ¶, ★, −) ; « Précédent » / « Suivant »
  suivent la liste filtrée, plus d'historique ; blason réglable (`settings.crestStyle`). Cuir et coutures : quatre
  propositions montrées (aperçus hors dépôt), `book.tga` inchangé en attendant le choix.
- **Tests :** Lua (lupa) : filtres par chapitre (ou / et), molette, Suivant / Précédent, page de fin, retour aux
  chapitres, blason, textures. Essai en jeu : ligne 80, à faire.

## 2026-11-29 18:40 — Carnet, métal, pièces, réputations, jouets, Équipement et Personnage

- **Agent :** Cloud
- **Fichiers :**
  - Addon : `Notebook.lua` (3 cuirs au choix, icône « Chapitres », correction Notebook.lua:667), `Theme.lua`, `Minimap.lua`,
    `Waypoint.lua` (métal or / bronze / argent), médias `book_sellier|patine|bordeaux.tga` (`book.tga` retiré),
    `scripts/addon_leather.py`, `scripts/gen_addon_media.py`.
  - Appli : `ui.py` (texte sélectionnable et copiable, métal, médaillon, pièces dessinées), `widgets.py` et
    `widgets_builtin.py` (barre à médaillon redimensionnable, Équipement qui suit la fenêtre, portrait du Personnage,
    indice « carnet = wow_players »), `tabs_data.py` (réputations repliables par extension, écussons, emblèmes, icônes
    des monnaies, montants des statistiques), `tabs_market.py` (rentabilité en colonnes et pièces),
    `tabs_collections.py` et `wowhead.py` (effets et texte d'ambiance des jouets et objets d'héritage), `bnet.py`
    (portrait), `theme.py`, `webwidget.py` (Open WebUI sur 127.0.0.1:8080), `hermes_bridge.py`, `hermes_mcp.py`,
    skill `wow-coach`, `requirements.txt` (pywebview, Windows).
- **Raison :** retours d'Ov3rLoRd du 29/11 : erreur Lua, cuirs, métal, barre d'outils, Open WebUI, texte de Hermes,
  Hermes qui cherchait le carnet dans le bestiaire, codes de pièces bruts, jouets, réputations, HV, Équipement et
  Personnage.
- **Décisions :**
  - Écussons d'extension et emblèmes de faction dessinés ici (sigle, couleurs, initiales). Aucun logo officiel ni
    kit presse n'est copié dans le dépôt (droits). L'API du jeu ne donne pas d'icône pour la plupart des factions.
  - Textes des jouets : infobulle Wowhead dans la langue de l'appli, téléchargée en arrière-plan et gardée dans le
    cache local (hors dépôt).
  - Fenêtres de l'overlay : rendu Battle.net du personnage au centre de l'Équipement. La vue 3D reste dans l'appli,
    car elle ne s'incruste pas encore dans l'overlay.
  - Les fichiers CRLF de `app/` (stockés octet pour octet) avaient été réécrits en LF par les scripts de modification :
    remis en CRLF.
- **Tests :** ruff propre ; Windows : 1246 réussis, 8 ignorés (carte d'architecture régénérée). Ubuntu (WSL) : 1238 réussis,
  18 ignorés. Essais en jeu : lignes 81 à 84 ; 73 à 75 validées ; 76 à refaire.

## 2026-11-29 19:05 — CI Windows : profondeur d'affichage 32 bits

- **Agent :** Cloud
- **Fichiers :** `modules/gaming_hud/app/ui.py`.
- **Raison :** échec de la CI Windows sur 1188f3e (journal lu une fois connecté) : `test_hovering_tooltips_never_stops_the_app`,
  « no standard masks exist for given bitdepth with alpha ». Après un `set_mode` sans profondeur, le pilote sans
  affichage du runner peut prendre une profondeur sans alpha, et `pygame.Surface(..., SRCALPHA)` échoue.
- **Décision :** profondeur 32 bits demandée aux trois `set_mode` et à la surface des infobulles.
- **Tests :** ruff propre ; gaming_hud : 292 réussis sous Windows, 290 sous Ubuntu (WSL).

## 2026-11-29 19:40 — Icônes des mascottes, noms de transmoglyphe en français

- **Agent :** Cloud
- **Fichiers :** `wowhead.py` (`IconCache.set_locale`, paramètre `locale` des infobulles, un fichier de noms par langue,
  `resolvers` par type), `bnet.py` (`pet_icon_name`), `tabs_collections.py`, `ui.py`, tests.
- **Raison :** retour d'Ov3rLoRd : le codex des mascottes n'affichait aucune icône, et un objet de transmoglyphe cliqué
  montrait son nom anglais.
- **Constats :**
  - Le codex n'a jamais dessiné d'icône, seulement la pastille de la famille.
  - L'infobulle Wowhead « battle-pet » renvoie vers la fiche du PNJ, sans icône. L'icône vient donc de la fiche
    Battle.net de l'espèce. Sans Battle.net, la pastille reste.
  - Les noms lus sur Wowhead étaient demandés sans langue, donc en anglais. Ils sont maintenant demandés dans la
    langue de l'appli, gardés dans `display_names_fr.json`, et chargés pour les lignes visibles.
- **Tests :** ruff propre ; Windows : 1247 réussis, 8 ignorés ; Ubuntu (WSL) : 1237 réussis, 18 ignorés. Essai en jeu : ligne 85.

## 2026-11-29 20:30 — Icônes des monnaies, boutons d'en-tête partout, boutons du carnet

- **Agent :** Cloud
- **Fichiers :** `wowhead.py` (file des icônes : le plus récent d'abord), `config.py` (`ICON_RETRY_SECONDS` 600 → 120),
  `ui.py`, `Notebook.lua`, tests, `PROJECT_STATUS.md`.
- **Raison :** retours d'Ov3rLoRd :
  - monnaies sans icône alors que Wowhead en a ;
  - boutons « Mode overlay » / « Actualiser » / « Paramètres généraux » à garder sur tous les onglets ;
  - carnet : « Chapitres » en bouton texte avant la flèche, flèche suivante de la page 2 au bord droit.
- **Constats :** le téléchargement d'une icône de monnaie marche, aussi dans l'interface. La file était servie dans
  l'ordre d'arrivée, à 8 par seconde, derrière les mascottes et la transmoglyphe. Un échec bloquait en plus le nouvel
  essai pendant 10 min.
- **Décisions :**
  - La file sert d'abord ce qui est à l'écran : un objet redemandé passe en tête.
  - Le fil de téléchargement démarre et s'arrête sous le même verrou.
  - PROJECT_STATUS : ordre et validations d'Ov3rLoRd gardés. Seule correction : une colonne en trop sur la ligne 76.
- **Tests :** ruff propre ; Windows : 1248 réussis, 8 ignorés ; Ubuntu (WSL) : 1238 réussis, 18 ignorés. Essai : ligne 86.

## 2026-11-29 21:30 — Vue 3D du personnage dans l'overlay

- **Agent :** Cloud
- **Fichiers :**
  - `model3d.py` : un modèle par canal, `url(channel)`, `current(channel)`, `model.json?ch=`.
  - `web3d/viewer.html` : la page suit son canal.
  - `webwidget.py` : `extra_hosts`.
  - `widgets_builtin.py` : `equipment_3d`, bascule Image / 3D, erreur et « Réessayer ».
  - `main.py` : la fenêtre `perso3d` est masquée quand le widget ne la demande pas.
  - Tests.
- **Raison :** demande d'Ov3rLoRd : la vue 3D du personnage dans l'overlay, comme dans l'appli.
- **Décisions :**
  - L'overlay est une fenêtre à couleur-clé, où une vue web incrustée n'est pas fiable. La vue 3D y passe donc par le
    même mécanisme que les widgets web : processus isolé, fenêtre posée sur la zone transparente du widget Équipement,
    qui suit le widget et se masque avec lui (mode Focus, widget fermé, overlay caché).
  - Canal « overlay » séparé : la vue 3D de l'appli garde sa sélection (monture, transmoglyphe…).
  - Seul hôte autorisé en plus : 127.0.0.1, le serveur local de la vue 3D.
- **Vérifié en vrai :** la fenêtre s'ouvre à l'endroit demandé, affiche la page du canal overlay, puis se masque.
  Personnage en 3D dans l'overlay en jeu : essai 87.
- **Tests :** ruff propre ; Windows : 1250 réussis, 8 ignorés ; Ubuntu (WSL) : 1240 réussis, 18 ignorés.

## 2026-11-29 22:10 — Infobulles qui évitent la vue 3D

- **Agent :** Cloud
- **Fichiers :** `ui.py` (`_tip_clear_of_3d`), `widgets_builtin.py`, tests, `PROJECT_STATUS.md`.
- **Raison :** retour d'Ov3rLoRd : les infobulles des objets étaient cachées par la vue 3D, dans l'overlay comme dans
  l'appli.
- **Cause :** la vue 3D est une vraie fenêtre posée au-dessus. Tout ce que pygame dessine dessous, infobulles
  comprises, reste caché.
- **Décision :** une infobulle qui toucherait la vue 3D s'ouvre de l'autre côté de la souris, sinon à gauche ou à
  droite de la vue. Pour les emplacements de gauche, elle part donc vers la gauche.
- **Tests :** ruff propre ; Windows : 1251 réussis, 8 ignorés ; Ubuntu (WSL) : 1241 réussis, 18 ignorés. Essai : ligne 88.

## 2026-11-29 23:40 — Addon Aether Quest : quêtes, planificateur et parcours

- **Agent :** Cloud
- **Fichiers :**
  - nouveau dossier `modules/gaming_hud/addon/AetherQuest/` : `AetherQuest.toc`, `Core.lua`, `Data.lua`, `Planner.lua`,
    plus `Quests.lua` et `Guides.lua` déplacés depuis HermesAssistant ;
  - `HermesAssistant.lua` (`HermesAssistantNS`) et `HermesAssistant.toc` ;
  - `scripts/aetherquest_data.py` ;
  - `.gitignore`, `THIRD_PARTY.md`, `modules/gaming_hud/addon/README.md`, `PROJECT_STATUS.md` ;
  - tests : `tests/gaming_hud/test_addon_modules.py` et `tests/gaming_hud/test_aetherquest_data.py`.
- **Raison :** demande d'Ov3rLoRd : coder « l'addon type Questie » sous le nom Aether Quest, avec des parcours de montée
  de niveau optimisés. Données : la base apprise, plus un script local. Toutes les versions, avec l'optimisation
  propre à Retail.
- **Décisions :**
  - Addon séparé qui dépend de Hermes et partage son espace de noms. Le GPS de Hermes trouve toujours `NS.Quests` et
    `NS.Guides`, et `/ha quetes` comme `/ha parcours` marchent encore.
  - Au premier lancement, la base de Hermes est reprise dans `AetherQuestDB`, puis retirée de `HermesAssistantDB`.
  - Paquets en coordonnées du monde, convertis en jeu et gardés. Le script ne connaît que la position dans le monde, pas
    les cartes de l'interface.
  - Objectifs d'un paquet : une « zone » de points (apparitions regroupées par carrés de 60 m), sans lien à un objectif
    précis. Ce que le joueur apprend en jeu reste plus précis et passe devant.
  - Planificateur au plus proche voisin pondéré (rendre d'abord, pénalité de niveau, journal plein = finir). Sur Retail,
    il s'appuie en plus sur `C_QuestLine` et `C_QuestLog.GetNextWaypoint`.
  - Aucune donnée GPL dans le dépôt : `AetherQuest_Data/` est ignoré par git (testé), et les vidages des tests sont
    fictifs. Aucun vrai vidage n'a été téléchargé : il faut d'abord l'accord d'Ov3rLoRd.
- **Tests :** ruff propre ; Windows : 1263 réussis, 8 ignorés ; Ubuntu (WSL) : 1253 réussis, 18 ignorés. Essais en jeu : lignes 89 à 91.

## 2026-11-29 23:55 — Aether Quest : premier paquet réel (Classic), objets à rapporter

- **Agent :** Cloud
- **Fichiers :** `scripts/aetherquest_data.py`, `tests/gaming_hud/test_aetherquest_data.py`.
- **Raison :** accord d'Ov3rLoRd pour télécharger `ClassicDB_1_12_1_z2815.sql.gz` (cMaNGOS classic-db, GPL-3.0, 12,96 Mo,
  73 Mo décompressé), rangé hors du dépôt.
- **Corrections trouvées sur la vraie base :**
  - commentaires des colonnes (virgules, parenthèses) neutralisés avant de lire un CREATE TABLE ;
  - affichage final sans caractère que la console Windows (cp1252) refuse.
- **Ajout :** les objets à rapporter (`ReqItemId`) donnent aussi une zone d'objectifs. Ce sont les monstres (`LootId`) et
  coffres (type 3, `data1`) qui les font tomber, 6 au plus, les plus fortes chances d'abord. Sans cela, un parcours
  enchaînait « prendre » puis « rendre » sans passer par les objectifs.
- **Résultat (local, jamais publié) :** 4245 quêtes, 1823 PNJ, 81 parcours (43 Alliance, 38 Horde), 1802 quêtes
  avec une zone d'objectifs. Le fichier se compile ; l'addon `AetherQuest_Data` est copié dans Classic Era et Forever.
  La base n'a pas de traduction française : titres en anglais tant que le jeu ne les a pas appris.
- **Tests :** ruff propre ; tests du script et de l'addon verts.

## 2026-11-30 02:35 — Aether Quest : paquets TBC et Mists of Pandaria (SkyFire 5.4.8)

- **Agent :** Cloud
- **Fichiers :** `scripts/aetherquest_data.py`, `tests/gaming_hud/test_aetherquest_data.py`, `THIRD_PARTY.md`,
  `modules/gaming_hud/addon/README.md`, `PROJECT_STATUS.md`.
- **Raison :** demande d'Ov3rLoRd : générer Forever, TBC puis MoP Classic. Forever était déjà servi par le paquet
  Classic. Téléchargements acceptés, rangés hors du dépôt : `tbc-world-db.zip` (cMaNGOS tbc-db « latest » du
  29/11/2026, GPL-3.0, 65,2 Mo) et `SFDB_full_548_24.001_2024_09_04_Release.zip` (SkyFire 5.4.8 R24.001, GPL-3.0,
  27,3 Mo ; seul le .sql est lu, les .exe de l'archive ne sont pas lancés).
- **Ajout :** format SkyFire 5.4.8 : objectifs dans la table `quest_objective` (type 0 et 3 : PNJ, 2 : objet du
  décor, 1 : objet à rapporter, via le butin), niveau dans `Level`, clé `Id` de `locales_quest`. Faux vidage
  SkyFire dans les tests.
- **Décision :** pas de base RestedXP (produit payant, licence fermée) : ni lue ni copiée. Les parcours viennent de
  l'algorithme, plus tard d'une analyse par agent.
- **Résultat (local, jamais publié) :** TBC 6578 quêtes, 2867 PNJ, 117 parcours ; MoP 17250 quêtes, 3704 PNJ,
  164 parcours (Île Vagabonde 2–10, puis zones de Pandarie 85–90 pour les deux factions). Les deux fichiers se
  chargent sur faux jeu dans leur version et restent muets ailleurs. Pas de français dans ces bases : titres en
  anglais. Dossier `AetherQuest_Data` copié dans les 5 versions installées.
- **Tests :** ruff propre ; Windows 1265 réussis, 8 ignorés ; Ubuntu 1255 réussis, 18 ignorés.

## 2026-11-30 03:20 — Aether Quest : base apprise étanche aux paquets GPL, crédits des bases

- **Agent :** Cloud
- **Fichiers :** `modules/gaming_hud/addon/AetherQuest/Data.lua`, `Quests.lua`, `scripts/aetherquest_data.py`,
  `tests/gaming_hud/test_addon_modules.py`, `tests/gaming_hud/test_aetherquest_data.py`, `THIRD_PARTY.md`,
  `modules/gaming_hud/addon/README.md`.
- **Raison :** demandes d'Ov3rLoRd : bloquer dès maintenant toute donnée de paquet GPL dans la base apprise (en vue
  d'une base communautaire) et citer le travail des autres.
- **Étanchéité :** chaque table d'un paquet est marquée au chargement (`QD.Mark`, clés faibles) ; `QD.FromPack`
  reconnaît aussi `pack = true` et l'héritage par métatable (fiche fusionnée). `Q.Clean` retire tout cela de
  `questdb` et `guideDrafts` à `PLAYER_LOGOUT`, juste avant l'écriture d'AetherQuestDB ; l'écriture d'une fiche
  refuse une fiche de paquet. `Q.ExportLearned` : liste blanche, valeurs simples seulement, seule sortie prévue.
  Les parcours générés portent `pack = true`.
- **Crédits :** le script reconnaît la famille de la base (cMaNGOS, AzerothCore, SkyFire) et écrit nom, licence et
  adresse en tête du fichier et dans le paquet ; `/aq quetes` les affiche. THIRD_PARTY : adresses et licences.
- **Résultat (local) :** les 3 paquets régénérés se chargent sur faux jeu (33, 52, 78 ms avec le marquage) et sont
  recopiés, avec l'addon, dans les 5 versions installées.
- **Tests :** ruff propre ; Windows 1266 réussis, 8 ignorés ; Ubuntu 1256 réussis, 18 ignorés.

## 2026-11-30 — Messages des addons refaits, addon Orihime et son lien avec Hermes

- **Agent :** Cloud
- **Fichiers :** `modules/gaming_hud/addon/HermesAssistant/Chat.lua` (nouveau), `HermesAssistant.lua`,
  `HermesAssistant.toc`, `AetherQuest/Core.lua`, `AetherQuest/Quests.lua`, `modules/gaming_hud/addon/Orihime/*`
  (nouveau : `Core`, `Bridge`, `Diag`, `Voice`, `Rules`, `Alerts`, `Timers`, `.toc`),
  `modules/gaming_hud/app/orihime.py`, `orihime_voice.py`, `tabs_orihime.py` (nouveaux), `main.py`, `ui.py`,
  `tabs.py`, `hermes_mcp.py`, `hermes_bridge.py`, `tests/gaming_hud/test_addon_modules.py`,
  `tests/gaming_hud/test_orihime.py` (nouveau), `tests/gaming_hud/test_hermes.py`, README de l'addon,
  `THIRD_PARTY.md`, `PROJECT_STATUS.md`.
- **Raison :** plan Orihime validé par Ov3rLoRd (8 étapes, toutes demandées d'un coup) : messages des addons mieux
  structurés, alertes façon DBM / WeakAuras, voix (Piper, voix féminine, la même pour Hermes et Orihime), lien vers
  Hermes par les journaux du jeu, `/ori raid` (Hermes se tait en combat), Retail compris, timers de boss appris.
- **Messages :** `Chat.lua` (en-tête par addon, niveaux, lignes ≤ 90 caractères, registre des commandes, tableau de
  bord, aide détaillée, « vouliez-vous dire », ligne de chargement, `/ha silence`). Les mots sont coupés sur
  l'espace ASCII seulement : `%S` coupait le « à » (octet 0xA0) sous Windows. Les `|` des arguments sont doublés
  (`|r`, `|n` sont des codes du jeu).
- **Orihime (addon) :** `/ori diag` teste API et événements (jamais le seul nom de version) ; alertes intégrées avec
  valeurs secrètes ignorées ; sort d'interruption pris dans le grimoire d'après sa description (aucun identifiant
  écrit à la main) ; lignes `[Ori]` sans nom d'allié, une toutes les 2 s, réessayées si le jeu refuse ; mode raid ;
  packs de voix, règles et timers chargés par `OrihimeNS.RegisterVoice` / `LoadRules`.
- **Orihime (WoW Assistant) :** lecture seule de `WoWChatLog.txt` (doublons des chuchotements retirés, essai des
  canaux) ; règles de tri (priorité, regroupement 20 s, 30 s par type, 4 messages par minute, mode raid, « déjà
  géré », résumé JSON des combats dans `%APPDATA%\WoWAssistant`) ; timers appris dans le journal de combat lu par le
  Bestiaire (début d'incantation, sinon lancement ; plusieurs adds fusionnés ; combats de moins de 30 s ignorés ;
  sort gardé s'il revient dans la moitié des combats) ; vos alertes, propositions d'Hermes en attente de votre accord
  (outils MCP `wow_orihime` et `wow_orihime_propose`) ; addon `Orihime_Regles` écrit dans chaque version installée ;
  packs de voix en MP3 (la PyAV fournie n'a que l'encodeur Vorbis expérimental ; LAME est là), répliques
  enregistrées rangées par Whisper ; bouton « Voix d'Orihime pour Hermes ». Nouvel onglet ajouté **à la fin** de
  l'ordre enregistré (l'ordre d'Ov3rLoRd est gardé).
- **Tests :** ruff propre ; Windows 1303 tests, 0 échec, 8 ignorés ; Ubuntu (WSL) 1284 réussis, 19 ignorés.
- **Vérifié en vrai :** Piper `fr_FR-siwis-medium` → MP3 44,1 kHz relu par PyAV (« Interromps ! », 0,9 s).
- **Pas encore vérifié :** tout le reste en jeu (lignes 92 à 96) ; en particulier quel canal arrive dans
  `WoWChatLog.txt` et si Midnight refuse le chuchotement en combat.

## 2026-11-30 — Studio audio : serveur MCP de la voix pour Claude Code local et mention sous le studio

- **Constat :** `aethertwin_voice` était déjà déclaré chez Hermes, mais le lanceur Claude Code local ne le passait pas
  (seulement le pont et l'Ubuntu locale) et l'onglet Studio audio n'affichait pas son état.
- **Modifié :** `modules/dev_launcher/launch.py` (`aethertwin_voice` ajouté à `--mcp-config`), `core/web/audio_tool.js`
  et `core/web/dashboard.html` (même mention « Hermes : branché … » que le studio pixel, bouton de branchement ;
  libellé du pont MCP du lanceur), `tests/dev_launcher/test_dev_launcher.py`, ARCHITECTURE_MAP.
- **Vérifié en vrai :** le serveur répond (`initialize`, `tools/list` : 5 outils `voice_*`) ; la mention s'affiche
  « branché » dans le Hub de test (port 5760) ; déclaré aussi pour Claude Code sur ce PC (portée utilisateur,
  « Connected »), hors dépôt.
- **Pas encore vérifié :** un Claude Code local relancé depuis le Hub qui appelle réellement `voice_speak`.
- **Limite :** le synthé et le séquenceur du studio tournent dans le navigateur ; le MCP couvre la voix
  (parler, arrêter, profils), pas la composition musicale.

## 2026-12-03 — Dictionnaire Æther (module `dict_lab`)

- **Demande :** comme la calculatrice, un outil pour que l'IA cherche les mots au lieu de les inventer : japonais,
  chinois, coréen, vietnamien, thaï ; interface dans le style d'un dictionnaire électronique à clapet (sans marque),
  avec recherche par clés (KRADFILE), bouton Son sur les voix locales, écriture à la main.
- **Ajouté :** `modules/dict_lab/` : `sources.py` (adresses, licences, téléchargement en `.part` puis renommage),
  `build.py` (base SQLite : entrées, sens fr/en, clés de recherche, index plein texte des sens, kanji, clés,
  tracés KanjiVG et leurs traits réduits, exemples Tatoeba traduits), `kana.py` (romaji ↔ kana, pinyin),
  `strokes.py` (chemins SVG → traits, reconnaissance de l'écriture à la main), `dico.py` (recherche, recherche
  inverse, kanji, clés, exemples, analyse de phrase), `agent.py` et `mcp_server.py` (`aethertwin_dico`, six outils
  `dict_*`), `module.py` (commandes, installation en fond), `app.py`, `README.md` (guide) ;
  `core/web/dict_app.html/.css/.js` ; sous-onglet Outils « Dictionnaire » (`dashboard.html`, `labs_tool.js`) ;
  `requirements-dict.txt` et `scripts/setup.ps1 -Dict` ; `tests/dict_lab/` ; THIRD_PARTY.md.
- **Données :** environ 580 Mo téléchargés dans `data/dict_lab/sources/` (hors dépôt) ; base de 327 Mo construite
  en 59 s : japonais 241 172 entrées, chinois 140 453, coréen 69 908, vietnamien 64 872, thaï 21 717 ; 13 108
  kanji, 6 703 tracés, 344 743 phrases d'exemple.
- **Décisions :** sens français d'abord (Wiktionnaire fr, gloses françaises de JMdict), anglais en repli ; un mot
  absent renvoie `trouve: false` et un message « ne pas inventer » ; sinogrammes seuls cherchés en japonais et en
  chinois, mais une phrase sans kana est analysée en chinois ; particules et auxiliaires japonais rattachés à
  l'entrée grammaticale ; vietnamien découpé par plus long mot connu (pas de bibliothèque) ; écriture à la main
  par comparaison des traits dans l'ordre (pas de modèle appris) ; Son par la synthèse de Windows, voix locales
  seulement.
- **Tests :** 21 tests `tests/dict_lab` (petites sources fabriquées dans le test : JMdict avec entités, KANJIDIC2,
  RADKFILE en EUC-JP, KanjiVG, CC-CEDICT, Wiktionnaire, Tatoeba) ; ruff propre ; Windows : 1317 réussis,
  8 ignorés ; Ubuntu (WSL, copie hors git) : tout vert sauf `test_generated_data_never_goes_into_the_repository`, qui
  appelle `git check-ignore` et ne peut pas passer hors d'un dépôt (sans rapport avec ce travail).
- **Vérifié en vrai :** Hub de test (port 5760), navigateur intégré : taberu → たべる → 食べる (JMdict), fiche de 食
  et ordre des traits animé, clés 口 + 木 (261 kanji, clés impossibles grisées), 十 écrit à la souris reconnu en
  tête (93 %), phrase coréenne analysée par Kiwi, Menu (sources, licences, voix), sous-onglet du Hub.
- **Pas encore vérifié :** le bouton Son avec de vraies voix (le navigateur d'essai n'en voit aucune), l'appel des
  outils par un modèle local via Hermes, l'installation complète depuis le bouton de la page (faite ici en ligne
  de commande).

## 2026-12-03 — Dictionnaire : niveaux, accent, furigana, cartes ; Scantrad : vérification et raw

- **Agent :** Cloud
- **Fichiers :** `modules/dict_lab/{sources,build,dico,agent,module}.py`, `modules/dict_lab/machine.py` (nouveau),
  `core/web/dict_app.{html,css,js}`, `modules/scantrad/{hub_stages,pipeline,module,cli}.py`,
  `modules/scantrad/dico_check.py` et `raw_clean.py` (nouveaux), `core/api.py` (`POST /scantrad/raw`),
  `core/daemon.py` (variable `AETHERTWIN_HUB_PORT`), `core/web/dashboard.{html,js,css}`, tests
  `tests/dict_lab/test_dict.py`, `tests/scantrad/test_raw_and_check.py`, READMEs, `THIRD_PARTY.md`.
- **Raison :** idées acceptées par Ov3rLoRd après le premier dictionnaire (JLPT/HSK, accent tonal, furigana, cartes,
  Scantrad + dictionnaire), traduction proposée quand un mot manque, et question sur le traitement des raws.
- **Décisions :**
  - la traduction automatique n'est **pas** un outil des agents : seulement un bouton de la page, toujours marquée
    « traduction automatique, à vérifier », pour qu'un modèle ne la prenne jamais pour un sens de dictionnaire ;
  - les modules qui rappellent le Hub (OCR, traduction) suivent le port réel du démon au lieu de 5750 en dur
    (sur le Hub de test, la traduction partait vers le Hub principal) ;
  - l'OCR ne retire plus que les guillemets qui **entourent** la réponse : le guillemet ouvrant du lettrage
    (« "VENOM SPADA"!! ») disparaissait ;
  - raw : traitement OpenCV dans Scantrad (rapide, testable sans logiciel externe) ; PhotoCraft seulement en
    finition facultative par `photocraft-cli run` ; pas d'outil dédié à effacer les logos de sites : l'outil
    « Reconstruire » du mode manuel sert à tout ce qui est posé sur le dessin.
- **Données :** `kanjium_accents.txt` (3,2 Mo), `jlpt_words.csv` (0,5 Mo), `hsk_complete.json` (3,0 Mo), base
  reconstruite : 7 313 niveaux JLPT, 18 513 HSK, 123 951 accents.
- **Tests :** voir le commit (ruff, Windows, WSL).

## 2026-12-03 — Dictionnaire : bouton Son par le Hub ; consignes permanentes des outils chez Hermes

- **Agent :** Cloud
- **Fichiers :** `modules/dict_lab/speech.py` (nouveau), `modules/dict_lab/module.py` (commandes `voix`, `parler`),
  `core/web/dict_app.js`, `modules/dev_launcher/hermes_rules.py` (nouveau), `modules/dev_launcher/hermes_link.py`,
  tests `tests/dict_lab/test_dict.py`, `tests/dev_launcher/test_dev_launcher.py`, `modules/dict_lab/README.md`.
- **Raison :** demande d'Ov3rLoRd : bouton Son avec de vraies voix Windows, outils `dict_*` appelés par un modèle local
  via Hermes, puis « que ce genre de consigne soit en prompt maître […] pour les autres outils, comme wow assistant ».
- **Constats (essais réels) :** Edge sans fenêtre et le navigateur intégré ne voient **aucune** voix par
  `speechSynthesis` ; le PC n'a que des voix françaises et anglaises (OneCore Hortense, Julie, Paul). La CSP du Hub
  bloque un son `data:`. Hermes ne transmet **pas** les `instructions` des serveurs MCP au modèle (`tools/mcp_tool.py`),
  mais charge toujours `SOUL.md`.
- **Décisions :**
  - le Hub prononce lui-même (voix OneCore par Windows.Media.SpeechSynthesis via PowerShell, sinon Piper), la page
    joue le WAV par Web Audio (pas d'élargissement de la CSP) ; voix du navigateur en dernier recours ; jamais une voix
    d'une autre langue ;
  - consignes permanentes : bloc balisé dans `SOUL.md` de Hermes, réécrit à chaque branchement d'un outil, limité
    aux serveurs présents dans `config.yaml` ; le reste du fichier n'est jamais touché ; sauvegarde `.bak` avant.
- **Essais Hermes (qwen3-27b local) :** 1er essai `--reasoning low` : boucle de répétition coupée par Hermes ;
  2e essai `--reasoning medium` : `mcp__aethertwin_dico__dict_chercher` appelé (journal de Hermes), réponse
  « manger », JMdict, N5.
- **Tests :** voir le commit (ruff, Windows, WSL).

## 2026-12-03 — Addons : retail 12.1.7 ; WoW Assistant essayé avec les consignes permanentes

- **Agent :** Cloud
- **Fichiers :** `.toc` de `AetherQuest`, `HermesAssistant`, `Orihime` (et `AetherQuest_Data`, généré),
  `modules/gaming_hud/addon/README.md`, `modules/gaming_hud/app/orihime.py` et `orihime_voice.py` (TOC générés),
  `scripts/aetherquest_data.py`, `tests/gaming_hud/test_addon_modules.py`, `modules/dev_launcher/hermes_rules.py`.
- **Constat :** versions installées (`.build.info`) : retail 12.1.7, Mists 5.5.4, Classic Era 1.15.9, Anniversary
  2.5.6, Forever 1.60.1. Nos addons s'arrêtaient à 120105 : périmés en retail. `120107` ajouté ; copies du jeu
  (5 versions × 5 addons, pack de voix compris) corrigées ; le code des addons était identique au dépôt.
- **Essai Hermes (qwen3-27b, outils `wow_*` seulement, questions sans consigne) :** niveau/position →
  `wow_character` (48, Quartier commerçant, conforme à la sauvegarde de l'addon du 29/11) ; quêtes → `wow_quests` ;
  « Où est Hogger ? » → rien dans les bases, mais le modèle donnait quand même une position de mémoire, fausse,
  « sans source vérifiée ». Règle durcie (pas de réponse de mémoire, même marquée) ; nouvel essai : il consulte
  `wow_knowledge_search` puis `wow_bestiary` et répond qu'il ne sait pas.
- **Non essayé :** questions posées depuis le jeu lancé (`/ori`, données fraîches).
- **Tests :** voir le commit (ruff, Windows, WSL).

## 2026-12-03 — WoW Assistant : micro (sounddevice manquant)

- **Agent :** Cloud
- **Fichiers :** `requirements.txt`, `THIRD_PARTY.md`.
- **Constat :** l'onglet Voix de WoW Assistant affichait « Module sounddevice absent de CE Python ». L'appli
  tourne avec le `.venv` du dépôt ; `sounddevice` n'était déclaré que dans `modules/gaming_hud/app/requirements.txt`,
  que `setup.ps1` n'installe pas. Les autres dépendances de l'appli (pygame, Pillow, pywebview) étaient présentes.
- **Correction :** `sounddevice==0.5.6` (MIT, PortAudio inclus) ajouté au `requirements.txt` racine (Windows) et
  installé dans le `.venv` avec l'accord d'Ov3rLoRd. Essai réel : micro par défaut vu (Yeti), flux 16 kHz ouvert
  avec les réglages de l'appli, blocs reçus.
- **Tests :** voir le commit (ruff, Windows, WSL).

## 2026-12-03 — Addons : fenêtres et icônes de minicarte pour Aether Quest et Orihime

- **Agent :** Cloud
- **Demande d'Ov3rLoRd :** comme Hermes Assistant, une icône autour de la minicarte et une interface avec les
  menus pour Aether Quest et Orihime ; logos dessinés d'après ses chats, style un peu manga : Fuma (tigré)
  pour Aether Quest, Inoue (calico) pour Orihime.
- **Fichiers :** `scripts/gen_cat_icons.py` (nouveau), `AetherQuest/UI.lua` et `Orihime/UI.lua` (nouveaux),
  `AetherQuest/Media/` et `Orihime/Media/` (icon 64 px, portrait 128 px), les deux `.toc` (UI.lua, IconTexture,
  AddonCompartmentFunc), `HermesAssistant/Minimap.lua`, `modules/gaming_hud/addon/README.md`,
  `tests/gaming_hud/test_addon_modules.py`, `PROJECT_STATUS.md` (essai 97), `THIRD_PARTY.md`.
- **Minimap.lua :** le bouton de Hermes devient un cas de `NS.Minimap.AddButton(spec)` (nom, icône, teinte,
  angle, réglages, clic gauche, menu relu à chaque ouverture + « Cacher cette icône »). Menus rangés dans
  `M.menus` ; cacher/remontrer suit le réglage sauvegardé.
- **Fenêtres :** chaque bouton appelle une commande existante (`/aq plan`, `/aq quetes carte on|off`,
  `Guides.Start/Step/Stop/RecStart/RecStop`, `/ori on|off|raid|lien|alertes|seuil|test|voix|diag|timers|regles`) :
  rien de neuf côté données. Nouvelles commandes `/aq fenetre`, `/aq icone`, `/ori fenetre`, `/ori icone`.
- **Essai :** tests lupa sur les 5 versions (boutons créés, fenêtres pilotées, menu, TGA). Addons copiés dans
  les 5 versions du jeu (`F:`). **Non essayé dans le jeu lancé** (essai 97 à faire par Ov3rLoRd).
- **Tests :** voir le commit (ruff, Windows, WSL).

## 2026-12-03 — WoW Assistant : la voix n'arrivait jamais à Hermes

- **Agent :** Cloud
- **Fichiers :** `modules/gaming_hud/app/voice.py`, `modules/gaming_hud/app/ui.py`, `tests/gaming_hud/test_ui_fixes.py`.
- **Constat :** micro actif, niveau qui bouge, mais rien dans la discussion (appuyer pour parler comme activation
  vocale). Réglage de reconnaissance par défaut : « Serveur API » sans adresse → chaque phrase échouait.
  En passant à faster-whisper (installé, modèle small déjà sur le PC), 2e panne : « auto » choisit la carte
  graphique mais `cublas64_12.dll` manque → échec à la première phrase.
- **Correction :** serveur API sans adresse + faster-whisper installé → faster-whisper ; erreur CUDA → modèle
  rechargé sur le processeur et gardé. L'indicateur du micro dit « reconnaissance non configurée » au lieu
  d'échouer en silence.
- **Essai réel :** phrase dite par une voix Windows → « Herm, quel est ma prochaine quête ? » (5,3 s puis 2,0 s,
  processeur). **Non essayé avec le vrai micro dans le jeu** (l'appli doit être relancée).
- **Tests :** voir le commit (ruff, Windows, WSL).

## 2026-12-03 — WoW Assistant : bouton « Réponse vocale », phrases fantômes, carte graphique sans cuBLAS

- **Agent :** Cloud
- **Fichiers :** `modules/gaming_hud/app/widgets_builtin.py`, `voice.py`, `i18n_en.json`,
  `tests/gaming_hud/test_ui_fixes.py`.
- **Demande d'Ov3rLoRd :** activer la réponse vocale depuis la fenêtre de discussion, sous Stop / Effacer.
  Bouton « [x] Réponse vocale » (même réglage que Paramètres > Voix) ; pendant la lecture il devient
  « Couper la voix » ; libellé court « Voix » dans un overlay étroit.
- **Constat sur sa capture :** « Sous-titres réalisés par l'Amara.org » envoyé à Hermes : phrase inventée par
  Whisper sur du bruit. Filtre `is_phantom` + `vad_filter=True` (silero, livré avec faster-whisper).
- **Repli processeur revu :** recharger le modèle dans le bloc d'exception gardait l'ancien en mémoire
  (`mkl_malloc: failed to allocate memory`). `cuda_usable()` vérifie cuBLAS avant de charger : ici, processeur
  directement. Essai réel : phrase reconnue, 2 s de bruit → rien.
- **Tests :** voir le commit (ruff, Windows, WSL).

## 2026-12-03 — WoW Assistant : la voix va dans la discussion Hermes ; « Échec de Hermes » expliqué

- **Agent :** Cloud
- **Fichiers :** `modules/gaming_hud/app/main.py`, `hermes_bridge.py`, `tests/gaming_hud/test_ui_fixes.py`.
- **Constat (captures d'Ov3rLoRd) :** overlay fermé, une phrase dite ouvrait la fenêtre d'envoi « classique » ;
  la réponse finissait sur « Échec de Hermes » sans détail. Journal de Hermes (`logs/errors.log`, 20:27) :
  `llama-server returned invalid tool call arguments for "web_search": unexpected end of JSON input` (erreur
  500 du serveur du modèle, qwen3-27b). Plus tôt : `No LLM provider configured for task=vision` (image jointe).
- **Correction :** `route_voice_text` : la voix va toujours dans la discussion Hermes (widget de l'overlay, sinon
  onglet Hermes, la fenêtre d'envoi au repos est fermée) ; si Hermes répond encore, la phrase attend dans le
  champ. Échec sans message → dernière erreur du journal de Hermes depuis le début de la question, expliquée
  (appel d'outil mal formé, vision non configurée). Essai de `last_logged_error` sur le vrai journal : OK.
- **Non fait :** configurer la vision de Hermes (choix d'Ov3rLoRd).
- **Tests :** voir le commit (ruff, Windows, WSL).

## 2026-12-03 — Essais en jeu des addons : Retail validé par Ov3rLoRd

- **Agent :** Cloud
- **Fichiers :** `PROJECT_STATUS.md`, `logs/CHANGELOG_DEV.md`.
- **Retour d'Ov3rLoRd :** « ça fonctionne correctement, combat, log, suivi quête, gps etc... sur midnight ».
  Essais 89 à 97 notés OK en Retail 12.1.7 ; Classic Era, TBC Anniversary, MoP Classic et Forever restent à essayer.
- **À côté :** vision de Hermes branchée sur `qwen2.5vl:7b` (Ollama) dans `%LOCALAPPDATA%/hermes/config.yaml`
  (`auxiliary.vision`, sauvegarde `.bak`), hors dépôt ; essai direct du modèle OK, pas encore à travers Hermes.

## 2026-12-03 — WoW Assistant lit la sauvegarde de la version jouée (Forever, Classic...)

- **Agent :** Cloud
- **Fichiers :** `modules/gaming_hud/app/game_connection.py`, `tests/gaming_hud/test_addon_account.py`,
  `logs/CHANGELOG_DEV.md`.
- **Raison :** sur WoW Forever, « Actualiser » ne montrait rien après `/ha scan` et `/ha save` : le dossier du jeu
  réglé est `_retail_`, et seul son `WTF/Account` était lu.
- **Fait :** `GameConnection` cherche aussi `HermesAssistant.lua` dans les dossiers de version voisins
  (`_forever_`, `_classic_`, `_classic_era_`, `_anniversary_`...) et garde le plus récent ; la ligne d'état dit
  quelle version est lue (ex. « Fichier écrit par WoW (_forever_) il y a 4 min »).
- **Essai sur le vrai dossier :** sauvegarde de `_forever_` lue (personnage Inoue niv 1) alors que le réglage reste `_retail_`.
- **Non fait :** prix (Auctionator, scans HV) et journal de combat suivent encore le dossier réglé.
- **Tests :** ruff OK, `tests/gaming_hud` OK.

## 2026-12-03 — Orihime : un monstre tué n'est plus un « allié mort »

- **Agent :** Cloud
- **Fichiers :** `modules/gaming_hud/addon/Orihime/Alerts.lua`, `tests/gaming_hud/test_addon_modules.py`,
  `logs/CHANGELOG_DEV.md`.
- **Raison :** retour d'Ov3rLoRd sur Forever : les monstres qu'il tue déclenchaient « Allié mort ».
  `UNIT_HEALTH` arrive aussi pour `target`, `nameplateN`, `focus`, `boss1`... et `CheckDeath` acceptait toute unité.
- **Fait :** `CheckDeath` ne regarde plus que `partyN` et `raidN` (hors joueur et familiers) ; nouvel essai qui
  échoue sans la correction. Fichier recopié dans les 5 dossiers de jeu (copies identiques au dépôt avant).
- **Tests :** ruff OK, `tests/gaming_hud` OK. En jeu : à faire (`/reload`).

## 2026-12-03 — Skill wow-coach 1.11.0 : les quêtes à rendre d'abord

- **Agent :** Cloud
- **Fichiers :** `modules/gaming_hud/app/hermes_skill/wow-coach/SKILL.md`, `logs/CHANGELOG_DEV.md`.
- **Raison :** sur Forever, Hermes (`qwen3-coder:30b-a3b-64k`) a conseillé les quêtes en cours en oubliant
  « Agitation élémentaire », déjà terminée et à rendre.
- **Fait :** règle dans « Forme des réponses » : pour les quêtes, l'XP ou « que faire », appeler `wow_quests` et citer
  d'abord toutes les quêtes terminées (à rendre). Skill recopié dans Hermes (`sync_skill`).
- **À côté (hors dépôt) :** Hermes passé à `qwen3-coder:30b-a3b-64k` (≈2× plus rapide que `qwen3-27b` mesuré sur
  Ollama, contexte de ~26 000 jetons) et `auxiliary.background_review.enabled: false` ; sauvegardes `.bak`.
- **Tests :** `tests/gaming_hud/test_hermes.py` OK. Effet sur les réponses : à voir en jeu.

## 2026-12-04 — Icônes des paquets : Fuma au livre, Inoue à la note

- **Agent :** Cloud
- **Fichiers :** `scripts/gen_cat_icons.py`, `scripts/aetherquest_data.py`, `modules/gaming_hud/app/orihime_voice.py`,
  `modules/gaming_hud/addon/AetherQuest/Media/icon_donnees.tga`, `modules/gaming_hud/addon/Orihime/Media/icon_voix.tga`,
  `tests/gaming_hud/test_addon_modules.py`, `test_orihime.py`, `test_aetherquest_data.py`, `logs/CHANGELOG_DEV.md`.
- **Raison :** « Aether Quest — données locales » et « Orihime - voix Siwis » avaient un « ? » dans la liste des addons.
- **Fait :** variantes dessinées par le code : Fuma sur fond vert avec un petit livre (données), Inoue sur fond
  turquoise avec une double croche (voix). Les générateurs de paquets écrivent `## IconTexture` vers ces fichiers
  (rangés dans les addons parents, toujours présents grâce à la dépendance). Icônes copiées et `.toc` des paquets déjà
  générés complétés dans les 5 versions du jeu. Icônes existantes inchangées octet pour octet.
- **Tests :** ruff OK, tests des addons, d'Orihime et des données d'Aether Quest OK. En jeu : à voir (relancer le jeu, un `.toc` n'est relu qu'au démarrage).

## 2026-12-04 — HermesAssistant : plus de crash de MoP Classic pendant /ha scan

- **Agent :** Cloud
- **Fichiers :** `modules/gaming_hud/addon/HermesAssistant/HermesAssistant.lua`, `tests/gaming_hud/test_addon_lua.py`,
  `logs/CHANGELOG_DEV.md`.
- **Raison :** 4 crashs de `WowClassic.exe` 5.5.4.71089 (MoP Classic), ACCESS_VIOLATION à la même adresse. Les rapports
  `_classic_/Errors/*_Crash_*.txt` donnent tous la même pile Lua : fin de `/ha scan` (étape « logis »),
  `A:ScanDecor` → `try(C_HousingCatalog.GetDecorTotalOwnedCount)`. Ce client expose l'API du logis mais l'appel plante
  dans le code du jeu ; `pcall` ne rattrape pas ce genre de plantage. Le crash « en enregistrant la fenêtre de discussion »
  avait la même pile : l'analyse automatique tombait au même moment.
- **Fait :** l'analyse du logis ne tourne qu'en Retail (`NS.Flavor()`). Essai : en MoP, aucune fonction du catalogue
  n'est appelée (échoue sans la correction). Addon recopié dans les 5 versions du jeu.
- **Tests :** ruff OK, `tests/gaming_hud` OK. En jeu : à refaire (`/reload` puis `/ha scan` en MoP Classic).

## 2026-12-04 — Impr. écran laissée au jeu, et « Joindre capture du jeu »

- **Agent :** Cloud
- **Fichiers :** `modules/gaming_hud/app/vision.py`, `widgets_builtin.py`, `ui.py`, `i18n_en.json`,
  `tests/gaming_hud/test_ui_fixes.py`, `logs/CHANGELOG_DEV.md`.
- **Raison :** demande d'Ov3rLoRd : pour documenter WoW Assistant en jeu, Impr. écran ne doit pas être proposée à Hermes à
  chaque fois (l'image du presse-papier contient en plus tout le bureau).
- **Fait :** dans le chat de l'overlay, à gauche de « Réponse vocale », bouton « Laisser Impr. écran au jeu » ; une fois
  cliqué, il devient « Joindre capture du jeu » : la dernière image du dossier Screenshots de WoW (version réglée ou
  versions voisines, la plus récente), sans le reste du bureau. Réglage dans Paramètres > Vision (« Proposer à Hermes les
  images copiées », oui / non) avec le même bouton « Joindre capture du jeu ». Une image copiée pendant que la touche
  est laissée au jeu n'est pas proposée quand on réactive. Traductions anglaises ajoutées.
- **Tests :** ruff OK, `tests/gaming_hud` OK (3 essais ajoutés, rendus vérifiés). En jeu : à essayer (relancer WoW Assistant).

## 2026-12-04 — Dictée plus juste : large-v3-turbo sur la carte graphique, vocabulaire du jeu

- **Agent :** Cloud
- **Fichiers :** `modules/gaming_hud/app/voice.py`, `main.py`, `ui.py`, `settings.py`, `scripts/stt_bench.py`,
  `tests/gaming_hud/test_dictation.py`, `tests/gaming_hud/test_ui_fixes.py`, `THIRD_PARTY.md`, `logs/CHANGELOG_DEV.md`.
- **Raison :** demande d'Ov3rLoRd : la dictée de WoW Assistant fait des fautes (« me la listez ») ; objectif 97 à 99 % de
  mots justes sur une voix claire, calcul sur la carte graphique.
- **Fait :** modèle `large-v3-turbo` proposé (« turbo ») ; faster-whisper passe sur la carte graphique (bibliothèques
  NVIDIA installées par pip, dossiers ajoutés au chargement des DLL), float16, repli sur le processeur. Whisper reçoit une
  amorce : vocabulaire du jeu, personnage, classe, zone et titres des quêtes en cours (instantané de l'addon) et les
  « Mots à reconnaître » des Paramètres. Recherche plus large (beam 5), français forcé, 300 ms d'écoute en plus après le
  relâchement de la touche, 500 ms gardées avant. Correction facultative par le modèle local (Ollama), bornée : une
  réponse trop différente de la phrase entendue est refusée.
- **Mesure (`scripts/stt_bench.py --synth --correct`, 20 phrases lues par 4 voix Piper, 260 mots) :**
  ancien réglage (small, processeur, sans amorce) 20,8 % d'erreurs, 3,00 s par phrase ; nouveau (large-v3-turbo, carte
  graphique, amorce) 6,5 %, 1,13 s ; nouveau + correction locale 10,4 %, 6,97 s : la correction remplace des mots justes
  par ceux du vocabulaire, elle reste donc désactivée par défaut. Les voix de synthèse ne sont pas une vraie voix :
  la mesure qui compte se fait avec `--record` puis `--dir` au micro.
- **Tests :** ruff OK, `tests/gaming_hud` OK (5 essais ajoutés, rendu des Paramètres vérifié).

## 2026-12-04 — Interrupteur Impr. écran, talents et compteur de Classic / TBC

- **Agent :** Cloud
- **Fichiers :** `modules/gaming_hud/app/widgets_builtin.py`, `vision.py`, `i18n_en.json`, `tabs.py`,
  `game_connection.py`, `hermes_mcp.py`, `modules/gaming_hud/addon/HermesAssistant/HermesAssistant.lua`, `Meter.lua`,
  `modules/gaming_hud/addon/Orihime/Diag.lua`, `tests/gaming_hud/test_ui_fixes.py`, `test_addon_modules.py`,
  `logs/CHANGELOG_DEV.md`.
- **Raison :** retours d'Ov3rLoRd en jeu : le bouton « Laisser Impr. écran au jeu » devenait « Joindre capture du jeu »
  sans retour possible ; en Season of Discovery et en TBC l'arbre de talents n'arrivait pas ; le compteur ne marchait
  pas en SoD et ne gardait en TBC que le cycle, sans les dégâts.
- **Fait :**
  - Chat de l'overlay : interrupteur « Impr. écran : Hermes / jeu » toujours visible ; sur « jeu »,
    « Joindre capture du jeu » s'ajoute à sa gauche.
  - Talents : sans `C_Traits`, lecture des 3 arbres (`GetTalentTabInfo` / `GetTalentInfo`, les deux formes de retour),
    points par arbre (« Équilibre 6 / … ») dans l'onglet Talents et pour Hermes ; pas de lien Wowhead (le jeu ne donne
    pas l'identifiant du sort). `CHARACTER_POINTS_CHANGED` relance la lecture.
  - Compteur : les clients récents de Classic et TBC exposent `C_DamageMeter`, qui y reste vide ; le compteur prenait
    donc le mode « lecture du compteur du jeu » (cycle seul). Sur Classic / SoD / TBC il lit de nouveau le journal de
    combat ; Retail, MoP Classic et Forever ne changent pas. Diagnostic d'Orihime aligné.
  - Les sauvegardes de l'addon de TBC et de SoD n'avaient aucun combat gardé (dégâts à 0), ce qui va avec cette cause.
  - Addons recopiés dans les 5 versions du jeu.
- **Tests :** ruff OK, `tests/gaming_hud` OK (5 essais ajoutés, rendus vérifiés). En jeu : à refaire (/reload en SoD
  et TBC, un combat, onglet Talents). Le double message à la capture n'est pas encore compris (voir avec Ov3rLoRd).

## 2026-12-04 — Bouton « Personnages » : recharger un personnage déjà vu, jeu fermé

- **Agent :** Cloud
- **Fichiers :** `modules/gaming_hud/app/game_connection.py`, `snapcache.py`, `main.py`, `ui.py`, `config.py`,
  `tests/gaming_hud/test_characters.py`, `logs/CHANGELOG_DEV.md`.
- **Raison :** demande d'Ov3rLoRd : choisir un personnage déjà scanné et l'afficher quand le jeu n'est pas lancé.
- **Fait :** l'addon ne garde que le dernier personnage joué de chaque version du jeu ; l'appli les mémorise désormais
  tous dans `cache/characters/` (un fichier par personnage et par version ; une copie plus ancienne ne remplace
  jamais une plus récente). Au lancement, les sauvegardes des 5 versions sont lues (0,4 s sur le poste), puis chaque
  lecture du jeu ajoute le personnage joué. Bouton « Personnages » à côté de « Mode overlay » : liste (classe en
  couleur, niveau, spécialisation, royaume, version, date) ; un clic affiche le personnage et la ligne d'état le dit.
  « Actualiser » ou une nouvelle sauvegarde du jeu reviennent au personnage joué. La construction de l'instantané
  sort de `GameConnection.refresh` (`build_snapshot`), sans changement de contenu.
- **Vérifié sur les vraies sauvegardes (lecture seule) :** 5 personnages trouvés ; talents de Dreådy (Classic Era)
  « Equilibre 14 / Combat farouche 32 / Restauration 5 », comme dans le jeu.
- **Tests :** ruff OK, `tests/gaming_hud` OK (3 essais ajoutés, rendu vérifié). Appli : à relancer.

## 2026-12-05 — Talents en 3 arbres et grimoire pour Classic / TBC

- **Agent :** Cloud
- **Fichiers :** `modules/gaming_hud/addon/HermesAssistant/HermesAssistant.lua`, `modules/gaming_hud/app/tabs.py`,
  `game_connection.py`, `wowhead.py`, `tests/gaming_hud/test_addon_modules.py`, `test_ui_fixes.py`,
  `logs/CHANGELOG_DEV.md`.
- **Raison :** demande d'Ov3rLoRd : refaire talents et grimoire de Classic / SoD / TBC pour toutes les classes.
- **Fait :**
  - Addon : tous les talents des 3 arbres sont exportés (même à 0 point), avec icône (numéro de fichier ou chemin des
    anciens clients), rangée, colonne et prérequis (`GetTalentPrereqs`) ; nom, points et icône de chaque arbre.
  - Addon : grimoire Classic (`GetNumSpellTabs`, `GetSpellTabInfo`, `GetSpellBookItemName` / `Info`), rang le plus haut
    de chaque sort, passifs ; les sorts « à venir » sont ignorés. Repli sur cette lecture si `C_SpellBook` est vide.
  - Appli : onglet Talents élargi, 3 arbres en grille (4 colonnes) comme dans le jeu ; pris en couleur (doré au rang
    maximal), non pris assombris, rang dans un encart, flèches des prérequis. Grimoire : rang affiché.
  - Icônes par numéro de fichier : nom lu dans le titre de la page « icon » de Wowhead (ex. 136096 →
    `spell_nature_starfall`, vérifié en ligne), puis image et cache habituels.
  - Addon recopié dans les 5 versions du jeu.
- **Tests :** ruff OK, `tests/gaming_hud` OK (essais ajoutés : arbres complets, grimoire, rendu, icônes). En jeu : à
  refaire (/reload en Classic Era ou TBC, puis Actualiser).

## 2026-12-09 — Hermes : choix du modèle dans WoW Assistant

- **Agent :** Cloud
- **Fichiers :** `modules/gaming_hud/app/hermes_bridge.py`, `tabs_hermes.py`, `i18n_en.json`, `README.md`,
  `README.en.md`, `ui.py`, `aetherwow3d/view.py`, `tests/gaming_hud/test_hermes.py`, `test_aetherwow3d.py`,
  `logs/CHANGELOG_DEV.md`.
- **Raison :** demande d'Ov3rLoRd : changer le modèle de Hermes depuis l'appli (il ne se réglait que dans le
  `config.yaml` de Hermes, hors de l'appli).
- **Fait :**
  - Ligne « Modèle » de l'onglet Hermes avec flèches ‹ › : « celui de Hermes » (son `config.yaml`) puis les modèles du
    serveur de son fournisseur (`model.base_url`, Ollama par défaut ; `/v1/models` puis `/api/tags`, embeddings
    exclus), relus en arrière-plan toutes les 30 s.
  - Le choix (`hermes.model`) part avec chaque question : champ `model` de l'API de session (lu par la passerelle
    comme modèle demandé pour ce tour), `-m` de la CLI. Le `config.yaml` de Hermes n'est jamais réécrit.
  - État : « Modèle » affiche le choix « (choisi ici) » et le contexte réglé dans Hermes pour ce modèle.
  - Vue 3D : flèches ‹ › autour du bouton « Anim. : … » (animation précédente / suivante), même présentation.
- **À côté (hors dépôt) :** Qwen4-35B-A3B ajouté à Ollama (`qwen4:35b-a3b-64k`, `num_ctx` 65 536, depuis les deux
  morceaux GGUF de `D:\Modeles`) pour le lanceur de Claude Code et Hermes. Pas chargé : essai réel à faire.
- **Tests :** ruff OK, `tests/gaming_hud/test_hermes.py` et `test_i18n.py` OK (choix envoyé par l'API et la CLI sans
  toucher au config.yaml, liste du serveur, flèches de l'onglet sans texte coupé, flèches d'animation 3D).
  Suite complète arrêtée à la demande d'Ov3rLoRd : seuls les tests de Hermes, i18n et 3D ont tourné.

## 2026-12-09 — Lanceur de Claude Code : llama.cpp à côté d'Ollama, moteur affiché

- **Agent :** Cloud
- **Fichiers :** `modules/dev_launcher/catalog.py`, `launch.py`, `module.py`, `core/web/dev.js`, `dashboard.html`,
  `config/local.example.yaml`, `modules/gaming_hud/app/hermes_bridge.py`, `tabs_hermes.py`, `i18n_en.json`,
  `tests/dev_launcher/test_dev_launcher.py`, `tests/gaming_hud/test_hermes.py`, `logs/CHANGELOG_DEV.md`.
- **Raison :** demande d'Ov3rLoRd : garder Qwen4 sur son lanceur llama.cpp réglé (plus rapide qu'Ollama quand le
  modèle dépasse la VRAM) et savoir quel moteur sert quel modèle.
- **Fait :**
  - Route `llamacpp` : `llama-server` (`llamacpp_url`, port 8092 par défaut) lu par `/v1/models` et `/props`
    (contexte servi) ; Claude Code y est envoyé comme vers Ollama (`/v1/messages`). Arrêté : la ligne de service
    affiche les lanceurs .bat déclarés (`llamacpp_lanceurs`, config locale) ; rien n'est démarré par le Hub.
  - Onglet Développement : badge du moteur sur chaque modèle (Ollama, llama.cpp, OmniRoute), groupe et filtre
    « llama.cpp », ligne « Moteur » du modèle choisi.
  - Hermes : le nom du moteur (d'après le port de son serveur) suit le modèle choisi, et l'infobulle le rappelle.
- **Tests :** ruff OK ; `tests/dev_launcher`, `test_hermes.py`, `test_i18n.py` OK. Onglet Développement pas encore
  regardé dans le Hub ; llama-server non lancé (attente du riser).

## 2026-12-09 — Page de présentation : fond panorama médiéval

- **Agent :** Cloud
- **Fichiers :** `docs/wow-assistant/fond-monde.jpg`, `docs/wow-assistant/style.css`, `THIRD_PARTY.md`,
  `logs/CHANGELOG_DEV.md`.
- **Raison :** idée d'Ov3rLoRd : un fond médiéval (forêts, champs, collines) fondu avec la page. 18 propositions
  générées en local avec ComfyUI + FLUX.1 schnell (gardées hors dépôt) ; Ov3rLoRd a choisi la 07 (panorama : « on
  voit plus le monde »), la 01 en second.
- **Fait :** image 1920 × 1088 en JPEG (315 Ko) ; posée en haut de page par `body::before`, voilée derrière le texte
  d'accueil (ombre portée sur le titre et les phrases), puis fondue vers le fond sombre sous la capture. Pages FR
  et EN (même feuille de style). Crédit dans THIRD_PARTY.md.
- **Tests :** `tests/test_presentation_page.py` OK ; rendu vérifié par capture Edge (FR 1600 px, EN 1280 px).

## 2026-12-09 — Qwen4 essayé pour de vrai : lanceurs lus en liste, niveau de réflexion adapté

- **Agent :** Cloud
- **Fichiers :** `modules/dev_launcher/module.py`, `modules/gaming_hud/app/hermes_bridge.py`,
  `tests/dev_launcher/test_dev_launcher.py`, `tests/gaming_hud/test_hermes.py`, `logs/CHANGELOG_DEV.md`.
- **Raison :** demande d'Ov3rLoRd : que la route llama.cpp et Qwen4 soient opérationnels dès maintenant.
- **Essais réels (FAIT-TESTÉ) :**
  - llama-server lancé par `start_qwen4_32gb.bat` (128 k de contexte, deux cartes) ; Hub d'essai (port 5760) :
    service « llama.cpp » en ligne, filtre llama.cpp, qwen4 badgé « llama.cpp », contexte servi 128 k.
  - Claude Code en mode non interactif sur la route llama.cpp (outils Read et Edit) : bug corrigé dans un fichier en
    6 à 8 s.
  - Copie Ollama `qwen4:35b-a3b-64k` : premier chargement 54 s, environ 70 jetons/s.
  - Hermes (CLI, arguments de WoW Assistant) sur qwen4 : réponse en 13 s.
- **Corrigé :**
  - Les lanceurs .bat déclarés étaient lus comme du texte (liste perdue) : `_launchers()` lit la liste (ou un chemin).
  - Le modèle de conversation de Qwen4 refuse le niveau de réflexion « medium » que Hermes envoie par défaut
    (erreur 500) : `effort_for()` le ramène à « high » (« minimal » → « low ») pour ce modèle seulement.
- **Tests :** ruff OK ; `tests/dev_launcher`, `test_hermes.py` OK.

## 2026-12-09 — Addons : coins dorés en miroir et reliés par un filet

- **Agent :** Cloud
- **Fichiers :** `modules/gaming_hud/addon/HermesAssistant/Theme.lua`, `Notebook.lua`,
  `modules/wow_dev_sandbox/render.py`, `logs/CHANGELOG_DEV.md`.
- **Raison :** retour d'Ov3rLoRd (essai dans WowDevSandbox) : les quatre ornements d'angle avaient tous le même sens ;
  il voulait aussi un filet du même or qui les relie, sans rien cacher.
- **Fait :**
  - Cause : le rendu du bac à sable ignorait les coordonnées inversées de `SetTexCoord` (le jeu, lui, retourne
    l'image). Il les retourne maintenant (`pygame.transform.flip`).
  - `T.CornerFrame(frame, size, out, layer)` : les quatre ornements + un filet doré (couleur du métal du thème) posé
    sur le trait extérieur de l'ornement ; `T.Border` l'utilise (fenêtres, menu de la minicarte), le carnet aussi
    (ornements de 45 px sur la reliure). L'ancien filet sombre intérieur est retiré.
- **Tests :** ruff OK ; `tests/wow_dev_sandbox` et tests d'addon de `tests/gaming_hud` OK ; captures du bac à sable
  (fenêtre de dégâts, carnet) regardées. SIMULÉ : un coup d'œil en jeu (Retail découverte) reste à faire.

## 2026-12-09 — Onglet « Outils externes » (ex-ArtCraft) : outils de la machine et plan de redéploiement

- **Agent :** Cloud
- **Fichiers :** `modules/artcraft/outils.py` (nouveau), `module.py`, `README.md`, `core/web/artcraft_tool.js`,
  `artcraft_tool.css`, `dashboard.html`, `config/local.example.yaml`, `tests/artcraft/test_outils.py` (nouveau),
  `tests/artcraft/test_suite.py`, `logs/CHANGELOG_DEV.md`.
- **Raison :** idée d'Ov3rLoRd : renommer l'onglet ArtCraft en « Outils externes » et y ranger, de la même façon,
  n8n et les autres outils déjà utilisés (IA, Claude, OBS, Battle.net…), légalement, pour faciliter un
  redéploiement complet.
- **Fait :**
  - 15 outils en 5 familles (IA locale, Claude, création et diffusion, jeu, socle) : détection (dossier déclaré,
    emplacements standard, PATH, paquet du Store), version lue en arrière-plan, Ouvrir (programme, fenêtre de
    commande, ou onglet Développement pour Claude Code local), Dossier, page officielle, commande npm à copier.
    Le Hub n'installe rien de ces outils (winget absent de ce Windows 10 ; pas d'automatisation d'installateurs).
  - Plan de redéploiement : `data/artcraft/redeploiement.md` + `.json` (outils, versions, emplacements, suite
    ArtCraft, modèles Ollama).
  - Pastilles à initiales par famille : aucun logo de marque versé au dépôt. Emplacements personnels dans
    `config/local.yaml` (`artcraft.outils_dossiers`), non versionné.
  - Hors dépôt : n8n 2.50.8 installé dans `D:\n8n` avec un Node 24 LTS portable (empreinte SHA-256 vérifiée ; un
    module natif de n8n ne compile pas encore sous Node 26), lanceur `lancer_n8n.bat` (écoute sur 127.0.0.1:5678,
    télémétrie coupée), raccourci « n8n (local) » sur le bureau.
- **Tests :** ruff OK ; `tests/artcraft` OK (4 nouveaux tests) ; onglet regardé dans le Hub d'essai (5760) :
  14 outils sur 15 trouvés avant la fin de l'installation de n8n.

## 2026-12-09 — WoW Assistant : lecture d'état protégée par un verrou (CI Ubuntu rouge sur 772f167)

- **Agent :** Cloud
- **Fichiers :** `modules/gaming_hud/adapters/wow_retail.py`, `logs/CHANGELOG_DEV.md`.
- **Raison :** CI Ubuntu rouge : `test_busy_port_degrades_the_overlay_not_the_module` (KeyError 'character'),
  1 échec sur 1 574, vert en local (Windows et WSL).
- **Cause :** course entre le thread de lecture du module et un appel `read()` : le premier voit le fichier comme
  nouveau (`refresh()`), le second le voit déjà lu avant que le premier ait rangé le contenu, et renvoie un état
  vide. Possible aussi en vrai (Hub et overlay qui lisent pendant la boucle).
- **Fait :** `read_state` fait `refresh` + fusion + copie sous un `threading.Lock`.
- **Tests :** `tests/gaming_hud/test_obs_hud.py` OK.

## 2026-12-09 — Outils externes : icônes officielles et mise en page aérée

- **Agent :** Cloud
- **Fichiers :** `modules/artcraft/icones.py` (nouveau), `outils.py`, `module.py`, `core/web/artcraft_tool.js`,
  `artcraft_tool.css`, `dashboard.html`, `tests/artcraft/test_outils.py`, `logs/CHANGELOG_DEV.md`.
- **Raison :** demandes d'Ov3rLoRd : étendre le bouton « Icônes officielles » d'ArtCraft aux outils externes, et
  repositionner l'onglet « que ça se marche moins dessus ».
- **Fait :**
  - Icônes prises dans les fichiers déjà installés, rien n'est téléchargé : ressources du programme Windows (lecteur
    PE en bibliothèque standard, fichier projeté en mémoire), icône livrée à côté (Ollama `app.ico`), favicon de
    l'interface web (n8n, ComfyUI), logo du paquet Microsoft Store (Claude, partagé avec Claude Code et le
    lanceur local). Marges transparentes recadrées, PNG 128 px dans `data/artcraft/icons/outils/` (hors dépôt).
    llama.cpp n'a pas d'icône ; celle du programme de Hermes est le lanceur Python générique : écartée. Les deux
    gardent leur pastille à initiales.
  - Mise en page : en-tête sur deux lignes, encadré et barre espacés, familles soulignées en petites capitales,
    cartes plus aérées, nom de famille plus répété dans chaque carte.
- **Tests :** ruff OK ; `tests/artcraft` OK (3 nouveaux tests) ; capture Playwright de l'onglet dans le Hub d'essai
  (5760) : 15 outils sur 15, 13 icônes.

## 2026-12-10 — Page de présentation : fond du soir en bas de page, icône d'onglet, mention du concours

- **Agent :** Cloud
- **Fichiers :** `docs/wow-assistant/style.css`, `index.html`, `en/index.html`, `fond-soir.jpg` (nouveau),
  `favicon.svg`, `favicon-32.png`, `favicon.ico`, `apple-touch-icon.png` (nouveaux), `THIRD_PARTY.md`,
  `logs/CHANGELOG_DEV.md`.
- **Raison :** demandes d'Ov3rLoRd. Le panorama du haut disparaît en descendant : une seconde image apparaît
  progressivement en bas de page. Le logo s'affiche dans l'onglet. Le concours ASUS est mentionné.
- **Fait :**
  - Fond du bas : le même monde à la nuit tombée (campement sur la colline, lumières de la vallée), généré en local
    (FLUX.1 schnell, RTX 5060 Ti, graine 2703, 6 propositions dans `D:\ComfyUI\essais\fonds_bas`). `body::after`
    en fondu par masque, voilé derrière le texte.
  - Icône d'onglet : le logo Yin et Yang (SVG, PNG 32, ICO, 256 pour les téléphones), pages FR et EN.
  - Pied de page : « Perfectionné pendant l'ASUS Agent Computer Challenge », en texte seulement, avec la mention de
    marque. Pas de logo ASUS sans accord écrit (conditions du site d'ASUS). Les sources de presse sont dans la
    branche locale `presse-concours`.
- **Tests :** capture Playwright de la page servie en local (Edge, 1440 px) : fondu visible sous « Vie privée »,
  pied de page lisible, 3 icônes déclarées.

## 2026-12-10 — Simulateur de la page, guide de démarrage, réglage des recherches de Hermes

- **Agent :** Cloud
- **Fichiers :**
  - page : `docs/wow-assistant/{index.html,en/index.html,style.css,fond.js,sim.js}`, `docs/captures/wow_assistant/sim/`
    (30 captures + 2 manifestes), `personnage.png` ;
  - appli : `modules/gaming_hud/app/{guide.py (nouveau),hermes_bridge.py,tabs_hermes.py,settings.py,main.py,ui.py,
    tabs_reports.py,README.md}` ;
  - tests : `tests/gaming_hud/{test_guide.py (nouveau),test_hermes.py}`.
- **Raison :** demandes d'Ov3rLoRd. Fondus de fond pilotés par le défilement ; capture d'accueil remplacée par un
  simulateur cliquable ; aide aux débutants pour choisir et installer un modèle ; limite d'outils réglable.
- **Fait :**
  - **Fonds** : panorama de jour plein en haut, effacé à 47,5 % du défilement ; campement du soir de 52,5 % à 100 %
    (`fond.js`, fonds fixes ; sans script, le panorama reste).
  - **Simulateur** : les onglets de la capture sont cliquables (`sim.js`).
    - Classic Era : Dreådy et ses vraies sauvegardes, sacs et métiers complétés.
    - Retail (SIMULÉ) : Dreådy (personnage, apparence, équipement T0.5 rendu par le moteur 3D avec les fichiers de
      Classic Era) placé dans une vraie sauvegarde Retail, une clé Mythique+ inventée (faux journal de combat lu par les
      vrais lecteurs), deux semaines d'historique inventées.
    - Captures faites hors écran par l'appli.
  - **Guide de démarrage** (`guide.py`), proposé une fois au lancement et rouvrable dans Paramètres > Jeu :
    - détection locale de la mémoire et des cartes graphiques (plusieurs cartes NVIDIA additionnées, mémoire unifiée
      Ryzen AI Max) ;
    - modèle Ollama conseillé (noms et tailles vérifiés dans le registre d'Ollama) ;
    - installation pas à pas, autre PC ou service en ligne, voix.
  - **Hermes** : réglage « Recherches » (5 à 40 outils) et « Web d'abord ». C'est une consigne jointe à la question,
    car l'API de Hermes n'a pas de limite par question.
  - **Bilans** : les ✓/✗ (absents de la police) deviennent « tué » / « raté ».
- **Mesures :**
  - processeur seul (i7-8700K, `num_gpu` 0) : qwen3:4b 11,8 jetons/s, 30B-A3B 14,5 jetons/s ;
  - banc Gunnm à 20 outils avec « web d'abord » : qwen4 18/20 (14 recherches web), qwen3-27b 14/20.
- **Tests :**
  - `test_guide.py` : conseil par machine, mémoire unifiée, pages, dessin et fermeture ;
  - `test_hermes.py` : consigne de recherche ;
  - Playwright (Edge) : 14 et 16 onglets cliquables, changement de version, FR et EN, aucune erreur JavaScript.

## 2026-12-10 — Simulateur de la page : les 5 versions, panneaux remplis, liens Contact et À propos

- **Agent :** Cloud
- **Fichiers :** `docs/wow-assistant/{index.html,en/index.html,style.css,sim.js}`, `docs/captures/wow_assistant/sim/`
  (76 captures + 5 manifestes), `modules/gaming_hud/app/tabs_data.py`, `logs/CHANGELOG_DEV.md`.
- **Raison :** demandes d'Ov3rLoRd. Aucun panneau vide dans le simulateur, les 5 versions du jeu, et les sections
  « Un problème, une idée ? » et pied de page joignables depuis la barre du haut.
- **Fait :**
  - **Simulateur** : boutons Retail, WoW Forever, MoP Classic, TBC Anniversary et Classic Era ; une version dont les
    captures manquent cache son bouton. Chaque version ne montre que les onglets qui existent dans son jeu.
  - **Contenu SIMULÉ** sur les vraies sauvegardes de chaque version, avec Dreådy :
    - réputations, monnaies, verrouillages (instances et boss lus dans les tables du jeu), Mythique+ et Grande
      Chambre forte (Retail) ;
    - combats de boss par version (Bilans, Bestiaire, timers d'Orihime), alertes et dernières phrases d'Orihime ;
    - tâches de la semaine, activité récente, session, prix de l'hôtel des ventes ;
    - Forever et MoP : Dreådy et ses sacs repris de Classic Era, hauts faits et montures en partie obtenus ;
      TBC : le druide de niveau 70 renommé Dreådy.
    - Rien n'est écrit dans les fichiers de l'utilisateur : copies temporaires pour la semaine, Orihime et le marché.
  - **Appli** : en Classic Era et TBC (pas de hauts faits), la 4e courbe de l'historique montre le niveau.
  - **Barre du haut** : liens « Contact » et « À propos » (FR et EN), marge d'ancre sous l'en-tête fixe.
- **Tests :** simulateur testé dans Edge (Playwright), FR et EN : 5 versions, onglets cliquables, aucune erreur.

## 2026-12-10 — Site : la racine renvoie vers la page ; simulateur : vues 3D toutes chargées

- **Agent :** Cloud
- **Fichiers :** `docs/index.html` (nouveau), `tests/test_presentation_page.py`, `docs/captures/wow_assistant/sim/`,
  `logs/CHANGELOG_DEV.md`.
- **Raison :** signalé par Ov3rLoRd. L'adresse du site affichée par GitHub (la racine) donnait une erreur 404 ; dans le
  simulateur, le bestiaire n'avait pas de modèle 3D (créatures inventées) et un modèle n'était pas fini de charger.
- **Fait :**
  - `docs/index.html` : redirection sans script vers `wow-assistant/`, avec un lien de secours ; test ajouté.
  - Captures refaites : créatures du bestiaire prises parmi les vraies créatures des tables du jeu (même thème que le
    raid ou la clé simulés), plus de temps par onglet. Chaque vue 3D (personnage, monture, créature) vérifiée en
    grand sur les 5 versions.
- **Tests :** `tests/test_presentation_page.py` (5 tests), simulateur dans Edge.

## 2026-12-11 — Installateur compilé, navigateur, ArtCraft ↔ Hermes, acides polyprotiques, feuilles du tableur

- **Agent :** Cloud
- **Fichiers :** `scripts/build_installer.py` ; `modules/browser/tauri/` (`src/main.rs`, `src/journal.rs`,
  `src/clavier.rs`, `src/progression.rs` nouveau, `dist/barre.html`, `build.rs`, `capabilities/barre.json`,
  `permissions/autogenerated/{favori,rouvrir_onglet}.toml`, `README.md`) ; `modules/artcraft/suite.py`,
  `modules/artcraft/README.md`, `modules/dev_launcher/hermes_link.py`, `modules/dev_launcher/hermes_rules.py`,
  `tests/artcraft/test_suite.py` ; `modules/chem_lab/{solutions,module,agent}.py`, `modules/chem_lab/README.md`,
  `core/web/chem_app.{html,js}`, `tests/chem_lab/test_solutions_poly.py` (nouveau) ;
  `modules/data_lab/{formula,workbooks,module,agent}.py`, `modules/data_lab/README.md`,
  `core/web/data_app.{html,js,css}`, `tests/data_lab/test_sheets.py` (nouveau) ; `PROJECT_STATUS.md`,
  `ARCHITECTURE_MAP.md`, `logs/CHANGELOG_DEV.md`.
- **Raison :** chantiers que l'agent peut mener seul, demandés par Ov3rLoRd (« enchaîne-les tous »), avec son
  accord pour les téléchargements (Inno Setup, Python « embed »).
- **Fait :**
  - **Installateur** : compilé en local (Inno Setup 6.7.4, Python 3.11.9 embed, dans `D:\Outils-build`, hors
    dépôt). `proxy_tools` n'a pas de paquet binaire : il est construit sur place (`pip wheel`) puis passé par
    `--find-links`. Installation et désinstallation silencieuses, imports et lancement vérifiés. Pas de Release.
  - **Navigateur** : Ctrl+Shift+T rouvre les 25 derniers onglets fermés ; barre de favoris lue dans
    `bookmarks.json`, étoile et Ctrl+D ; pourcentage des téléchargements (WebView2 BytesReceivedChanged).
  - **ArtCraft ↔ Hermes** : chemin du serveur MCP rendu absolu et corrigé tout seul après une mise à jour
    (`hermes_link.refresh_server`) ; règle ArtCraft détaillée dans `SOUL.md`. Le test d'installation n'écrit plus
    dans la vraie configuration de Hermes (`HERMES_HOME` temporaire).
  - **Chimie** : acides polyprotiques (pH exact par les fractions α_i, formes, répartition, titrage à plusieurs
    équivalences, outil `chem_polyacid`), choix « acide polyprotique » dans Titrage simulé.
  - **Tableur** : plusieurs feuilles (onglets, `Feuil2!A1`, `'Mes ventes'!B2:B9`, renommage suivi dans les
    formules, import .xlsx de toutes les feuilles, enregistrement `sheet_name` + `sheets`). Les outils des agents
    gardent désormais les feuilles, largeurs et graphiques d'un classeur quand ils y écrivent.
- **Tests :** `cargo test --release` (16) ; essais réels : navigateur piloté (favori, onglet rouvert,
  téléchargement de 12 Mo), page Chimie et page Données sur le Hub de test 5760 (Edge, Playwright, aucune erreur) ;
  `hermes mcp test` sur les 10 serveurs ArtCraft ; ruff propre ; suite Windows complète et WSL : voir le commit.
- **Hors dépôt :** configuration de Hermes (`config.yaml` : chemin WordCraft ; `SOUL.md`), sauvegardes faites ;
  addons HermesAssistant recopiés dans les 5 versions du jeu.

## 2026-12-11 — Cartographe (traceur GPS, nos cartes), frise du jeu dans Orihime, coffre des personnages

- **Agent :** Cloud
- **Fichiers :** nouvel addon `modules/gaming_hud/addon/Cartographe/` (Core, Position, Tracker, Landmarks, MapView,
  WorldMap, UI, Media) ; `Orihime/Timeline.lua` (+ Core, Diag, Timers, toc) ; `HermesAssistant/Vault.lua` (+ toc,
  Waypoint) ; `app/carto_export.py`, `app/ui.py` (bouton « Exporter mes cartes »), `app/orihime.py`,
  `app/orihime_voice.py`, `addon_install.py`, `report.py`, `scripts/build_installer.py`, `scripts/gen_carto_icon.py`,
  `wow_dev_sandbox/audit.py` ; tests `test_cartographe.py`, `test_carto_export.py`, `test_addon_modules.py`.
- **Raison :** demande d'Ov3rLoRd : un vrai traceur GPS que le joueur met en marche (/carto rec), des cartes générées
  par nos trajets (donjons, raids, toute zone), puis les suites de l'étude des addons (frise Retail, coffre).
- **Décisions :** le Cartographe ne lit que ce que le jeu donne (C_Map.GetPlayerMapPosition, sinon UnitPosition en
  mètres du monde) ; là où le jeu ferme la position (beaucoup d'instances), il le dit et ne note rien. Repères appris
  en jouant (vols via C_TaxiMap, fenêtres de PNJ, récolte par le nom du sort, vignettes Retail), aucun identifiant
  de sort écrit en dur. Frise d'Orihime : C_EncounterTimeline et ENCOUNTER_WARNING (Retail 12.x), valeurs secrètes
  ignorées, avertissement non répété à l'écran quand le jeu l'affiche déjà. Export SVG sans nom de personnage.
- **Tests :** ruff propre ; suite Windows complète EXIT=0 ; wds_audit 51 profils, 0 erreur, 0 avertissement (SIMULÉ).
  Essai en jeu : À FAIRE (Retail découverte ; position en instance à vérifier avec /carto diag).

## 2026-12-11 — Artisan, base communautaire d'Aether Quest, textes anglais, mêmes commandes partout

- **Agent :** Cloud
- **Fichiers :** nouvel addon `modules/gaming_hud/addon/Artisan/` (Core, Book, Tooltip, UI, Media) ;
  `scripts/aq_community.py`, `modules/gaming_hud/community/aetherquest/README.md`, `AetherQuest/Communaute.lua`
  (+ toc) ; `HermesAssistant/Chat.lua` (`Chat.Canonical`), `HermesAssistant.lua`, `Minimap.lua`, `Locale.lua`
  (+230 textes anglais) ; dispatcheurs d'Aether Quest, Orihime, Cartographe ; messages oui/non reformulés ;
  `scripts/gen_carto_icon.py` renommé `gen_addon_icons.py` (+ enclume) ; listes d'addons de l'appli, audit du bac
  à sable ; `THIRD_PARTY.md` ; tests `test_artisan.py`, `test_aq_community.py`, `test_cartographe.py`.
- **Raison :** suite demandée par Ov3rLoRd : artisan, base communautaire, textes anglais, et uniformiser les
  commandes (/ha icon contre /aq icone…).
- **Décisions :**
  - Commandes : le nom français reste la référence ; `icon`/`icône`, `help`/`?`, `window`/`fenêtre`,
    `debug`/`diag` mènent au même endroit dans les 5 addons (`/ha icon` devient `/ha icone`, `/ha debug`
    devient `/ha diag`, anciens noms acceptés). `Canonical` ne met en minuscules que A–Z : `string.lower`
    dépend de la langue du système et abîmait « ê ».
  - Artisan : rien n'est fabriqué ni acheté. Il recopie les recettes apprises que Hermes lit déjà. Composants
    possédés : coffre des personnages. Coût et marge : prix relevés par le joueur, après la part de l'HV (5 %).
    Les manquants vont dans la liste d'achats de Hermes, sur ordre du joueur.
  - Base communautaire : contributions Apache-2.0 revérifiées par la liste blanche de l'export. Correction au
    passage : en JSON les numéros d'objectif sont du texte, ils étaient perdus. Le paquet est une source à part,
    citée, marquée comme paquet (jamais dans la base apprise), découpée en fonctions de 1 500 quêtes (limite
    des constantes Lua).
- **Tests :**
  - ruff propre ; suite Windows complète EXIT=0 ;
  - wds_audit 51 profils, 0 erreur, 0 avertissement (SIMULÉ) ;
  - 230 textes anglais contrôlés par deux tests « client anglais ».
  - Essai en jeu : À FAIRE.

## 2026-12-12 — Hermes Agent 1.0.2 : compatibilité, questions de Hermes, précisions en cours ; icônes du Hub

- **Agent :** Cloud
- **Fichiers :** `modules/gaming_hud/app/hermes_bridge.py`, `chatview.py`, `widgets_builtin.py`, `tabs_hermes.py`,
  `i18n_en.json` ; `modules/artcraft/outils.py`, `icones.py`, `core/web/artcraft_tool.css` ; tests
  `test_hermes.py`, `test_outils.py`.
- **Raison :** Ov3rLoRd a demandé de mettre Hermes Agent à jour (0.23.2 → 1.0.2), de vérifier la compatibilité,
  d'exploiter ses nouvelles capacités dans WoW Assistant et l'overlay. Il a aussi demandé des icônes sans fond de
  couleur et une vraie icône pour les outils qui n'en avaient pas.
- **Compatibilité vérifiée dans le code de la 1.0.2 avant installation :** les 24 routes de l'API sont identiques,
  ainsi que les événements du flux, les options `-z` / `-t` / `--reasoning`, `hermes mcp add`, `gateway restart`,
  le dossier des skills et les noms des groupes d'outils.
- **Changements :**
  - Autorisations : la passerelle « authority » de la 1.0 exige `request_id` + `execution_generation`. Le pont
    les renvoie ; en cas de refus (400/409), il relit `pending_controls` et renvoie l'identité exacte.
  - Questions de Hermes (`clarify.request`) : une carte dans l'onglet et l'overlay, avec un clic sur un choix ou
    une réponse libre dans la saisie.
  - Écrire pendant que Hermes travaille envoie une précision (`/v1/runs/{id}/steer`), sans attendre la fin.
  - Onglet Hermes : ligne « Questions et précisions ».
  - `tool_search` / `tool_describe` (recherche d'outils de la 1.0) affichés en français.
- **Hub :**
  - Icône de llama.cpp lue dans l'interface web rangée dans `llama-server-impl.dll`, rien de téléchargé ;
    variante claire, pas l'icône de Hugging Face qui s'y trouve aussi.
  - Icône de Hermes prise dans son propre dossier ; carte « agent local de Nous Research ».
  - Plus de fond de couleur derrière un logo : la règle CSS `.outil.ia` l'emportait sur `.has-img`.
- **Tests :**
  - ruff propre ; tests ajoutés (autorisations 1.0, nouvel essai, questions, précisions, icône de llama.cpp).
  - Essai RÉEL avec la passerelle 1.0.2 (FAIT-TESTÉ) : capacités lues, 55 skills dont wow-coach, réponse reçue,
    outil wow_character utilisé (« Dreådy, niveau 60 »).
  - Questions et précisions : testées contre un faux serveur seulement.
- **Reste :** les dépendances Python de Hermes 1.0.2 ne s'installent pas : `uv` ne peut pas supprimer un dossier
  `.data` (pypng / qrcode / pywin32 / pillow_heif) « utilisé par un autre processus ». C'est probablement
  l'analyse de l'antivirus. Hermes tourne sur le code 1.0.2 avec les anciennes dépendances. À refaire par
  Ov3rLoRd : `hermes update`, ou `hermes pm install`, puis `hermes gateway restart`.

## 2026-12-12 — Refonte visuelle du Hub (passes 1 à 5, branche ui-refonte fusionnée)

- **Agent :** Cloud
- **Fichiers :** `core/web/tokens.css` (nouveau), `core/web/dashboard.css`, `<link>` de tokens.css dans les 11 pages
  `core/web/*.html`.
- **Raison :** Ov3rLoRd a demandé de sortir du « look généré par IA » : une identité d'outil d'ingénierie
  local, sobre, lisible et hiérarchisée. Méthode demandée : Opus spécifie et relit, Qwen 4 local (Claude Code
  sur Ollama) écrit le code, puis ruff et pytest après chaque passe.
- **Changements :**
  - jetons communs : couleurs des deux thèmes, 5 tailles de texte, espacements de 4 à 32 px, 2 rayons, ombres ;
  - dashboard.css passe entièrement sur ces jetons ;
  - Accueil : l'état de charge en tête, les autres sections ouvertes séparées par un filet, des titres en petites
    capitales et les pourcentages en police à chasse fixe ;
  - onglets et sous-onglets plats soulignés ;
  - l'orange est réservé aux alertes (encadrés d'information neutres, onglet Développement en cyan) ;
  - cartes de l'onglet Outils neutres, avec un filet vert seulement pour « installé ».
- **Tests :**
  - ruff propre, suite complète verte après chaque passe ;
  - script de contrôle : les 241 sélecteurs et 107 règles de mise en page de dashboard.css sont inchangés ;
  - captures en thème sombre et clair sur un Hub de test (port 5760).
- **Reste :** les feuilles de style des studios (calculatrice, pixel, audio, chimie…) gardent leurs propres
  couleurs ; icônes au trait à faire avec ArtCraft.

## 2026-12-14 — Suites des 7 reviews externes (étapes 1 à 4)

- **Agent :** Cloud
- **Fichiers :** `CLAUDE.md`, `AGENT_HANDOFF.md`, `pyproject.toml`, `modules/gaming_hud/app/**` (88 fichiers),
  `modules/gaming_hud/addon/HermesAssistant/` (HermesAssistant.lua, Meter.lua, Auction.lua, Locale.lua),
  `modules/gaming_hud/addon/Orihime/Core.lua`, `modules/gaming_hud/addon/README.md`,
  `docs/wow-assistant/index.html` et `en/index.html`, `PROJECT_STATUS.md`, tests de `tests/gaming_hud/`.
- **Raison :** reviews de 7 IA transmises par Ov3rLoRd ; il a demandé les étapes 1 à 4 du plan proposé.
- **Changements :**
  - la consigne de recopie vers `D:\Hermes-Agent\wow_assistant_v9` (dossier supprimé) est retirée ;
  - `app/` passe au correcteur : un commit mécanique (ruff --fix, ruff format, CRLF gardés), puis les cas à la
    main ; S110, S112 et S310 restent ignorés pour `app/`, avec la raison dans pyproject.toml ;
  - vrai bug trouvé : dans le simulateur de talents par paliers (MoP), chaque clic recevait le niveau de la
    dernière rangée (90) ; corrigé, avec un test qui le reproduit ;
  - cohabitation des addons avec Details/Recount/Skada, Auctionator/TSM, Questie et DBM/BigWigs (détection par
    `IsAddOnLoaded`, sans lire leur code) ; `/ori cohabitation` ;
  - section « Comment ce projet est fait » sur la page publique (FR/EN).
- **Tests :** ruff propre sur tout le dépôt ; suite Windows complète verte ; clone propre sous WSL vert ; CI
  verte après la poussée (d4e238f). La cohabitation est SIMULÉE (faux jeu lupa) : essai en jeu à faire.

## 2026-12-15 — Onglet Développement : Qwen Code et OpenCode à côté de Claude Code

- **Agent :** Cloud
- **Fichiers :** `modules/dev_launcher/launch.py`, `modules/dev_launcher/module.py`, `core/web/dev.js`,
  `core/web/dashboard.html`, `tests/dev_launcher/test_dev_launcher.py`, `THIRD_PARTY.md`, `PROJECT_STATUS.md`,
  `AGENT_HANDOFF.md`.
- **Raison :** Ov3rLoRd a demandé d'intégrer Qwen Code et OpenCode au lanceur (proposition « Agent de code
  local ») : les consignes de Claude Code sont lourdes pour les modèles locaux.
- **Changements :**
  - choix de l'agent dans le formulaire (Claude Code, Qwen Code, OpenCode) ; les mêmes réglages (modèle, moteur,
    contexte, dossier, MCP, confirmation, outils essentiels) s'appliquent aux trois ;
  - Qwen Code : variables OpenAI vers le moteur local, réglages dans `data/dev_launcher/qwen` (QWEN_HOME, sans
    statistiques d'usage ni mise à jour automatique), notre fichier MCP passé tel quel ;
  - OpenCode : config écrite à chaque lancement (`data/dev_launcher/opencode.json`, OPENCODE_CONFIG), jamais
    dans les réglages globaux du joueur ;
  - le .bat était écrit en `\r\r\n` (write_text ajoutait un `\r`) : corrigé pour les trois agents.
- **Essais réels (Ollama, qwen3-coder:30b-a3b-64k) :**
  - les deux agents appellent notre outil de calcul et écrivent le fichier demandé, en mode sans fenêtre ;
  - les deux s'ouvrent dans le terminal du Hub de test (port 5760), avec la demande d'autorisation ;
  - Qwen Code avec `--bare` n'avait pas d'outil d'écriture : le modèle a écrit dans le WSL ; remplacé par
    `--core-tools` et `--exclude-tools` ;
  - OpenCode suivait la variable PWD héritée : dossier passé en argument, PWD vidée ;
  - OpenCode donne tous les outils MCP dès le départ : avec le serveur du JRPG (mcp_extra), 1 écriture
    réussie sur 4 ; avec nos 12 serveurs, 4 sur 4 ; Qwen Code (outils chargés à la demande) 4 sur 4 avec les
    13. Les outils essentiels d'OpenCode laissent donc de côté les serveurs d'autres dépôts.
- **Tests :** voir l'entrée de commit (ruff, suite Windows, clone WSL).
- **Reste :** les tâches confiées par Hermes utilisent toujours Claude Code ; le banc comparatif des trois
  agents sur les mêmes tâches est à faire.

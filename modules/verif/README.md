# Réponses vérifiées (`aethertwin_verif`)

Serveur MCP d'outils qui **comptent, cherchent et citent** au lieu de laisser un modèle estimer (point 9 de
`PROJECT_STATUS.md`, d'après les essais de modèles locaux : un modèle sans outil estime un compte, se trompe de
version du jeu et invente des fonctions).

| Outil | Ce qu'il rend |
|---|---|
| `verif_count` | compte exact d'un texte : caractères, mots, lignes, lettres, chiffres, occurrences |
| `verif_grep` | recherche exacte dans le dépôt (et les dossiers de `AETHERTWIN_VERIF_ROOTS`) : nombre total d'occurrences et chaque ligne avec `fichier:ligne` |
| `verif_python_api` | une fonction, classe ou un module Python existe-t-il vraiment ici ? signature, version ; sinon noms proches réels |
| `verif_lua_api` | API Lua de WoW documentée par **le jeu installé** (`Blizzard_APIDocumentationGenerated`, lue dans ses fichiers) : fonctions, événements, tables, pour la version choisie (`_retail_`, `_classic_era_`…) |
| `verif_edge_values` | valeurs limites à essayer avant de déclarer un code juste |
| `verif_game_ref` | base de référence du **jeu installé** : sorts et effets, objets, hauts faits, monnaies ; nom français des tables du jeu, nom anglais de SimulationCraft (sorts, équipement), numéro, et la source de chaque nom |
| `verif_lexicon` | lexique français / anglais vérifié des sorts et de l'équipement, doublons regroupés avec leurs numéros |
| `verif_rotation` | priorités d'une spécialisation d'après la **liste d'actions par défaut de SimulationCraft** (GPL), chaque action reliée à son sort (numéro, anglais, français), avec conditions et commentaires des auteurs |

`verif_lua_api` lit la documentation dans le stockage du jeu (lecture seule) grâce à la liste wow-listfile déjà en
cache pour la vue 3D, puis garde un index par version dans `modules/gaming_hud/app/cache/api_docs/` (rien de
redistribué). Mesure du 08/12 : Retail 12.1.7.71319, 623 fichiers, 5 983 fonctions, 1 819 événements, 1 649 tables,
index construit en 5,3 s. Les anciennes fonctions globales (Classic surtout) n'y figurent pas toujours : l'outil le
dit au lieu de conclure.

WoW Assistant envoie aussi désormais la **version exacte du jeu** en tête de chaque question à Hermes
(`features.version_note`) et dans `wow_character`.

    .venv\Scripts\python.exe -I modules\verif\mcp_server.py      (stdio, aucune écoute réseau, lecture seule)

## Base de référence, lexique et priorités (08/12)

- **Noms français** : tables du jeu installé (`SpellName`, `ItemSparse`, `Achievement`, `CurrencyTypes`) pour la
  version du dossier choisi dans WoW Assistant ; index gardé par version dans
  `modules/gaming_hud/app/cache/game_reference/`. Mesure sur Retail 12.1.7.71319 : 420 128 sorts (11,6 s la
  première fois), 176 633 objets (18,4 s), 14 289 hauts faits, 1 555 monnaies ; ensuite lu dans le cache.
- **Noms anglais** : le jeu n'est installé qu'en français ; les noms anglais viennent des données générées par
  SimulationCraft (32 092 sorts et 116 346 objets d'équipement, build 12.1.7.71319, le même que le jeu). Si le
  build diffère, la réponse le signale. Les objets courants (« Pierre de foyer ») et les quêtes n'ont pas de nom
  anglais : l'outil le dit.
- **Titres de quêtes** : absents des tables du jeu (le serveur les envoie) ; la base apprise d'Aether Quest les a.
- **Priorités** : `ActionPriorityLists/default/<classe>_<spécialisation>.simc` de SimulationCraft, lu dans l'ordre
  (avant le combat, liste principale, sous-listes dans l'ordre d'appel). Classe et spécialisation en français ou
  en anglais. Les soigneurs n'ont souvent pas de liste : l'outil le dit. Les listes supposent les talents de la
  simulation ; Hermes doit le rappeler.

Les fichiers de SimulationCraft sont téléchargés à la demande (voir `THIRD_PARTY.md`) ; hors ligne, l'ancienne
copie sert et la réponse porte `stale`.

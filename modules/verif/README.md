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

`verif_lua_api` lit la documentation dans le stockage du jeu (lecture seule) grâce à la liste wow-listfile déjà en
cache pour la vue 3D, puis garde un index par version dans `modules/gaming_hud/app/cache/api_docs/` (rien de
redistribué). Mesure du 08/12 : Retail 12.1.7.71319, 623 fichiers, 5 983 fonctions, 1 819 événements, 1 649 tables,
index construit en 5,3 s. Les anciennes fonctions globales (Classic surtout) n'y figurent pas toujours : l'outil le
dit au lieu de conclure.

WoW Assistant envoie aussi désormais la **version exacte du jeu** en tête de chaque question à Hermes
(`features.version_note`) et dans `wow_character`.

    .venv\Scripts\python.exe -I modules\verif\mcp_server.py      (stdio, aucune écoute réseau, lecture seule)

Restent à faire : base de référence du jeu (sorts, objets, buffs) avec lexique français / anglais tirée des
tables du jeu installé, et priorités de spécialisation d'après les listes d'actions de SimulationCraft.

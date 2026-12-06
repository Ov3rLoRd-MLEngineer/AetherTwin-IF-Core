# wow_dev_sandbox — WowDevSandbox

Bac à sable pour développer et vérifier **nos addons** sans lancer le jeu. Il simule une session de jeu complète :
un personnage, ses sacs, son équipement, ses quêtes, une API de jeu en Lua 5.1 (le même Lua que le client), et
un faux dossier d'installation que **WoW Assistant** prend pour le vrai jeu.

Tout est local. Les données du jeu (objets, classes, sorts, cartes) sont lues dans les fichiers de **votre**
installation au moment de construire les profils ; rien du jeu n'est copié dans le dépôt.

## Ouvrir

- Tableau de bord → onglet **Outils** → sous-onglet **WowDevSandbox** → **Ouvrir WowDevSandbox**.
- Ou la carte du module, bouton « Lancer » (fenêtre pygame 1700×1010).

## La fenêtre

| Zone | Contenu |
|---|---|
| Barre du haut | `/reload`, Combat simulé, Journal de combat (marche / arrêt, comme `/combatlog`), Enregistrer (écrit les SavedVariables), Lancer WoW Assistant, Rapport, Reconstruire les profils, Analyse complète |
| Écran de jeu | 1280×720 : les fenêtres des addons, la minicarte avec leurs icônes, les infobulles ; clic, molette et clavier passent aux addons |
| Profils | à droite : toutes les classes de chaque version, niveau maximum, équipement complet, 10 quêtes, 2 métiers |
| Discussion | en bas, grande et défilable (molette) : messages des addons, erreurs Lua, commandes ; la ligne de saisie accepte `/commandes` et texte |

## Les profils

51 personnages simulés, un par classe et par version installée :

| Version | Niveau | Classes |
|---|---|---|
| Retail | 90 | 13 |
| Classic (MoP) | 90 | 11 |
| TBC (Anniversary) | 70 | 9 |
| Classic Era | 60 | 9 |
| Forever | 60 | 9 |

Ils sont construits une fois depuis les tables du jeu puis gardés dans `data/wow_dev_sandbox/profiles/` (ignoré par
Git). « Reconstruire les profils » les refait, par exemple après une mise à jour du jeu.

## Le combat simulé

Le bouton **Combat simulé** fait un combat contre le Geôlier de l'Ethereum (pnj 23008, niveau 70). Les addons
reçoivent `COMBAT_LOG_EVENT_UNFILTERED` comme en jeu ; si le journal de combat est allumé, les lignes sont aussi
écrites dans `Logs/WoWCombatLog.txt` du faux dossier, au format avancé du jeu. Le bestiaire de WoW Assistant les
lit comme un vrai journal.

## Analyse complète

Le bouton **Analyse complète** (ou l'outil `wds_audit`, ou `python -m modules.wow_dev_sandbox.audit [profils…]`)
fait à la chaîne, pour chaque profil, ce qu'on vérifierait à la main :

- les données du personnage : niveau, emplacements d'équipement, objets (nom, icône, niveau requis, place, armure
  et armes permises à la classe), sacs, quêtes, métiers, sorts, spécialisation, zone ;
- le chargement des addons : erreurs Lua, fonctions de l'API simulée qui manquent ;
- toutes les commandes `/…` des addons, puis les sous-commandes trouvées dans leur aide ;
- chaque élément cliquable visible, survolé puis cliqué, et les fenêtres qui s'ouvrent à leur tour (les boutons
  « fermer » en dernier, jamais ceux qui effacent ou réinitialisent) ; saisie dans les champs, molette ;
- les textes plus larges que leur cadre (coupés) et les fenêtres hors de l'écran ;
- un combat avec journal, lu par le bestiaire de WoW Assistant ;
- un `/reload`, puis les sauvegardes relues par WoW Assistant et comparées au profil.

Le rapport (`data/wow_dev_sandbox/audit/analyse-<date>.md` et `.json`) regroupe les constats : un défaut vu sur
plusieurs profils n'apparaît qu'une fois, avec la liste des profils touchés. Des captures de chaque profil sont
rangées à côté. Compter quelques minutes pour les 51 profils.

## WoW Assistant dans le bac à sable

« Lancer WoW Assistant » démarre l'assistant avec deux variables d'environnement :

- `WOW_ASSISTANT_GAME_PATH` : le faux dossier du jeu (`data/wow_dev_sandbox/world/World of Warcraft/<version>`) ;
- `WOW_ASSISTANT_SANDBOX` : réglages, disposition et discussion de l'assistant rangés dans le bac à sable, pour ne
  pas toucher à ceux de tous les jours.

Le faux dossier relie `Data` et `Fonts` à votre installation (jonctions, rien n'est copié) ; les addons du dépôt y
sont **copiés** à chaque démarrage, jamais liés : le bac à sable ne modifie jamais les sources.

## Pour les agents (MCP)

Serveur `aethertwin_wowsandbox` (stdio), branché comme les autres : Claude Code (`claude mcp add -s user`), Hermes
(commande `hermes_register` du module) et les sessions lancées par le lanceur de développement.

| Outil | Rôle |
|---|---|
| `wds_profiles` | liste des profils |
| `wds_start` | démarre une session (profil, addons) |
| `wds_command`, `wds_type` | `/commande` ou texte dans la discussion |
| `wds_chat` | derniers messages |
| `wds_reload` | `/reload` |
| `wds_combat`, `wds_combat_log` | combat simulé, journal de combat |
| `wds_frames`, `wds_click` | fenêtres visibles, clic sur une fenêtre |
| `wds_advance` | fait avancer l'horloge du jeu |
| `wds_report` | erreurs Lua, fonctions de l'API manquantes, évènements vus |
| `wds_audit` | analyse complète de tous les profils (ou de certains), rapport regroupé |
| `wds_saved_variables`, `wds_save` | lire et écrire les SavedVariables |
| `wds_screenshot` | capture PNG de l'écran de jeu |
| `wds_launch_assistant` | lance WoW Assistant sur le faux dossier |

## Limites

- L'API simulée couvre ce dont nos addons ont besoin, pas tout le jeu : `wds_report` liste les fonctions appelées
  qui manquent.
- Pas de rendu 3D ni de vrai serveur : les PNJ, le combat et les quêtes sont des données fixes.
- Les profils ont besoin d'une installation du jeu sur ce PC (dossier choisi automatiquement, ou `WDS_GAME_ROOT`).

Dépendances : lupa (MIT, Lua 5.1 embarqué), pygame (LGPL-2.1). Voir `THIRD_PARTY.md`.

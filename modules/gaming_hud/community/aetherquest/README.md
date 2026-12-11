# Base communautaire d'Aether Quest

Données de quêtes **vues en jeu par les joueurs** et envoyées par eux, sous licence **Apache-2.0** (celle du dépôt).
Rien ne vient d'une base GPL ni d'un site tiers.

## Le circuit

1. Le joueur clique sur « Préparer mes données de quêtes » (WoW Assistant, Réglages > Jeu). Un fichier anonymisé
   `aetherquest-contribution/1` est écrit sur son PC ; il le relit.
2. Il le joint au formulaire « Données de quêtes » des Issues GitHub. Personne d'autre que lui n'envoie quoi que ce soit.
3. Ov3rLoRd récupère le fichier et le relit, puis :

   ```
   .venv\Scripts\python.exe scripts\aq_community.py ajouter chemin\vers\donnees_quetes_....json
   .venv\Scripts\python.exe scripts\aq_community.py construire
   ```

   `ajouter` revérifie tout avec la même liste blanche que l'export (titres, niveaux, donneurs, destinataires,
   objectifs, positions ; rien de marqué « paquet »). Il refuse un autre format ou une autre licence, et compte une
   seule fois le même fichier. `construire` écrit `addon/AetherQuest/Communaute.lua` (`--min 2` pour ne garder que
   les quêtes vues dans au moins deux contributions).

## Dans le jeu

Le paquet est une source à part, comme les paquets locaux. Il complète le guide et il est cité dans `/aq quetes`
(« Communauté Aether Quest »). Rien de lui n'entre dans la base apprise du joueur : `Data.lua` marque chaque table.

Un fichier `<version>.json` par version du jeu (classic, forever, tbc, mists, retail) : quêtes fusionnées, et
`seen` = nombre de contributions où la quête apparaît. Les empreintes des fichiers déjà ajoutés sont gardées.

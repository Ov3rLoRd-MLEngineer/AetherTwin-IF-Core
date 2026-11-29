# Addon HermesAssistant 2.0 (en jeu)

L'addon de WoW Assistant. Il exporte le personnage pour l'application (depuis la 1.0), et remplace désormais
plusieurs addons tiers par les nôtres, au même style « premium » que l'application (titres dorés, fond sombre,
liseré doré, croix rouge) :

| Fonction | Remplace | Commande |
|---|---|---|
| **Carnet des rencontres** : un livre ouvert en vieux papier, commun à tout le compte (deux factions) | notes de joueurs | clic sur l'icône, `/ha carnet`, `/ha note [nom]` |
| **GPS** : flèche dorée, distance, file de points, point suivant à l'arrivée | TomTom | `/ha way …` |
| **Prix de l'hôtel des ventes** : scan complet, prix unitaire minimum, historique, prix dans les infobulles | Auctionator (prix) | bouton « Scanner (Hermes) », `/ha hv` |
| **Compteur de dégâts et de soins** | Recount, Details | `/ha meter`, `/ha meter reset` |
| **Icône de la minicarte** (logo AetherTwin), déplaçable tout autour | — | `/ha icon` (cacher / remontrer) |

## Versions du jeu

Un seul dossier pour toutes : `## Interface: 11509, 20506, 50504, 120105, 120100, 120007, 16001` (Classic Era et
Hardcore 1.15.9, TBC Anniversary 2.5.6, MoP Classic 5.5.4, Retail 12.x, WoW Forever). Chaque fonction teste la
présence des API du jeu plutôt que le nom de la version :

- **Compteur** : sur les versions qui ont `C_DamageMeter` (Retail 12.x, Forever, MoP Classic 5.5.4), les addons ne
  peuvent plus lire le journal de combat ; on lit les chiffres du compteur du jeu **à la fin du combat** (pendant,
  ils sont « secrets »). Ailleurs, notre propre compteur lit le journal de combat (groupe et familiers compris).
- **Clic droit sur un portrait** : nouveau menu du jeu (`Menu.ModifyMenu`) s'il existe, sinon l'ancien
  (`UnitPopup_ShowMenu`).
- **Hôtel des ventes** : `C_AuctionHouse.ReplicateItems` (Retail) ou `QueryAuctionItems` « tout d'un coup »
  (Classic). Le jeu limite le scan complet à un toutes les 15 minutes.
- **GPS d'une quête** (`/ha way quest`) : le jeu donne le prochain point sur Retail ; sur Classic et Forever, Questie
  s'il est installé (lu pendant la partie, rien de Questie n'est copié dans l'addon).

## Le carnet

- **Clic droit** sur le portrait d'un joueur (cible, groupe, raid, nom dans la discussion) → « Ajouter au carnet ».
  La fiche se remplit seule : niveau, classe, race, faction, guilde et rang, lieu, contexte (groupe, donjon, champ de
  bataille…), date. Elle se complète à chaque nouvelle rencontre. La note s'écrit tout de suite ou plus tard.
- **Appréciation** : Sympa / Neutre / À éviter.
- **Alerte** quand un joueur noté rejoint votre groupe, votre raid, ou se trouve sur votre champ de bataille (dans
  votre équipe ou chez l'adversaire, par le tableau des scores).
- **Infobulle** d'un joueur noté : appréciation, nombre de rencontres, début de la note.
- Les membres de vos groupes s'inscrivent seuls (sans alerte) : `/ha carnet auto groupe off` pour l'arrêter. Les
  joueurs des champs de bataille non notés ne sont pas gardés (`/ha carnet auto bg on` pour les garder).
- **Vie privée** : les noms des autres joueurs restent sur votre PC. L'application les lit pour l'agent local
  (outil `wow_players`) mais ne les met ni dans son cache, ni dans le Hub, ni en mode Showcase.

## Pour l'application et l'agent

Tout est dans `HermesAssistantDB` (même fichier que `HermesAssistantCharDB`, écrit au `/reload` ou `/ha save`) :
`players`, `auction`, `waypoints`, `meter`. Lu par `app/addon_account.py` ; quatre outils MCP pour Hermes :
`wow_players`, `wow_auction_prices`, `wow_waypoints`, `wow_damage_meter`. Les prix de nos scans sont aussi une
source de l'onglet Hôtel des ventes (« Hermes (addon) »), à côté de TSM et Auctionator. L'agent guide le joueur en
lui donnant une ligne : `/ha way 37 45.3 60.1 Loups ; 37 50 52 Retour` (plusieurs points séparés par `;`).

## Textures

Dessinées par `scripts/gen_addon_media.py` (Pillow, hasard fixé : relancer redonne les mêmes fichiers), dans
`Media/` : TGA 32 bits non compressés, côtés en puissances de deux. Le logo vient de `core/web/logo-256.png`.
Polices : celles livrées avec le jeu (Morpheus pour les titres, standard sinon), désignées par leur chemin, jamais
copiées.

## Essai en jeu (à faire par le joueur)

Copier le dossier `HermesAssistant` dans `Interface/AddOns` de chaque version (remplace l'ancien), lancer le jeu,
cocher l'addon. Aucune erreur Lua ne doit apparaître (`/console scriptErrors 1` pour les voir).

1. **Icône** : le logo doré apparaît au bord de la minicarte ; le glisser le fait tourner autour ; clic droit : menu.
2. **Carnet** : clic gauche sur l'icône → le livre s'ouvre ; cibler un joueur, clic droit sur son portrait →
   « Ajouter au carnet » ; la fiche montre niveau, classe, guilde ; écrire une note, choisir « À éviter » ; fermer
   (Échap) et rouvrir : la note est là ; survoler ce joueur : sa note dans l'infobulle.
3. **Alerte** : grouper avec un joueur noté → message au centre de l'écran.
4. **GPS** : `/ha way 50 50 Test` → flèche dorée, distance qui baisse en approchant, « arrivé » à moins de 8 m ;
   `/ha way quest` sur une quête suivie.
5. **Hôtel des ventes** : ouvrir l'hôtel des ventes → bouton « Scanner (Hermes) » au-dessus ; cliquer, attendre la
   fin ; survoler un objet des sacs → ligne « HV (unité) ».
6. **Compteur** : `/ha meter`, un combat → barres ; Retail / Forever : les chiffres arrivent juste après le combat.
7. `/ha save` puis, dans l'application : Hermes répond à « qui ai-je noté ? » et « combien vaut l'étoffe de lin ? ».

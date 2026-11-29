# Addon HermesAssistant 2.0 (en jeu)

L'addon de WoW Assistant. Il exporte le personnage pour l'application (depuis la 1.0), et remplace désormais
plusieurs addons tiers par les nôtres, au même style « premium » que l'application (titres dorés, fond sombre,
liseré doré, croix rouge) :

| Fonction | Remplace | Commande |
|---|---|---|
| **Carnet des rencontres** : un livre ouvert en vieux papier, commun à tout le compte (deux factions) | notes de joueurs | clic sur l'icône, `/ha carnet`, `/ha note [nom]` |
| **Quêtes** : notre propre base, apprise en jouant ; « ! » à prendre, « ? » à rendre et zones d'objectifs sur la carte du monde et la minicarte ; ligne de quête dans la bulle des monstres | Questie (écrit par nous, sans son code ni ses données) | `/ha quetes`, `/ha quetes carte\|minicarte\|gps on\|off` |
| **GPS** : flèche dorée, distance, file de points, point suivant à l'arrivée ; **suit la quête par défaut** | TomTom | `/ha way …`, `/ha way auto on\|off` |
| **Parcours** (base pour plus tard) : étapes « aller / prendre / finir / rendre / niveau », lecteur qui avance seul, enregistreur de vos propres parcours | parcours optimisés type guides (gratuits ici) | `/ha parcours`, `/ha parcours rec [nom]`, `/ha parcours fin` |
| **Hôtel des ventes** : scan complet, prix et historique, infobulles ; panneau Prix / Vendre / Liste d'achats, prix conseillé selon une stratégie | Auctionator | bouton « Scanner (Hermes) », panneau à droite de l'HV, `/ha hv`, `/ha hv achats` |
| **Compteur de dégâts et de soins** + **analyse du combat** : par joueur, camembert et tableau des sorts (utilisations, critiques, ratés, parés, esquivés), cycle en « partition » avec les icônes du jeu, rapport complet, export ; **mode Raid** (crâne) : tous les combats gardés avec leur détail | Recount, Details, sites d'analyse de raid (dans le jeu, rien n'est envoyé) | `/ha meter`, `/ha meter details`, `/ha meter raid`, `/ha meter reset` |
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
- **GPS d'une quête** : notre base de quêtes d'abord, puis le jeu (prochain point sur Retail), puis Questie en dernier
  recours s'il est installé (lu pendant la partie, rien de Questie n'est copié dans l'addon).

## Quêtes, GPS et parcours

- **Base apprise** (`HermesAssistantDB.questdb[version]`) : le PNJ qui propose une quête et sa position, celui qui la
  reprend, et la position de chaque objectif quand son compteur monte (plus la cible morte, pour les butins). Elle
  grandit à chaque personnage, sur tout le compte. Des **paquets de données** pourront s'y ajouter
  (`NS.QuestData.Register(version, { quests = … })`), même format ; aucun n'est livré pour l'instant.
- **GPS** : trois sources, dans l'ordre : vos points (`/ha way`), le parcours en cours, puis la quête suivie (ou la plus
  proche du journal) — objectif le plus proche, puis le PNJ où la rendre. `/ha way auto off` coupe le suivi.
- **Parcours** : format dans `Guides.lua` (étapes `goto`, `accept`, `complete`, `turnin`, `level`, `hearth`, `fly`,
  `note`). Les parcours optimisés seront écrits plus tard ; ils resteront gratuits. Un parcours d'exemple montre le
  format sans inventer de quête. `/ha parcours rec` enregistre le vôtre en jouant.

## Fenêtres

Toutes se déplacent en les glissant et se **redimensionnent avec Ctrl + clic gauche sur un bord** (puis glisser) ;
le livre du carnet s'agrandit d'un bloc. La taille est gardée pour le compte (`settings.sizes`).

## Compteur et analyse

- Classic, TBC, MoP sans compteur du jeu : tout vient du journal de combat (dégâts et soins par sort, critiques,
  ratés, parades, esquives, blocages, résistances, sorts lancés et leur moment).
- Retail / Forever / MoP 5.5.4 : le jeu interdit le journal de combat aux addons. Totaux et détail par sort lus dans
  son compteur à la fin du combat ; cycle tiré des sorts lancés par le groupe. Ratés / parés / esquivés : « — »
  (non fournis par le jeu sur ces versions).
- Hors mode Raid : 25 derniers combats, détail des 5 derniers. Mode Raid : tout est gardé jusqu'à l'arrêt.

## Le carnet

- **Clic droit** sur le portrait d'un joueur (cible, groupe, raid, nom dans la discussion) → « Ajouter au carnet ».
  La fiche se remplit seule : niveau, classe, race, faction, guilde et rang, lieu, contexte (groupe, donjon, champ de
  bataille…), date. Elle se complète à chaque nouvelle rencontre. La note s'écrit tout de suite ou plus tard.
- **Sommaire** (page de gauche) : Toutes / Notées / 7 jours / Groupe, puis les chapitres Factions, Races, Classes
  toujours ouverts. Chaque liste défile à la molette ; un clic coche ou décoche une entrée (plusieurs choix dans un
  chapitre = l'un ou l'autre ; entre chapitres = les deux). La page de droite liste ce qui est coché.
- **Fiche** : « Précédent » / « Suivant » passent à la fiche voisine de la liste ; après la dernière, une page de fin
  avec « Retour à la liste des chapitres ». Blason de faction grand dans le coin ou en filigrane sur la page : clic
  sur le blason ou `/ha carnet blason grand|filigrane`.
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
   `/ha way clear` : la flèche passe d'elle-même à la quête suivie (« ! » devant le titre).
5. **Quêtes** : parler à un PNJ qui donne une quête, l'accepter, tuer deux monstres de l'objectif, puis
   `/ha quetes` (donneurs 1, points d'objectifs ≥ 1) ; ouvrir la carte : icônes « ! », « ? » et points jaunes ;
   minicarte : mêmes icônes près de vous ; survoler un monstre de l'objectif : ligne de quête dans la bulle.
6. **Parcours** : `/ha parcours 1` (exemple) → fenêtre à droite ; `/ha parcours rec Essai`, prendre et rendre une
   quête, `/ha parcours fin`, puis `/ha parcours` : « Essai » listé et jouable.
7. **Hôtel des ventes** : ouvrir l'hôtel des ventes → bouton « Scanner (Hermes) » au-dessus et panneau à droite ;
   scanner ; onglet Prix : chercher un nom ; Vendre : vos sacs par valeur, clic → prix posé dans la vente ; clic droit
   sur un objet → Liste d'achats ; survoler un objet des sacs → ligne « HV (unité) ».
8. **Compteur** : `/ha meter`, un combat → barres ; Retail / Forever : les chiffres arrivent juste après le combat.
   Cliquer « Soins » deux fois : rien ne bascule ; clic sur une barre → analyse : camembert, tableau des sorts,
   onglets Cycle (icônes sur la partition, molette, +/−), Rapport, Exporter ; crâne → mode Raid ; Ctrl + clic
   sur un bord d'une fenêtre → redimensionner.
9. `/ha save` puis, dans l'application : Hermes répond à « qui ai-je noté ? » et « combien vaut l'étoffe de lin ? ».

# Addon HermesAssistant 2.0 (en jeu)

L'addon de WoW Assistant. Il exporte le personnage pour l'application (depuis la 1.0), et remplace désormais
plusieurs addons tiers par les nôtres, au même style « premium » que l'application (titres dorés, fond sombre,
liseré doré, croix rouge) :

| Fonction | Remplace | Commande |
|---|---|---|
| **Carnet des rencontres** : un livre ouvert en vieux papier, commun à tout le compte (deux factions) | notes de joueurs | clic sur l'icône, `/ha carnet`, `/ha note [nom]` |
| **Quêtes** (addon **Aether Quest**) : notre propre base, apprise en jouant, plus des paquets générés sur votre PC ; « ! » à prendre, « ? » à rendre et zones d'objectifs sur la carte du monde et la minicarte ; ligne de quête dans la bulle des monstres ; **prochaine étape conseillée** | Questie (écrit par nous, sans son code ni ses données) | `/aq`, `/aq quetes`, `/aq suivant`, `/aq plan on\|off` (ou `/ha quetes`) |
| **GPS** : flèche dorée, distance, file de points, point suivant à l'arrivée ; **suit la quête par défaut** | TomTom | `/ha way …`, `/ha way auto on\|off` |
| **Parcours** (addon **Aether Quest**) : étapes « aller / prendre / finir / rendre / niveau », lecteur qui avance seul, enregistreur de vos propres parcours, parcours par zone générés sur votre PC | parcours optimisés type guides (gratuits ici) | `/aq parcours`, `/aq parcours rec [nom]`, `/aq parcours fin` |
| **Hôtel des ventes** : scan complet, prix et historique, infobulles ; panneau Prix / Vendre / Liste d'achats, prix conseillé selon une stratégie | Auctionator | bouton « Scanner (Hermes) », panneau à droite de l'HV, `/ha hv`, `/ha hv achats` |
| **Compteur de dégâts et de soins** + **analyse du combat** : par joueur, camembert et tableau des sorts (utilisations, critiques, ratés, parés, esquivés), cycle en « partition » avec les icônes du jeu, rapport complet, export ; **mode Raid** (crâne) : tous les combats gardés avec leur détail | Recount, Details, sites d'analyse de raid (dans le jeu, rien n'est envoyé) | `/ha meter`, `/ha meter details`, `/ha meter raid`, `/ha meter reset` |
| **Icône de la minicarte** (logo AetherTwin), déplaçable tout autour | — | `/ha icone` (cacher / remontrer) |
| **Fenêtre Aether Quest** (visage de Fuma, son icône près de la minicarte) : prochaine étape et bouton GPS, affichage des quêtes sur la carte / minicarte / GPS, parcours à lancer, avancer, arrêter ou enregistrer | — | clic gauche sur Fuma, `/aq fenetre`, `/aq icone` |
| **Fenêtre Orihime** (visage d'Inoue, son icône près de la minicarte) : active / pause, mode raid, lien Hermes, une bascule et un essai par alerte, seuils PV et ressource, voix, diagnostic | — | clic gauche sur Inoue, `/ori fenetre`, `/ori icone` |

## Versions du jeu

Un seul dossier pour toutes : `## Interface: 11509, 20506, 50504, 120107, 120105, 120100, 120007, 16001` (Classic Era et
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

## Quêtes, GPS et parcours : l'addon Aether Quest

Les quêtes et les parcours ont leur propre addon, `AetherQuest` (dossier voisin, `## Dependencies: HermesAssistant`,
mêmes versions du jeu). Il se branche sur l'espace de noms de Hermes (`HermesAssistantNS`) : le GPS, le thème et les
commandes `/ha quetes` et `/ha parcours` restent communs. Ses données vont dans `AetherQuestDB` ; au premier lancement,
il reprend ce que Hermes avait appris (`questdb`, `guideDrafts`, `guideRun`).

- **Base apprise** (`AetherQuestDB.questdb[version]`) : le PNJ qui propose une quête et sa position, celui qui la
  reprend, et la position de chaque objectif quand son compteur monte (plus la cible morte, pour les butins). Elle
  grandit à chaque personnage, sur tout le compte.
- **Paquets de données** : `NS.QuestData.Register` (coordonnées de carte) ou `NS.QuestData.RegisterWorld`
  (coordonnées du monde, converties en jeu par `C_Map.GetMapPosFromWorldPos`). Le script local
  `scripts/aetherquest_data.py` les fabrique sur **votre** PC à partir d'un vidage de base d'émulateur (cMaNGOS
  classic-db / tbc-db, AzerothCore, SkyFire 5.4.8 pour Mists of Pandaria), avec les titres traduits si la base les a (`--locale frFR`). Il écrit l'addon
  `AetherQuest_Data`, à copier à côté des deux autres. Ces bases sont sous GPL : rien de tout cela n'est livré ni
  publié (dossier ignoré par git). Ce que vous apprenez en jeu passe devant le paquet, qui comble les trous.
  La base apprise reste à 100 % ce que le jeu vous a montré : rien d'un paquet n'y entre (nettoyage à la
  déconnexion), et `/aq quetes` cite la base d'origine du paquet chargé, sa licence et son adresse.
- **Filtres** : faction (imposée par les races, sinon déduite du donneur ou des quêtes voisines par le script), race,
  classe, niveau minimum, quête précédente (faite, ou dans le journal).
- **Planificateur** (`/aq suivant`, et le GPS quand aucune quête n'est suivie) : candidats = rendre une quête
  terminée, avancer un objectif, prendre une quête disponible de votre niveau (jusqu'à 3 au-dessus, 6 en dessous).
  Coût = distance × poids (rendre 0,6 ; objectif 0,9 ; prendre 1) + pénalité par niveau d'écart ; le moins cher gagne,
  recalculé à chaque changement. Journal plein : on finit avant de prendre. **Retail** : les lignes de quêtes de la
  carte (`C_QuestLine.GetAvailableQuestLines`) et le chemin du jeu pour les quêtes en cours
  (`C_QuestLog.GetNextWaypoint`) s'ajoutent ; la campagne pèse 0,7.
- **GPS** : trois sources, dans l'ordre : vos points (`/ha way`), le parcours en cours, puis la quête suivie (ou la plus
  proche du journal) — objectif le plus proche, puis le PNJ où la rendre. `/ha way auto off` coupe le suivi.
- **Parcours** : format dans `AetherQuest/Guides.lua` (étapes `goto`, `accept`, `complete`, `turnin`, `level`,
  `hearth`, `fly`, `note`). Sans `goto`, le point vient de la quête (donneur, zone d'objectifs la plus proche,
  destinataire). Le script génère un parcours par zone et par faction : quêtes de la zone dans la tranche de niveau,
  au plus proche voisin, quête précédente rendue d'abord, journal limité ; titre = nom de la zone en jeu + niveaux,
  marqué « généré, à vérifier ». Un parcours d'exemple montre le format sans inventer de quête. `/aq parcours rec`
  enregistre le vôtre en jouant.

## Messages dans la discussion

Les trois addons parlent de la même façon (`HermesAssistant/Chat.lua`) : en-tête coloré par addon, lignes de
90 caractères au plus (la suite passe à la ligne, en retrait), niveaux ok / attention / erreur. Chaque addon déclare
ses commandes dans un registre ; c'est lui qui construit :

- le **tableau de bord** : `/ha`, `/aq` ou `/ori` seul — l'état, puis toutes les commandes, groupées ;
- l'**aide** : `/ha aide` (une ligne par commande), `/ha aide meter` (détail et exemples), `/ha aide tout` ;
- la **suggestion** pour une commande mal tapée (« Vouliez-vous dire /ha meter ? ») ;
- une **ligne au chargement** par addon, que `/ha silence` masque (et rétablit).

## Orihime : alertes de combat et lien vers Hermes

`Orihime` (dossier voisin, `## Dependencies: HermesAssistant`, mêmes versions du jeu) regroupe des alertes façon
DBM / WeakAuras, écrites pour AetherTwin. Elle ne voit que ce que l'API du jeu permet : `/ori diag` dit, version par
version, ce que chaque alerte peut voir (sur Retail Midnight, Mists et Forever, le journal de combat est fermé aux
addons et certaines valeurs sont « secrètes » en combat : ces alertes sont « limitées »).

- **Alertes intégrées** : interruption (la cible ou le focus incante un sort interruptible ; votre sort
  d'interruption est choisi par vous dans le grimoire, `/ori interruption`, sans aucun identifiant écrit à la main ;
  une incantation menée au bout est signalée « ratée »), PV bas (35 %), mana basse (20 %), proc, aggro (sauf tank),
  dissipation (types réglables : `/ori dissipation magie poison`), allié mort. `/ori alerte <nom> on|off`,
  `/ori seuil pv 30`, `/ori test pv_bas`.
- **Lien avec Hermes** : avec `/ori lien print|chuchoter`, l'addon écrit des lignes
  `[Ori] événement ; clé=valeur` (une toutes les 2 s, jamais le nom d'un allié : son emplacement et son rôle) et
  active le journal de discussion du jeu (`/chatlog`). WoW Assistant lit `Logs/WoWChatLog.txt` **en lecture seule**,
  trie et fait parler Hermes. `/ori diag canal` écrit une ligne d'essai par canal : l'onglet Orihime de WoW Assistant
  dit laquelle est arrivée. Rien n'est jamais envoyé au jeu depuis l'extérieur.
- **Mode raid** (`/ori raid`) : Hermes se tait pendant les combats ; un seul résumé à la fin de chacun.
- **Packs de voix** (`Orihime_Voix_<nom>`, fabriqués par WoW Assistant) : une ou plusieurs répliques par événement,
  tirées au hasard. `/ori voix`, `/ori voix <nom>|off|test`, `/ori voix canal Dialog`. Sans pack, les alertes
  urgentes gardent le son d'avertissement du jeu. Un nouveau son demande de relancer le jeu.
- **Vos alertes et les timers de boss** (`Orihime_Regles`, écrit par WoW Assistant) : incantation d'un sort
  (« dangereux » : une interruption ratée est dite tout de suite), effet reçu, PV sous un seuil ; et les timers
  appris de **vos** journaux de combat (premier lancement et intervalle médian de chaque sort de boss), avec un
  compte à rebours et un avertissement 5 s avant. `/ori regles`, `/ori timers`.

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

## Cohabitation avec les addons que vous avez déjà

WoW Assistant ne remplace pas vos addons habituels : quand l'un d'eux est chargé, il lui laisse la place. Il ne lit
jamais leur code ; il regarde seulement s'ils sont chargés (`C_AddOns.IsAddOnLoaded`).

| Si vous avez… | WoW Assistant… |
|---|---|
| Details, Recount ou Skada | garde la fenêtre de son compteur fermée à la connexion (message dans la discussion). Les combats sont toujours notés pour les bilans et le coach ; `/ha meter` l'ouvre, et ce choix est retenu. |
| Auctionator ou TradeSkillMaster | lit déjà leurs prix (application, onglet Hôtel des ventes). Activer son scan automatique le signale : le jeu n'accorde qu'un scan complet toutes les 15 min, à partager. |
| Questie | s'en sert pour le GPS quand le jeu ne donne pas la position d'une quête (interface publique de Questie). |
| DBM ou BigWigs | Orihime leur laisse les timers et avertissements de boss (pas de double annonce), mais les note pour Hermes. `/ori cohabitation off` les lui rend. |

Ce qui est détecté est aussi écrit dans `HermesAssistantCharDB.otherAddons` pour l'application et le coach.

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

Les visages de chats d'Aether Quest (Fuma, tigré) et d'Orihime (Inoue, calico) sont dessinés par
`scripts/gen_cat_icons.py` (Pillow, formes simples façon manga, d'après des photos des chats d'Ov3rLoRd qui ne
sont pas dans le dépôt) : `Media/icon.tga` (64 px, anneau doré) et `Media/portrait.tga` (128 px). Ils gardent
leurs couleurs : seul le logo de Hermes suit le métal du thème. Chaque addon pose son bouton avec
`NS.Minimap.AddButton` (Hermes) ; clic gauche : sa fenêtre, clic droit : son menu, glisser : le déplacer.

## Essai en jeu (à faire par le joueur)

Copier les dossiers `HermesAssistant` et `AetherQuest` (et `AetherQuest_Data` si vous l'avez généré) dans
`Interface/AddOns` de chaque version (remplace l'ancien), lancer le jeu, cocher les addons. Aucune erreur Lua ne doit apparaître (`/console scriptErrors 1` pour les voir).

1. **Icônes** : le logo doré, Fuma et Inoue apparaissent au bord de la minicarte ; les glisser les fait tourner
   autour ; clic droit : menu de chacun ; clic gauche sur Fuma / Inoue : fenêtre d'Aether Quest / d'Orihime.
2. **Carnet** : clic gauche sur l'icône → le livre s'ouvre ; cibler un joueur, clic droit sur son portrait →
   « Ajouter au carnet » ; la fiche montre niveau, classe, guilde ; écrire une note, choisir « À éviter » ; fermer
   (Échap) et rouvrir : la note est là ; survoler ce joueur : sa note dans l'infobulle.
3. **Alerte** : grouper avec un joueur noté → message au centre de l'écran.
4. **GPS** : `/ha way 50 50 Test` → flèche dorée, distance qui baisse en approchant, « arrivé » à moins de 8 m ;
   `/ha way clear` : la flèche passe d'elle-même à la quête suivie (« ! » devant le titre).
5. **Quêtes** : parler à un PNJ qui donne une quête, l'accepter, tuer deux monstres de l'objectif, puis
   `/aq quetes` (donneurs 1, points d'objectifs ≥ 1) ; `/aq suivant` : la prochaine étape conseillée ; ouvrir la carte : icônes « ! », « ? » et points jaunes ;
   minicarte : mêmes icônes près de vous ; survoler un monstre de l'objectif : ligne de quête dans la bulle.
6. **Parcours** : `/aq parcours 1` (exemple) → fenêtre à droite ; `/aq parcours rec Essai`, prendre et rendre une
   quête, `/aq parcours fin`, puis `/aq parcours` : « Essai » listé et jouable.
7. **Hôtel des ventes** : ouvrir l'hôtel des ventes → bouton « Scanner (Hermes) » au-dessus et panneau à droite ;
   scanner ; onglet Prix : chercher un nom ; Vendre : vos sacs par valeur, clic → prix posé dans la vente ; clic droit
   sur un objet → Liste d'achats ; survoler un objet des sacs → ligne « HV (unité) ».
8. **Compteur** : `/ha meter`, un combat → barres ; Retail / Forever : les chiffres arrivent juste après le combat.
   Cliquer « Soins » deux fois : rien ne bascule ; clic sur une barre → analyse : camembert, tableau des sorts,
   onglets Cycle (icônes sur la partition, molette, +/−), Rapport, Exporter ; crâne → mode Raid ; Ctrl + clic
   sur un bord d'une fenêtre → redimensionner.
9. `/ha save` puis, dans l'application : Hermes répond à « qui ai-je noté ? » et « combien vaut l'étoffe de lin ? ».

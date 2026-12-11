# Fenêtre Tauri du navigateur

Même rôle que la fenêtre pywebview de `../app.py`, en plus complet : la page calculée par `app.py` (adresse web,
fichier, par défaut le moteur de recherche) s'ouvre dans le moteur WebView2 de Windows, sans Python dans la
fenêtre. Quand `target/release/aethertwin-navigateur.exe` existe, `app.py` le lance à la place de pywebview.

**Onglets et barre (08/12)** : une barre locale (`dist/barre.html`) au-dessus des pages, avec les onglets, « + »,
précédent, suivant, recharger / arrêter, accueil (l'accueil local d'AetherTwin : flux suivis, favoris) et une
barre d'adresse qui accepte une adresse, un nom de site (`exemple.fr/page`) ou une recherche. Un lien
`target=_blank` s'ouvre dans un nouvel onglet ; une fenêtre surgissante à taille fixée (connexion « Se connecter
avec… ») s'ouvre dans sa propre fenêtre, reliée à la page qui l'a ouverte. Thème sombre partout.

**Historique et téléchargements (08/12)** : boutons de la barre (Ctrl+H, Ctrl+J). Les pages visitées et les
fichiers téléchargés sont notés dans `data/browser/historique.json` et `telechargements.json`, sur ce PC
seulement (3 000 visites et 300 téléchargements au plus). Chaque liste s'ouvre dans un onglet, avec recherche ;
la barre propose alors « Effacer l'historique » (les cookies et connexions restent) ou « Ouvrir le dossier »
(Téléchargements de Windows, où vont les fichiers). Pendant un téléchargement, le bouton affiche le pourcentage
(lu dans WebView2 : octets reçus sur la taille annoncée), la page « Téléchargements » aussi.

**Favoris et onglets fermés (11/12)** : une barre de favoris sous l'adresse montre ceux d'un dossier « barre »
(export d'Edge, Chrome ou Firefox importé par `browser_bookmarks_import`), sinon les premiers favoris. L'étoile
(Ctrl+D) ajoute la page affichée au dossier « Barre de favoris » de `data/browser/bookmarks.json`, ou l'en retire.
Clic : ouvrir ici ; clic du milieu ou Ctrl+clic : nouvel onglet. Ctrl+Maj+T rouvre les derniers onglets fermés
(25 au plus, pendant la session).
L'assistant peut chercher dans l'historique (outil MCP `browser_history`).

| Raccourci (dans la barre comme dans les pages) | Effet |
|---|---|
| Ctrl+T, Ctrl+W | nouvel onglet, fermer l'onglet (clic du milieu sur un onglet aussi) |
| Ctrl+Maj+T | rouvrir le dernier onglet fermé |
| Ctrl+D | ajouter la page à la barre de favoris, ou l'en retirer |
| Ctrl+L | barre d'adresse ; Alt+Entrée ouvre l'adresse dans un nouvel onglet |
| Ctrl+Tab, Ctrl+Maj+Tab | onglet suivant, précédent |
| Ctrl+H, Ctrl+J | historique, téléchargements |
| F5, Alt+←, Alt+→ | recharger, page précédente, suivante |

Dans une page, ces raccourcis passent par l'événement `AcceleratorKeyPressed` de WebView2 (`src/clavier.rs`) :
il vient du clavier lui-même, une page ne peut ni les simuler ni les bloquer.

Sécurité :

- Chaque page web est une webview à part (`onglet-N`) sans aucune permission : elle ne peut rien appeler sur le
  PC. Seule la barre, page locale de l'application, reçoit les neuf commandes du navigateur
  (`capabilities/barre.json`), et chaque commande vérifie encore qu'elle vient de la barre.
- Navigation limitée à http, https et fichier ; `javascript:` et les protocoles d'applications sont refusés, y
  compris tapés dans la barre d'adresse (ils deviennent une recherche).
- Profil (cookies, stockage) dans `data/browser/profil-tauri/`, à part de celui de pywebview.

- Les pages « Historique » et « Téléchargements » sont des fichiers écrits par la fenêtre et ouverts comme
  n'importe quelle page : aucune permission ; les titres de pages y sont affichés comme du texte.
- Les fichiers téléchargés ne sont jamais ouverts automatiquement.

    aethertwin-navigateur.exe [<adresse>] [--profil <dossier>] [--accueil <adresse>] [--donnees <dossier>]

Limites : la progression ne s'affiche que si le site annonce la taille du fichier (sinon les octets reçus) ; les
onglets fermés ne sont pas gardés d'une session à l'autre.

## Compiler

Outils installés pour l'utilisateur, sans droits administrateur (08/12/2026) :

- Rust (rustup, chaîne `stable-x86_64-pc-windows-gnu`) ;
- llvm-mingw 20261202 (mstorsjo/llvm-mingw, archive `ucrt-x86_64`, SHA-256 vérifié) dans
  `%USERPROFILE%\llvm-mingw` : fournit `windres` (icône et manifeste) et `dlltool`.

L'éditeur de liens `ld` de la chaîne GNU produit un programme de construction de Tauri qui plante au démarrage ;
`rust-lld` (fourni avec Rust) fonctionne. Dans PowerShell :

    $env:PATH = "$env:USERPROFILE\.cargo\bin;$env:USERPROFILE\llvm-mingw\bin;$env:PATH"
    $env:RUSTFLAGS = "-C linker=rust-lld -C linker-flavor=ld.lld"
    cargo build --release      # ~3 min la première fois, target\release\aethertwin-navigateur.exe (4,3 Mo)
    cargo test --release       # adresses, barre d'adresse, onglets, historique, téléchargements, raccourcis

**FAIT-TESTÉ (08/12)** : compilation, 6 tests Rust, et la fenêtre ouverte par `app.py` puis pilotée à la souris et
au clavier : nouvel onglet (accueil local), adresse tapée (`example.com` ouvert en https, titre repris dans
l'onglet et la fenêtre), page précédente, fermeture d'un onglet (retour sur l'autre), fenêtre agrandie (barre et
page suivent). Puis, avec une page d'essai servie sur 127.0.0.1 : téléchargement d'un petit .zip (enregistré
dans Téléchargements, noté « terminé »), Ctrl+J et Ctrl+H tapés dans une page, lien `target=_blank` en nouvel
onglet, fenêtre surgissante ouverte à sa taille dans sa propre fenêtre et refermée avec la fenêtre principale ;
13 tests Rust. Pas encore essayé : « Effacer l'historique » à la souris (fenêtre de confirmation), une vraie
connexion par fenêtre surgissante, favoris et flux en usage réel.
**FAIT-TESTÉ (11/12)** : 16 tests Rust, puis la fenêtre pilotée au clavier avec une page servie sur 127.0.0.1 :
favori importé affiché dans la barre, Ctrl+D (étoile dorée, favori écrit dans `bookmarks.json` à côté de
l'import), Ctrl+W puis Ctrl+Maj+T (la page revient dans un nouvel onglet), fichier de 12 Mo servi lentement
(badge « 45 % » pendant le téléchargement, noté « terminé » avec 12 000 000 octets reçus), Ctrl+J.

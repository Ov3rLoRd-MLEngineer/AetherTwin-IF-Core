# Fenêtre Tauri du navigateur

Même rôle que la fenêtre pywebview de `../app.py`, en plus complet : la page calculée par `app.py` (adresse web,
fichier, par défaut le moteur de recherche) s'ouvre dans le moteur WebView2 de Windows, sans Python dans la
fenêtre. Quand `target/release/aethertwin-navigateur.exe` existe, `app.py` le lance à la place de pywebview.

**Onglets et barre (08/12)** : une barre locale (`dist/barre.html`) au-dessus des pages, avec les onglets, « + »,
précédent, suivant, recharger / arrêter, accueil (l'accueil local d'AetherTwin : flux suivis, favoris) et une
barre d'adresse qui accepte une adresse, un nom de site (`exemple.fr/page`) ou une recherche. Une page qui ouvre
une nouvelle fenêtre (lien `target=_blank`, `window.open`) s'ouvre dans un nouvel onglet. Thème sombre partout.

| Raccourci (barre active) | Effet |
|---|---|
| Ctrl+T, Ctrl+W | nouvel onglet, fermer l'onglet (clic du milieu sur un onglet aussi) |
| Ctrl+L | barre d'adresse ; Alt+Entrée ouvre l'adresse dans un nouvel onglet |
| Ctrl+Tab, Ctrl+Maj+Tab | onglet suivant, précédent |
| F5, Alt+←, Alt+→ | recharger, page précédente, suivante (Alt+← et Alt+→ marchent aussi dans les pages) |

Sécurité :

- Chaque page web est une webview à part (`onglet-N`) sans aucune permission : elle ne peut rien appeler sur le
  PC. Seule la barre, page locale de l'application, reçoit les six commandes des onglets
  (`capabilities/barre.json`), et chaque commande vérifie encore qu'elle vient de la barre.
- Navigation limitée à http, https et fichier ; `javascript:` et les protocoles d'applications sont refusés, y
  compris tapés dans la barre d'adresse (ils deviennent une recherche).
- Profil (cookies, stockage) dans `data/browser/profil-tauri/`, à part de celui de pywebview.

    aethertwin-navigateur.exe [<adresse>] [--profil <dossier>] [--accueil <adresse>]

Limites : les raccourcis Ctrl+T, Ctrl+W et Ctrl+L ne marchent que quand la barre a le focus (pas dans une page) ;
les connexions qui passent par une fenêtre surgissante (« Se connecter avec… ») s'ouvrent dans un onglet et
peuvent ne pas aboutir ; pas encore d'historique ni de téléchargements gérés.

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
    cargo test --release       # adresses, protocoles, barre d'adresse, onglet montré à la fermeture

**FAIT-TESTÉ (08/12)** : compilation, 6 tests Rust, et la fenêtre ouverte par `app.py` puis pilotée à la souris et
au clavier : nouvel onglet (accueil local), adresse tapée (`example.com` ouvert en https, titre repris dans
l'onglet et la fenêtre), page précédente, fermeture d'un onglet (retour sur l'autre), fenêtre agrandie (barre et
page suivent). Pas encore essayé : favoris et flux en usage réel, liens `target=_blank`.

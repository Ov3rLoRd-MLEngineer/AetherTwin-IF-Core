# Fenêtre Tauri du navigateur

Même rôle que la fenêtre pywebview de `../app.py` : afficher l'adresse calculée par `app.py` (page d'accueil
locale, adresse web ou fichier) dans le moteur WebView2 de Windows, sans Python dans la fenêtre. Quand
`target/release/aethertwin-navigateur.exe` existe, `app.py` le lance à la place de pywebview.

- Aucune commande de l'application n'est exposée aux pages (`capabilities/aucune.json`) : une page ne peut rien
  appeler sur le PC.
- Navigation limitée à http, https et fichier ; `javascript:` et les protocoles d'applications sont refusés.
- Profil (cookies, stockage) dans `data/browser/profil-tauri/`, à part de celui de pywebview.

    aethertwin-navigateur.exe <adresse> [--profil <dossier>]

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
    cargo test --release       # adresses et protocoles acceptés

**FAIT-TESTÉ (08/12)** : compilation, 4 tests Rust, et la fenêtre ouverte par `app.py` (adresse web : titre de
la page repris ; page d'accueil locale), refermée ensuite. Pas encore essayé : favoris et flux en usage réel.

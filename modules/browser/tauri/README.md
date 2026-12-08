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

Rust est installé pour l'utilisateur (rustup, chaîne `stable-x86_64-pc-windows-gnu`, 08/12/2026), sans droits
administrateur. Les outils Microsoft C++ (Visual Studio Build Tools) ne sont pas installés.

État au 08/12/2026, **EN COURS** :

- `dlltool` : celui de la chaîne GNU demande l'assembleur `as.exe`, absent ; la version LLVM (`llvm-ar.exe` du
  toolchain copié en `%USERPROFILE%\.cargo\llvm-dlltool\dlltool.exe`) fonctionne ;
- éditeur de liens : avec `ld` de la chaîne GNU, le programme de construction de Tauri plante au démarrage
  (violation d'accès) ; avec `rust-lld` (`RUSTFLAGS="-C linker=rust-lld -C linker-flavor=ld.lld"`) il passe ;
- **reste** : le compilateur de ressources Windows (`windres`, pour l'icône et le manifeste) manque. Deux
  solutions : les Visual Studio Build Tools (outils C++, chaîne MSVC de Rust, voie officielle de Tauri, demande
  une validation administrateur) ou une chaîne llvm-mingw portable (sans administrateur).

Les tests Rust (`cargo test`) vérifient les adresses et protocoles acceptés.

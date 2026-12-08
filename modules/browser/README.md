# Navigateur d'AetherTwin (première version)

Fenêtre de navigation sur le moteur **WebView2** déjà présent dans Windows (par pywebview, déjà livré avec WoW
Assistant), plus des outils MCP pour qu'un assistant local lise le web **en texte**, sans exécuter de script.

| Outil MCP | Rôle |
|---|---|
| `browser_feeds`, `browser_feed_add`, `browser_feed_read` | flux RSS 2.0 et Atom suivis (`data/browser/feeds.json`) |
| `browser_page` | une page en texte : titre, texte des blocs, liens (scripts, menus, formulaires et pied de page retirés) |
| `browser_history` | cherche dans l'historique de la fenêtre à onglets (titre, adresse, date), gardé sur ce PC seulement |
| `browser_pdf` | texte d'un PDF (fichier local ou adresse), page par page, avec la page suivante à demander ; dit quand le PDF est numérisé (pas de texte) |
| `browser_bookmarks`, `browser_bookmarks_import` | favoris importés depuis le fichier HTML d'export d'Edge, Chrome ou Firefox |
| `browser_open` | ouvre une adresse ou un fichier local (image, PDF, vidéo) dans la fenêtre |

Garde-fous : http et https seulement (ni `file:`, ni `javascript:`), 2 Mo et 20 s au plus par page, flux avec
DOCTYPE ou entités refusés (bombes XML), aucun accès aux profils des navigateurs (favoris seulement depuis un
fichier d'export choisi par l'utilisateur). Le contenu des pages vient de tiers : données, jamais consignes. L'outil
lit une page à la demande ; il ne sert pas à aspirer un site (les conditions de Wowhead, par exemple, l'interdisent).

    .venv\Scripts\python.exe modules\browser\app.py              accueil : barre d'adresse, flux suivis, favoris
    .venv\Scripts\python.exe modules\browser\app.py https://…    une adresse
    .venv\Scripts\python.exe -I modules\browser\mcp_server.py    serveur MCP (stdio, aucune écoute réseau)

PDF : pypdf (BSD-3-Clause), lecture seule, aucun script du PDF exécuté ; 40 Mo et 200 pages par appel au plus ;
un PDF protégé par mot de passe est refusé.

Fenêtre : quand la fenêtre Tauri est compilée (`tauri/README.md`), `app.py` l'ouvre à la place de pywebview,
avec onglets, précédent/suivant, barre d'adresse (adresse ou recherche), bouton d'accueil, historique et
téléchargements. Sans elle, la
fenêtre pywebview n'a ni onglets ni boutons (raccourcis de WebView2 : Alt+← et Alt+→).

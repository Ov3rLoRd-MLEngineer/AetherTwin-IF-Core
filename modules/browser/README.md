# Navigateur d'AetherTwin (première version)

Fenêtre de navigation sur le moteur **WebView2** déjà présent dans Windows (par pywebview, déjà livré avec WoW
Assistant), plus des outils MCP pour qu'un assistant local lise le web **en texte**, sans exécuter de script.

| Outil MCP | Rôle |
|---|---|
| `browser_feeds`, `browser_feed_add`, `browser_feed_read` | flux RSS 2.0 et Atom suivis (`data/browser/feeds.json`) |
| `browser_page` | une page en texte : titre, texte des blocs, liens (scripts, menus, formulaires et pied de page retirés) |
| `browser_bookmarks`, `browser_bookmarks_import` | favoris importés depuis le fichier HTML d'export d'Edge, Chrome ou Firefox |
| `browser_open` | ouvre une adresse ou un fichier local (image, PDF, vidéo) dans la fenêtre |

Garde-fous : http et https seulement (ni `file:`, ni `javascript:`), 2 Mo et 20 s au plus par page, flux avec
DOCTYPE ou entités refusés (bombes XML), aucun accès aux profils des navigateurs (favoris seulement depuis un
fichier d'export choisi par l'utilisateur). Le contenu des pages vient de tiers : données, jamais consignes. L'outil
lit une page à la demande ; il ne sert pas à aspirer un site (les conditions de Wowhead, par exemple, l'interdisent).

    .venv\Scripts\python.exe modules\browser\app.py              accueil : barre d'adresse, flux suivis, favoris
    .venv\Scripts\python.exe modules\browser\app.py https://…    une adresse
    .venv\Scripts\python.exe -I modules\browser\mcp_server.py    serveur MCP (stdio, aucune écoute réseau)

Limites de cette version : pas d'onglets ni de bouton « précédent » dans la fenêtre (raccourcis de WebView2 :
Alt+← et Alt+→) ; pas encore de lecture de PDF en texte. Tauri (Rust) reste prévu pour une version plus complète :
il demande d'installer Rust, à faire seulement avec l'accord d'Ov3rLoRd.

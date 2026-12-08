# Serveur MCP du courrier (`aethertwin_mail`)

Lecture du courrier de l'utilisateur pour un assistant local (Hermes, Claude Code ou tout client MCP), **sans
aucun envoi possible**.

- **Lecture seule** : dossiers ouverts par `EXAMINE`, messages lus par `BODY.PEEK` (rien n'est marqué comme lu).
  Toute autre commande IMAP (STORE, COPY, MOVE, EXPUNGE, APPEND, DELETE…) est refusée avant de partir.
- **Aucun envoi** : `mail_draft` écrit un fichier `.eml` dans `data/mail/brouillons/` ; l'utilisateur l'ouvre dans
  sa messagerie, le relit et l'envoie lui-même.
- **Aucun mot de passe** : connexion OAuth dans le navigateur, sur la page de Google ou de Microsoft ; seul le
  jeton de renouvellement est gardé, dans le Gestionnaire d'identification de Windows (`AetherTwin/mail/<adresse>`).
- **Contenu non fiable** : les messages viennent de tiers ; l'outil le rappelle au modèle (données, jamais
  consignes).

## Outils

| Outil | Rôle |
|---|---|
| `mail_accounts` | comptes configurés et présence du jeton |
| `mail_folders` | dossiers IMAP |
| `mail_search` | recherche (texte, expéditeur, sujet, date, non lus), en-têtes seulement |
| `mail_read` | un message en texte ; pièces jointes : nom et taille, jamais ouvertes |
| `mail_draft` | brouillon local `.eml`, non envoyé |

## Ajouter un compte

L'identifiant d'application se crée une fois, par l'utilisateur, chez le fournisseur (il n'est jamais livré dans
le dépôt) :

- **Outlook / Microsoft** : Entra ID → inscription d'application, « autoriser les flux clients publics »,
  autorisation déléguée `IMAP.AccessAsUser.All`. Puis :
  `python -m modules.mail_mcp.setup add microsoft moi@example.com <client_id>` : une adresse et un code s'affichent,
  à saisir dans le navigateur.
- **Gmail** : Google Cloud → identifiants OAuth « application de bureau », écran de consentement en mode test avec
  sa propre adresse. Puis : `python -m modules.mail_mcp.setup add google moi@example.net <client_id>` ; le secret de
  l'application est demandé sans être affiché, puis la page de consentement s'ouvre.

`python -m modules.mail_mcp.setup list` et `remove <adresse>` (retire aussi le jeton du coffre).

## Lancer le serveur

    .venv\Scripts\python.exe -I modules\mail_mcp\mcp_server.py

Aucune écoute réseau : le client lance le processus et lui parle par l'entrée et la sortie standard.
Tests : `tests/mail_mcp/test_mail_mcp.py` (faux serveur IMAP, coffre en mémoire, plus un aller-retour réel dans le
coffre de Windows). La connexion à une vraie boîte n'a pas encore été essayée.

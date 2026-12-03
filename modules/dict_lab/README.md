# dict_lab — dictionnaire Æther

Onglet **Outils → Dictionnaire** du Hub, ou sa fenêtre séparée (« Ouvrir le dictionnaire »). Japonais, chinois,
coréen, vietnamien et thaï, avec des sens en français quand le Wiktionnaire en a, sinon en anglais. Même idée que
la calculatrice : le modèle **cherche au lieu d'inventer**. Chaque réponse cite sa source ; un mot absent est dit
absent.

## Installation

1. Une fois : touche **Menu → Installer les dictionnaires**. Environ 580 Mo sont téléchargés depuis les sites des
   sources (liste plus bas) dans `data/dict_lab/sources/`, puis la base `data/dict_lab/dico.sqlite` (≈ 330 Mo) est
   construite en une minute environ. Ensuite tout marche hors ligne. Même chose en ligne de commande :
   `.venv\Scripts\python.exe -m modules.dict_lab.sources` puis `.venv\Scripts\python.exe -m modules.dict_lab.build`.
2. Facultatif : `.\scripts\setup.ps1 -Dict` installe les bibliothèques de découpage des phrases (SudachiPy, jieba,
   Kiwi, PyThaiNLP). Sans elles, l'analyse découpe par « plus long mot connu » du dictionnaire.

## L'appareil

La page imite un dictionnaire électronique à clapet : écran en haut, clavier en bas.

- **Onglets de l'écran** : **あいう** (le romaji tapé devient des kana : `taberu` → たべる), **ABC** (saisie telle
  quelle : pinyin sans tons `zhongguo`, vietnamien, thaï, hangeul, ou un mot français/anglais pour une recherche
  inverse), **例文** (exemples), **成句** (analyse d'une phrase). Le choix de langue « Auto » devine d'après
  l'écriture ; des sinogrammes seuls cherchent en japonais et en chinois.
- **Touches latérales** : Accueil (les dictionnaires en tuiles), Historique (gardé dans ce navigateur seulement),
  **Son**, Retour (ou Échap), Menu (installation, voix, sources et licences).
- **Touches de fonction** : 漢字 (fiche d'un kanji : lectures, sens, traits, niveau, clés, ordre des traits animé),
  部首 (trouver un kanji par ses clés ; les clés impossibles avec le choix courant sont grisées), 手書き (écrire un
  kanji à la souris ou au stylet), 例文, 解析, 字種 (bascule あ / A).
- **Résultats** : la liste à gauche, la fiche à droite (sens français d'abord, nature, « courant », autres
  écritures, sinogramme traditionnel, hanja, source). Un mot absent : « n'est dans aucun des dictionnaires
  installés », jamais un sens deviné.

### Écriture à la main

Les traits tracés sont comparés aux 6 700 modèles de KanjiVG (kanji et kana), **dans l'ordre et dans le sens** des
traits, comme sur un vrai dictionnaire électronique ; un trait en plus ou en moins reste toléré. « ↶ dernier trait »
efface le dernier, « → saisie » ajoute le premier candidat à la recherche.

### Son

Le bouton Son lit le mot avec une **voix installée sur ce PC** (synthèse vocale de Windows, voix « locales »
seulement) : rien n'est envoyé en ligne. Si aucune voix de la langue n'est installée, la page le dit ; on en ajoute
dans Windows : Paramètres › Heure et langue › Voix (japonais, chinois, coréen, vietnamien, thaï). Menu liste les
voix trouvées.

### Analyse de phrase

`私は昨日りんごを食べました。` → chaque mot, sa forme de base (食べ → 食べる), sa lecture et son sens. Les particules et
auxiliaires prennent l'entrée grammaticale (ます : « politesse », pas la truite). Coréen : les terminaisons sont
grisées et les verbes ramenés à leur forme en -다 (가 → 가다). Les mots absents sont listés à part.

## Pour les agents (MCP)

Serveur MCP `aethertwin_dico` (`python -I modules/dict_lab/mcp_server.py`) : `dict_chercher`, `dict_analyser`,
`dict_kanji`, `dict_cles`, `dict_exemples`, `dict_etat`. Si un outil répond `trouve: false`, l'agent doit dire qu'il
ne sait pas au lieu d'inventer un sens. Commande Hub `hermes_register` pour le déclarer chez Hermes.

Commandes du module (`POST /modules/dict_lab/command/<commande>`) : `status`, `install`, `lookup`, `analyze`,
`kanji`, `radicals`, `by_radicals`, `examples`, `handwriting`, `sources`, `tools`, `tool`, `hermes`,
`hermes_register`.

## Sources

Téléchargées sur ce PC, jamais redistribuées par le dépôt ; chacune garde sa licence (détail dans `THIRD_PARTY.md`).

| Source | Contenu | Licence |
|---|---|---|
| JMdict (EDRDG) | japonais → anglais et français | CC BY-SA 4.0 |
| KANJIDIC2 (EDRDG) | fiches des kanji | CC BY-SA 4.0 |
| RADKFILE / KRADFILE (EDRDG) | clés des kanji | CC BY-SA 4.0 |
| KanjiVG (Ulrich Apel) | tracés et ordre des traits | CC BY-SA 3.0 |
| CC-CEDICT (MDBG) | chinois → anglais | CC BY-SA 4.0 |
| Wiktionnaire / Wiktionary, extraits kaikki.org | japonais, chinois, coréen, vietnamien, thaï | CC BY-SA 4.0 et GFDL |
| Tatoeba | phrases d'exemple traduites | CC BY 2.0 FR |

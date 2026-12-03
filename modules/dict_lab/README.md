# dict_lab — dictionnaire Æther

Onglet **Outils → Dictionnaire** du Hub, ou sa fenêtre séparée (« Ouvrir le dictionnaire »). Japonais, chinois,
coréen, vietnamien et thaï, avec des sens en français quand le Wiktionnaire en a, sinon en anglais. Même idée que
la calculatrice : le modèle **cherche au lieu d'inventer**. Chaque réponse cite sa source ; un mot absent est dit
absent.

## Installation

1. Une fois : touche **Menu → Installer les dictionnaires**. Environ 590 Mo sont téléchargés depuis les sites des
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

### Niveau, accent, furigana, cartes

- **Niveau** : une étiquette « JLPT N5 » à « N1 » (listes de Jonathan Waller : il n'existe plus de liste officielle,
  c'est donc indicatif) ou « HSK 1 » à « HSK 7-9 » (HSK 3.0, sinon l'ancien HSK 2.0, marqué « ancien »).
- **Accent tonal** (japonais, Kanjium) : sous le mot, les mores hautes sont soulignées en haut, les basses en bas, et
  la chute est marquée ; « plat (heiban) », « atamadaka », « nakadaka » ou « odaka » en clair.
- **ふりがな** : colle un texte japonais, les lectures s'affichent au-dessus des kanji (SudachiPy ; sans lui, la
  lecture du dictionnaire). Les kanji dont la lecture est inconnue sont listés. Même chose pour les agents :
  outil `dict_furigana`.
- **暗記 (cartes)** : « ＋ 暗記 carte » sur une fiche, ou « Ajouter les mots de l'historique ». Révision par
  répétition espacée (À revoir, Difficile, Bien, Facile) ; les cartes restent dans ce navigateur.

### Traduction automatique (bouton)

Quand un mot est absent, ou quand ses sens n'existent qu'en anglais, un bouton demande une traduction au **modèle
local** du Hub. La réponse est encadrée et marquée « traduction automatique, ne vient d'aucun dictionnaire, à
vérifier » ; si le modèle ne connaît pas le mot, il le dit. Ce bouton n'existe pas pour les agents : leurs outils ne
donnent que ce qui est dans les dictionnaires.

### Écriture à la main

Les traits tracés sont comparés aux 6 700 modèles de KanjiVG (kanji et kana), **dans l'ordre et dans le sens** des
traits, comme sur un vrai dictionnaire électronique ; un trait en plus ou en moins reste toléré. « ↶ dernier trait »
efface le dernier, « → saisie » ajoute le premier candidat à la recherche.

### Son

Le bouton Son lit le mot avec une **voix installée sur ce PC** ; rien n'est envoyé en ligne (`speech.py`) :

1. le Hub prononce avec une **voix de Windows « OneCore »** (API Windows.Media.SpeechSynthesis via PowerShell, texte
   par l'entrée standard) ou, à défaut, une **voix Piper** du module voice qui parle la langue ; le WAV revient à la
   page, décodé par Web Audio (la CSP du Hub n'autorise pas de média `data:`). Ça marche donc aussi dans une
   fenêtre sans synthèse vocale (navigateur intégré, WebView : essai du 03/12, ils ne voient aucune voix) ;
2. sinon, voix locale du navigateur (`speechSynthesis`, `localService` seulement).

Jamais de voix d'une autre langue à la place : sans voix japonaise, la page le dit et explique où en ajouter
(Windows : Paramètres › Heure et langue › Voix › Ajouter des voix ; droits d'administrateur). Menu liste, langue par
langue, la voix retenue (Windows, Piper ou navigateur).

### Analyse de phrase

`私は昨日りんごを食べました。` → chaque mot, sa forme de base (食べ → 食べる), sa lecture et son sens. Les particules et
auxiliaires prennent l'entrée grammaticale (ます : « politesse », pas la truite). Coréen : les terminaisons sont
grisées et les verbes ramenés à leur forme en -다 (가 → 가다). Les mots absents sont listés à part.

## Pour les agents (MCP)

Serveur MCP `aethertwin_dico` (`python -I modules/dict_lab/mcp_server.py`) : `dict_chercher`, `dict_analyser`,
`dict_kanji`, `dict_cles`, `dict_exemples`, `dict_furigana`, `dict_etat`. Si un outil répond `trouve: false`, l'agent doit dire qu'il
ne sait pas au lieu d'inventer un sens. Commande Hub `hermes_register` pour le déclarer chez Hermes.

Hermes ne transmet pas au modèle les consignes des serveurs MCP : chaque branchement chez Hermes (ce module et tous
les autres, via `hermes_link.register_server`) réécrit donc un bloc de **consignes permanentes** dans le `SOUL.md`
de Hermes (`modules/dev_launcher/hermes_rules.py`) : appeler l'outil avant de répondre, ne rien inventer, citer la
source et le niveau, plus une ligne par outil branché (dictionnaire, WoW Assistant, calculatrice, chimie, données,
Linux, voix, pixel, JRPG, ArtCraft). Seul ce bloc est géré ; le reste de SOUL.md n'est pas touché, sauvegarde avant.
Plus besoin d'écrire « cherche avec dict_chercher, cite la source » dans chaque question.

Commandes du module (`POST /modules/dict_lab/command/<commande>`) : `status`, `install`, `lookup`, `analyze`,
`kanji`, `radicals`, `by_radicals`, `examples`, `handwriting`, `furigana`, `traduire` (traduction automatique,
marquée), `voix` (voix trouvées, par langue), `parler` (WAV en base64, ou `absent` avec la marche à suivre),
`sources`, `tools`, `tool`, `hermes`, `hermes_register`.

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
| Kanjium (mifunetoshiro) | accent tonal japonais | CC BY-SA 4.0 |
| Listes JLPT de Jonathan Waller (via elzup/jlpt-word-list) | niveau JLPT (indicatif) | CC BY |
| complete-hsk-vocabulary (drkameleon) | niveau HSK | MIT |

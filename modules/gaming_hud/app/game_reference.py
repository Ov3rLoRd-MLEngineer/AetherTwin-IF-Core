"""
Base de référence du jeu et lexique français/anglais, pour des réponses vérifiées (outils MCP de modules/verif).

- **Noms français** : tables du jeu installé (DB2 lues par AetherWow3D) pour la version exacte du dossier choisi :
  sorts et effets (« SpellName »), objets (« ItemSparse »), hauts faits (« Achievement »), monnaies
  (« CurrencyTypes »). Les titres de quêtes ne sont pas dans ces tables (le serveur les envoie en jeu) : la base
  apprise d'Aether Quest les couvre.
- **Noms anglais** : le jeu n'est installé que dans une langue ; les noms anglais des sorts et des objets
  d'équipement viennent des données générées par SimulationCraft (GPL-3.0, voir simc_data.py), reliées par numéro.

Chaque résultat dit d'où il vient (table, version, build de SimulationCraft). Index des noms en cache par version.
"""

import gzip
import json
import os
import re
import unicodedata

import gameversion

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache", "game_reference")
ASSETS_CACHE = os.path.join(HERE, "cache", "aetherwow3d")

# genre -> (table du jeu, colonne du nom)
KINDS = {
    "spell": ("SpellName", "Name_lang"),
    "item": ("ItemSparse", "Display_lang"),
    "achievement": ("Achievement", "Title_lang"),
    "currency": ("CurrencyTypes", "Name_lang"),
}
ENGLISH = ("spell", "item")  # genres dont SimulationCraft donne les noms anglais


def norm(text):
    """Sans accents ni majuscules, apostrophes et espaces insécables ramenés au plus simple."""
    text = unicodedata.normalize("NFKD", str(text or "").replace("’", "'").replace("\xa0", " "))
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return re.sub(r"\s+", " ", text).strip()


def _product_folder(game_path):
    return os.path.basename(os.path.normpath(game_path))


class Reference:
    """Noms des sorts, objets, hauts faits et monnaies d'une version installée, avec les noms anglais connus.

    `assets_factory(wow_root, dossier)` -> objet avec `.table(nom).rows()` (AetherWow3D par défaut) ;
    `english(genre)` -> (build, {numéro: nom}) ou None (SimulationCraft par défaut)."""

    def __init__(self, game_path, cache_dir=CACHE, assets_factory=None, english=None):
        self.game_path = game_path
        self.folder = _product_folder(game_path)
        info = gameversion.build_info(game_path)
        self.version = info.get("version") or "inconnue"
        self.flavor = info.get("flavor", "")
        self.cache_dir = cache_dir
        self._assets_factory = assets_factory
        self._english = english
        self._names, self._en, self._en_build, self._en_error = {}, {}, {}, {}

    # --- noms français, depuis les tables du jeu -------------------------------------------------------------
    def _assets(self):
        if self._assets_factory is None:
            from aetherwow3d.assets import Assets

            return Assets(os.path.dirname(os.path.normpath(self.game_path)), self.folder, ASSETS_CACHE)
        return self._assets_factory(os.path.dirname(os.path.normpath(self.game_path)), self.folder)

    def _cache_path(self, kind):
        safe = re.sub(r"[^\w.-]", "_", f"{self.folder}_{self.version}_{kind}")
        return os.path.join(self.cache_dir, safe + ".json.gz")

    def names(self, kind):
        if kind not in KINDS:
            raise ValueError(f"genre inconnu : {kind} (attendu : {', '.join(KINDS)})")
        if kind in self._names:
            return self._names[kind]
        path = self._cache_path(kind)
        try:
            with gzip.open(path, "rt", encoding="utf-8") as f:
                names = {int(k): v for k, v in json.load(f).items()}
        except (OSError, ValueError):
            table, column = KINDS[kind]
            names = {}
            for row in self._assets().table(table).rows():
                name = row.get(column)
                if isinstance(name, str) and name.strip() and isinstance(row.get("ID"), int):
                    names[row["ID"]] = name
            if names:
                os.makedirs(self.cache_dir, exist_ok=True)
                with gzip.open(path + ".tmp", "wt", encoding="utf-8") as f:
                    json.dump(names, f, ensure_ascii=False)
                os.replace(path + ".tmp", path)
        self._names[kind] = names
        return names

    # --- noms anglais, depuis SimulationCraft ----------------------------------------------------------------
    def english(self, kind):
        if kind not in ENGLISH:
            return {}
        if kind not in self._en:
            try:
                if self._english is not None:
                    build, names = self._english(kind)
                else:
                    import simc_data

                    build, names, _meta = simc_data.english_names(kind)
                self._en[kind], self._en_build[kind] = names or {}, build
            except Exception as e:  # hors ligne : les noms français restent
                self._en[kind], self._en_build[kind] = {}, ""
                self._en_error[kind] = f"{type(e).__name__}: {e}"
        return self._en[kind]

    def _entry(self, kind, ident):
        fr = self.names(kind).get(ident, "")
        en = self.english(kind).get(ident, "") if kind in ENGLISH else ""
        return {"kind": kind, "id": ident, "fr": fr, "en": en}

    def sources(self, kind):
        table, column = KINDS[kind]
        out = {"fr": f"fichiers du jeu installé ({self.folder} {self.version}), table {table}.{column}"}
        if kind in ENGLISH:
            build = self._en_build.get(kind, "")
            if self._en.get(kind):
                out["en"] = f"SimulationCraft (GPL-3.0), données générées pour le build {build or 'inconnu'}"
                if build and build != self.version:
                    out["attention"] = (
                        f"noms anglais du build {build}, jeu installé en {self.version} : un nom "
                        "récent peut manquer ou avoir changé"
                    )
            else:
                out["en"] = "indisponible" + (f" ({self._en_error[kind]})" if kind in self._en_error else "")
        return out

    # --- recherche --------------------------------------------------------------------------------------------
    def get(self, kind, ident):
        try:
            ident = int(ident)
        except (TypeError, ValueError):
            raise ValueError("numéro attendu") from None
        entry = self._entry(kind, ident)
        return {"found": bool(entry["fr"] or entry["en"]), "result": entry, "sources": self.sources(kind)}

    def search(self, kind, query, limit=20):
        """Noms français ou anglais contenant `query` (sans accents) ; un numéro cherche directement l'objet."""
        query = str(query or "").strip()
        if not query:
            raise ValueError("texte à chercher vide")
        if query.isdigit():
            return self.get(kind, int(query))
        q = norm(query)
        limit = max(1, min(int(limit or 20), 100))
        fr, en = self.names(kind), self.english(kind)
        scored = {}
        for names in (fr, en):
            for ident, name in names.items():
                n = norm(name)
                if q in n:
                    rank = 0 if n == q else 1 if n.startswith(q) else 2
                    scored[ident] = min(scored.get(ident, 9), rank)
        # exact, puis début de nom, puis ailleurs ; à égalité, les numéros connus de SimulationCraft (sorts des
        # joueurs, équipement) avant les effets internes qui portent le même nom
        hits = sorted(scored, key=lambda i: (scored[i], i not in en, len(fr.get(i) or en.get(i) or ""), i))
        return {
            "found": len(hits),
            "results": [self._entry(kind, i) for i in hits[:limit]],
            "sources": self.sources(kind),
        }

    def translate(self, term, limit=10):
        """Lexique : le terme (français ou anglais) dans l'autre langue, pour les sorts et les objets."""
        out = {}
        for kind in ENGLISH:
            res = self.search(kind, term, 100)
            rows = res["results"] if "results" in res else ([res["result"]] if res.get("found") else [])
            pairs = {}  # un même couple de noms pour plusieurs numéros : une seule ligne
            for r in rows:
                if r["fr"] and r["en"]:
                    pairs.setdefault((r["fr"], r["en"]), []).append(r["id"])
            if pairs:
                out[kind] = {
                    "results": [
                        {"fr": fr, "en": en, "ids": ids[:10], "count": len(ids)}
                        for (fr, en), ids in list(pairs.items())[:limit]
                    ],
                    "sources": res["sources"],
                }
        note = (
            ""
            if out
            else (
                "aucun couple français/anglais : les noms anglais ne couvrent que les sorts et "
                "l'équipement connus de SimulationCraft (pas les objets courants ni les quêtes)"
            )
        )
        return {"found": sum(len(v["results"]) for v in out.values()), "kinds": out, "note": note}

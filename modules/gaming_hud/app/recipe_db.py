"""
Toutes les recettes d'un métier lues dans les tables du jeu installé, pour les versions où le jeu ne les liste pas
(Classic Era, TBC, MoP Classic, Forever : la fenêtre du métier ne montre que les recettes apprises).

Tables lues (DB2, via AetherWow3D) : SkillLine (le métier), SkillLineAbility (ses sorts et le niveau requis),
SpellName, SpellReagents (composants), SpellEffect (objet créé) et SpellMisc (icône). Rien n'est téléchargé.
"""

import unicodedata

PROFESSION_CATEGORIES = (9, 11)  # SkillLine.CategoryID : métiers secondaires, métiers principaux
CREATE_ITEM = 24  # SpellEffect.Effect : crée un objet

# niveau maximal des métiers par version : les tables gardent des recettes d'autres phases (Saison de la découverte,
# Burning Crusade…) que la version ne propose pas
SKILL_CAP = {"_classic_era_": 300, "_anniversary_": 300, "_classic_": 600}

# paliers de compétence, comme les rangs du maître de métier (Apprenti, Compagnon…)
BRACKETS = (
    (1, "Apprenti"),
    (75, "Compagnon"),
    (150, "Expert"),
    (225, "Artisan"),
    (300, "Maître"),
    (375, "Grand maître"),
    (450, "Illustre"),
    (525, "Zen"),
)


def _key(name):
    """Nom comparable : minuscules, sans accents ni espaces autour."""
    text = unicodedata.normalize("NFD", str(name or "").lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch)).strip()


def bracket(rank):
    """Catégorie d'une recette d'après le niveau requis : « 075 · Compagnon » (le numéro garde l'ordre du jeu)."""
    rank = int(rank or 0)
    start, label = BRACKETS[0]
    for low, name in BRACKETS:
        if rank >= low:
            start, label = low, name
    return f"{start:03d} · {label}"


def skill_line(assets, profession):
    """Identifiant SkillLine du métier nommé (nom du jeu, dans la langue du client), ou 0."""
    lines, target = assets.table("SkillLine"), _key(profession)
    if not target:
        return 0
    loose = 0
    for rid in lines.ids():
        row = lines.row(rid) or {}
        if row.get("CategoryID") not in PROFESSION_CATEGORIES:
            continue
        name = _key(row.get("DisplayName_lang"))
        if name == target:
            return rid
        if name and not loose and (name in target or target in name):
            loose = rid
    return loose


def profession_recipes(assets, profession, folder=""):
    """Recettes du métier (format de CraftSystem, source « db », non apprises par défaut), triées par niveau.
    Le niveau d'une recette est celui où elle devient jaune (TrivialSkillLineRankLow) : MinSkillLineRank vaut 1
    partout dans les tables Classic."""
    cap = SKILL_CAP.get(folder, 0)
    sid = skill_line(assets, profession)
    if not sid:
        return []
    names = assets.table("SpellName")
    reagents = assets.rows_by("SpellReagents", "SpellID")
    effects = assets.rows_by("SpellEffect", "SpellID")
    misc = assets.rows_by("SpellMisc", "SpellID")
    out, seen, seen_names = [], set(), set()

    def level(row):
        return max(row.get("MinSkillLineRank") or 0, row.get("TrivialSkillLineRankLow") or 0)

    abilities = sorted(
        assets.rows_by("SkillLineAbility", "SkillLine").get(sid, []), key=lambda r: (level(r), r.get("Spell") or 0)
    )
    for ability in abilities:
        spell = ability.get("Spell") or 0
        if not spell or spell in seen or not reagents.get(spell):  # sans composant : rang du métier, pas une recette
            continue
        name = (names.row(spell) or {}).get("Name_lang")
        rank = level(ability)
        if not name or name in seen_names or (cap and rank > cap):
            continue
        seen.add(spell)
        seen_names.add(name)
        row = reagents[spell][0]
        materials = [
            {"item_id": item, "item_ids": [item], "name": "", "quantity": count or 1}
            for item, count in zip(row.get("Reagent") or [], row.get("ReagentCount") or [], strict=False)
            if item
        ]
        item, quantity = 0, 1
        for effect in effects.get(spell, []):
            if effect.get("Effect") == CREATE_ITEM and effect.get("EffectItemType"):
                item, quantity = effect["EffectItemType"], max(1, effect.get("EffectBasePoints") or 1)
                break
        # icône de l'objet fabriqué (comme en jeu) ; celle du sort seulement sans objet (enchantements)
        icon = (
            0
            if item
            else next((m.get("SpellIconFileDataID") for m in misc.get(spell, []) if m.get("SpellIconFileDataID")), 0)
        )
        recipe = {
            "id": spell,
            "name": name,
            "profession": profession,
            "required_level": rank,
            "materials": materials,
            "crafted": False,
            "source": "db",
            "learned": False,
            "category": bracket(rank),
            "icon": icon or 0,
        }
        if item:
            recipe.update(out=item, outQty=quantity)
        out.append(recipe)
    return out

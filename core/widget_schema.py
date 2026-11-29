"""Interface générée à la volée : petit schéma JSON fourni par un module, assemblé par le Hub.

Un module décrit ce qu'il veut montrer (`ModuleBase.widget_schema()`) ; le Hub l'affiche sur l'Accueil quand le
module est actif, sans code d'interface propre au module. Quatre sortes de widgets :

    {"title": "WoW Assistant", "sections": [
        {"title": "Personnage", "widgets": [
            {"type": "text",   "text": "Lyra, niveau 80"},
            {"type": "gauge",  "label": "Expérience", "value": 42, "max": 100, "unit": "%"},
            {"type": "list",   "label": "Quêtes", "items": ["…", "…"]},
            {"type": "button", "label": "Rafraîchir", "command": "refresh", "notify": true}
        ]}
    ]}

Un bouton appelle une commande **du module lui-même** (`/modules/<nom>/command/<commande>`, ou `notify` pour une
commande sans réponse) : jamais une adresse ni une commande d'un autre module. Tout est borné (longueurs, nombres)
et les champs inconnus sont ignorés : le schéma vient d'un processus de module, le Hub ne lui fait pas confiance.
"""
from __future__ import annotations

import math
import re
from typing import Any

MAX_SECTIONS, MAX_WIDGETS, MAX_ITEMS = 8, 24, 30
MAX_TEXT, MAX_LABEL = 400, 80
COMMAND = re.compile(r"^[a-z][a-z0-9_]{0,40}$")
TYPES = ("text", "gauge", "list", "button")


class WidgetSchemaError(ValueError):
    """Schéma illisible : pas un objet, type de widget inconnu, bouton sans commande valable…"""


def _text(value: Any, limit: int) -> str:
    text = " ".join(str(value if value is not None else "").split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _number(value: Any, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
        raise WidgetSchemaError(f"{what} : nombre attendu")
    return float(value)


def _widget(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise WidgetSchemaError("un widget doit être un objet")
    kind = raw.get("type")
    if kind == "text":
        return {"type": "text", "text": _text(raw.get("text"), MAX_TEXT)}
    if kind == "gauge":
        value, top = _number(raw.get("value", 0), "jauge"), _number(raw.get("max", 100), "maximum de jauge")
        if top <= 0:
            raise WidgetSchemaError("maximum de jauge : nombre positif attendu")
        return {"type": "gauge", "label": _text(raw.get("label"), MAX_LABEL), "value": max(0.0, min(value, top)),
                "max": top, "unit": _text(raw.get("unit"), 12)}
    if kind == "list":
        items = raw.get("items") if raw.get("items") is not None else []
        if not isinstance(items, list):
            raise WidgetSchemaError("liste : tableau attendu")
        return {"type": "list", "label": _text(raw.get("label"), MAX_LABEL),
                "items": [_text(item, MAX_LABEL * 2) for item in items[:MAX_ITEMS]],
                "more": max(0, len(items) - MAX_ITEMS)}
    if kind == "button":
        command = str(raw.get("command") or "")
        if not COMMAND.match(command) or command == "stop":
            raise WidgetSchemaError(f"bouton : commande invalide {command!r}")
        payload = raw.get("payload") or {}
        if not isinstance(payload, dict):
            raise WidgetSchemaError("bouton : `payload` doit être un objet")
        return {"type": "button", "label": _text(raw.get("label") or command, MAX_LABEL), "command": command,
                "payload": payload, "notify": bool(raw.get("notify"))}
    raise WidgetSchemaError(f"type de widget inconnu : {kind!r} (attendus : {', '.join(TYPES)})")


def validate(raw: Any) -> dict[str, Any]:
    """Schéma propre et borné, prêt à afficher. Lève `WidgetSchemaError` s'il est illisible."""
    if not isinstance(raw, dict):
        raise WidgetSchemaError("le schéma doit être un objet")
    sections = raw.get("sections") if raw.get("sections") is not None else []
    if not isinstance(sections, list):
        raise WidgetSchemaError("`sections` doit être un tableau")
    out = []
    for section in sections[:MAX_SECTIONS]:
        if not isinstance(section, dict):
            raise WidgetSchemaError("une section doit être un objet")
        widgets = section.get("widgets") if section.get("widgets") is not None else []
        if not isinstance(widgets, list):
            raise WidgetSchemaError("`widgets` doit être un tableau")
        out.append({"title": _text(section.get("title"), MAX_LABEL),
                    "widgets": [_widget(w) for w in widgets[:MAX_WIDGETS]]})
    return {"title": _text(raw.get("title"), MAX_LABEL), "sections": out}


def is_empty(schema: dict[str, Any]) -> bool:
    return not any(section["widgets"] for section in schema.get("sections", []))

"""
WowDevSandbox : dessin de l'écran du jeu simulé (liste de dessin produite par widgets.lua) avec pygame.

Textures : fichiers des addons (TGA, PNG, BLP) dans le faux dossier du jeu, icônes et textures du jeu par numéro de
fichier ou par chemin « Interface\\… » (lus dans les fichiers du jeu installé, jamais copiés ailleurs que dans le
cache local). Ce qui est introuvable devient un aplat de la couleur demandée. Repère du jeu : origine en bas à
gauche ; repère de pygame : en haut à gauche.
"""

from __future__ import annotations

import re
from pathlib import Path

import pygame

from modules.wow_dev_sandbox.runtime import plain

COLOR_RUN = re.compile(r"\|c([0-9a-fA-F]{8})(.*?)(?:\|r|$)", re.S)


def _rgb(color, default=(255, 255, 255)):
    if not color:
        return default
    vals = [color.get(k) for k in (1, 2, 3)] if isinstance(color, dict) else list(color)[:3]
    try:
        return tuple(max(0, min(255, int(float(v) * 255))) for v in vals[:3])
    except (TypeError, ValueError):
        return default


def segments(text: str, base):
    """[(texte, couleur)] d'après les codes |cAARRGGBB … |r du jeu."""
    out, pos = [], 0
    text = str(text or "")
    for m in COLOR_RUN.finditer(text):
        if m.start() > pos:
            out.append((plain(text[pos : m.start()]), base))
        hexa = m.group(1)
        out.append((plain(m.group(2)), (int(hexa[2:4], 16), int(hexa[4:6], 16), int(hexa[6:8], 16))))
        pos = m.end()
    if pos < len(text):
        out.append((plain(text[pos:]), base))
    return [(t, c) for t, c in out if t]


class Painter:
    def __init__(self, addons_dir: Path, assets=None, font_file: str | None = None):
        self.addons_dir = Path(addons_dir)
        self.assets = assets
        self.font_file = font_file if font_file and Path(font_file).is_file() else None
        self._fonts: dict[int, pygame.font.Font] = {}
        self._tex: dict = {}
        self._under: dict = {}

    # ------------------------------------------------------------------ polices
    def font(self, size: int) -> pygame.font.Font:
        size = max(6, int(size))
        if size not in self._fonts:
            self._fonts[size] = (
                pygame.font.Font(self.font_file, size) if self.font_file else pygame.font.SysFont("arial", size)
            )
        return self._fonts[size]

    # ------------------------------------------------------------------ textures
    def _decode(self, data: bytes):
        from aetherwow3d.scene import decode_texture

        w, h, rgba = decode_texture(data)
        return pygame.image.frombuffer(bytes(rgba), (w, h), "RGBA").convert_alpha()

    def texture(self, tex):
        if tex in (None, "", 0):
            return None
        if tex in self._tex:
            return self._tex[tex]
        surf = None
        try:
            if isinstance(tex, (int, float)) or str(tex).isdigit():
                if self.assets is not None:
                    found = self.assets.texture(int(tex))
                    if found:
                        surf = pygame.image.frombuffer(bytes(found[2]), (found[0], found[1]), "RGBA").convert_alpha()
            else:
                path = str(tex).replace("\\", "/")
                low = path.lower()
                if low.startswith("interface/addons/"):
                    rel = Path(path[len("interface/addons/") :])
                    base = self.addons_dir / rel
                    for cand in ([base] if base.suffix else []) + [
                        base.with_suffix(e) for e in (".tga", ".png", ".blp")
                    ]:
                        if cand.is_file():
                            surf = (
                                self._decode(cand.read_bytes())
                                if cand.suffix.lower() == ".blp"
                                else pygame.image.load(str(cand)).convert_alpha()
                            )
                            break
                elif self.assets is not None:
                    folder, _, name = low.rpartition("/")
                    if folder not in self._under:
                        self._under[folder] = self.assets.listfile.under(folder + "/")
                    files = self._under[folder]
                    fid = files.get(low if low.endswith(".blp") else low + ".blp") or files.get(low)
                    if fid:
                        found = self.assets.texture(fid)
                        if found:
                            surf = pygame.image.frombuffer(
                                bytes(found[2]), (found[0], found[1]), "RGBA"
                            ).convert_alpha()
        except Exception:  # noqa: BLE001 — texture illisible : aplat de couleur
            surf = None
        self._tex[tex] = surf
        return surf

    # ------------------------------------------------------------------ dessin
    def _rect(self, item, area: pygame.Rect, scale: float) -> pygame.Rect:
        h = area.h
        x = area.x + item["x"] * scale
        y = area.y + h - (item["y"] + item["h"]) * scale
        return pygame.Rect(round(x), round(y), max(1, round(item["w"] * scale)), max(1, round(item["h"] * scale)))

    def _clip(self, item, area, scale):
        c = item.get("clip")
        if not c:
            return area
        r = self._rect(
            {"x": c[1], "y": c[2], "w": c[3], "h": c[4]}
            if isinstance(c, dict)
            else {"x": c[0], "y": c[1], "w": c[2], "h": c[3]},
            area,
            scale,
        )
        return r.clip(area)

    def draw(self, surface: pygame.Surface, items: list, area: pygame.Rect, game_h: float, minimap=None):
        scale = area.h / float(game_h)
        surface.fill((18, 22, 30), area)
        if minimap:  # fond de la minicarte : disque, comme en jeu
            r = self._rect(minimap, area, scale)
            pygame.draw.circle(surface, (40, 58, 44), r.center, r.w // 2)
            pygame.draw.circle(surface, (150, 130, 80), r.center, r.w // 2, 3)
            label = self.font(11).render(minimap.get("zone", ""), True, (230, 210, 140))
            surface.blit(label, label.get_rect(midtop=(r.centerx, r.bottom + 4)))
        tooltip = None
        for item in items:
            kind = item.get("kind")
            if kind == "hit":
                continue
            if kind == "tooltip":
                tooltip = item
                continue
            clip = self._clip(item, area, scale)
            surface.set_clip(clip)
            alpha = float(item.get("alpha", 1) or 0)
            if kind == "backdrop":
                r = self._rect(item, area, scale)
                col = _rgb(item.get("color"), (10, 10, 14))
                a = item["color"].get(4, 0.85) if isinstance(item.get("color"), dict) else 0.85
                box = pygame.Surface(r.size, pygame.SRCALPHA)
                box.fill((*col, int(255 * alpha * float(a or 0))))
                surface.blit(box, r)
                if item.get("border") or item.get("edge"):
                    pygame.draw.rect(surface, _rgb(item.get("border"), (120, 110, 90)), r, 1)
            elif kind == "texture":
                r = self._rect(item, area, scale)
                img = self.texture(item.get("tex"))
                if img is not None:
                    coord = item.get("coord")
                    if coord:
                        vals = [coord.get(k) for k in range(1, len(coord) + 1)] if isinstance(coord, dict) else coord
                        if len(vals) >= 4:
                            iw, ih = img.get_size()
                            lf, rr, t, b = (float(v or 0) for v in vals[:4])
                            # gauche > droite ou haut > bas : le jeu retourne l'image (coins d'ornement en miroir)
                            x0, x1, y0, y1 = min(lf, rr), max(lf, rr), min(t, b), max(t, b)
                            sub = pygame.Rect(
                                int(x0 * iw), int(y0 * ih), max(1, round((x1 - x0) * iw)), max(1, round((y1 - y0) * ih))
                            )
                            img = img.subsurface(sub.clip(img.get_rect())) if sub.clip(img.get_rect()).w > 0 else img
                            if lf > rr or t > b:
                                img = pygame.transform.flip(img, lf > rr, t > b)
                    img = pygame.transform.smoothscale(img, r.size)
                    vc = item.get("vc")
                    if vc:
                        img = img.copy()
                        img.fill((*_rgb(vc), 255), special_flags=pygame.BLEND_RGBA_MULT)
                    if alpha < 1:
                        img.set_alpha(int(255 * alpha))
                    surface.blit(img, r)
                elif item.get("color"):
                    col = item["color"]
                    a = col.get(4, 1) if isinstance(col, dict) else 1
                    box = pygame.Surface(r.size, pygame.SRCALPHA)
                    box.fill((*_rgb(col), int(255 * alpha * float(a if a is not None else 1))))
                    surface.blit(box, r)
            elif kind == "line":
                h = area.h
                a = (area.x + item["x"] * scale, area.y + h - item["y"] * scale)
                b = (area.x + item["x2"] * scale, area.y + h - item["y2"] * scale)
                pygame.draw.line(
                    surface, _rgb(item.get("color"), (200, 200, 200)), a, b, max(1, int(item.get("thick", 1)))
                )
            elif kind in ("text", "edit"):
                self._text(surface, item, area, scale)
        surface.set_clip(None)
        if tooltip:
            self._tooltip(surface, tooltip, area)

    def _text(self, surface, item, area, scale):
        r = self._rect(item, area, scale)
        font = self.font(int((item.get("size") or 12) * scale))
        base = _rgb(item.get("color"), (255, 210, 0) if item["kind"] == "text" else (255, 255, 255))
        text = item.get("text", "")
        if item["kind"] == "edit":
            pygame.draw.rect(surface, (60, 60, 70), r, 1)
            text = text + ("|" if item.get("focus") else "")
        lines = []
        for para in str(text).split("\n"):
            words, line = para.split(" "), ""
            for word in words:
                trial = (line + " " + word).strip()
                if font.size(plain(trial))[0] > r.w + 2 and line:
                    lines.append(line)
                    line = word
                else:
                    line = trial
            lines.append(line)
        lh = font.get_linesize()
        total = lh * len(lines)
        jv = item.get("jv", "MIDDLE")
        y = r.y if jv == "TOP" else (r.bottom - total if jv == "BOTTOM" else r.centery - total // 2)
        for line in lines:
            parts = segments(line, base)
            width = sum(font.size(t)[0] for t, _ in parts)
            jh = item.get("jh", "CENTER") if item["kind"] == "text" else "LEFT"
            x = r.x if jh == "LEFT" else (r.right - width if jh == "RIGHT" else r.centerx - width // 2)
            for t, col in parts:
                img = font.render(t, True, col)
                surface.blit(img, (x, y))
                x += img.get_width()
            y += lh

    def _tooltip(self, surface, item, area):
        lines = item.get("lines") or {}
        rows = [lines[k] for k in sorted(lines)] if isinstance(lines, dict) else list(lines)
        font = self.font(13)
        rendered = []
        for row in rows:  # {texte, r, g, b, texte de droite}
            if isinstance(row, dict):
                left, right = row.get(1, ""), row.get(5, "")
                col = _rgb([row.get(2, 1), row.get(3, 1), row.get(4, 1)])
            else:
                left, right, col = row, "", (255, 255, 255)
            text = plain(left or "") + (("    " + plain(right)) if right else "")
            rendered.append(font.render(text, True, col))
        if not rendered:
            return
        w = max(i.get_width() for i in rendered) + 16
        h = sum(i.get_height() for i in rendered) + 12
        mx, my = pygame.mouse.get_pos()
        box = pygame.Rect(min(mx + 18, area.right - w), min(my + 18, area.bottom - h), w, h)
        pygame.draw.rect(surface, (8, 8, 20), box)
        pygame.draw.rect(surface, (140, 140, 160), box, 1)
        y = box.y + 6
        for img in rendered:
            surface.blit(img, (box.x + 8, y))
            y += img.get_height()


def hit_test(items: list, area: pygame.Rect, game_h: float, pos) -> int | None:
    """Fenêtre interactive la plus haute sous le point (coordonnées de l'écran)."""
    scale = area.h / float(game_h)
    gx = (pos[0] - area.x) / scale
    gy = (area.bottom - pos[1]) / scale
    for item in reversed(items):
        if (
            item.get("kind") == "hit"
            and item["x"] <= gx <= item["x"] + item["w"]
            and item["y"] <= gy <= item["y"] + item["h"]
        ):
            return int(item["id"])
    return None


def to_game(area: pygame.Rect, game_h: float, pos) -> tuple[float, float]:
    scale = area.h / float(game_h)
    return (pos[0] - area.x) / scale, (area.bottom - pos[1]) / scale


__all__ = ["Painter", "hit_test", "to_game", "segments"]

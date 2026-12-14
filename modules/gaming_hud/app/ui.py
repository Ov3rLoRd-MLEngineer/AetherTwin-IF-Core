"""
Interface utilisateur pour WoW Assistant
Style inspiré de l'interface de WoW : cadres sombres à bordure métallique, titres dorés,
fenêtre de personnage avec emplacements d'équipement, infobulles et onglets en bas.

Ce fichier contient le "moteur" (polices, cadres, clics, infobulles, défilement, saisie)
et l'onglet Personnage. Les autres onglets sont dans tabs.py.
"""

import os
import threading
import time
import webbrowser

import clipboard
import features
import i18n
import mousepos
import overlay as overlay_win
import pygame
import tabs
import voice as voice_mod
from character import EQUIPMENT_LAYOUT, Character, format_duration
from llm import PROVIDERS, STRATA_ENDPOINT, enabled_servers, guess_provider, list_models_at
from media import fit_image
from quests import QuestTracker
from theme import METALS, QUALITY_COLORS, C, apply_metal_colors, clean_wow_text, hex_to_rgb
from wowhead import IconCache, LinkResolver

from config import WoWConfig

SLOT_SHORT = {
    1: "Tête",
    2: "Cou",
    3: "Épaul.",
    15: "Dos",
    5: "Torse",
    4: "Chem.",
    19: "Tabard",
    9: "Poign.",
    10: "Mains",
    6: "Taille",
    7: "Jambes",
    8: "Pieds",
    11: "Ann. 1",
    12: "Ann. 2",
    13: "Bij. 1",
    14: "Bij. 2",
    16: "Main D.",
    17: "Main G.",
}

TAB_NAMES = [
    "Personnage",
    "Talents et grimoire",
    "Journal des quêtes",
    "Sacs",
    "Métiers",
    "Hauts Faits",
    "Collections du bataillon",
    "Historique d'activité",
    "Réputations et monnaies",
    "Semaine",
    "Instances et Chambre",
    "Hôtel des ventes",
    "Bilans",
    "Bestiaire",
    "Hermes",
    "Orihime",
]


class UI:
    """Affichage Pygame"""

    W, H = 1620, 860
    MIN_W, MIN_H = 1440, 820  # en dessous, la fiche d'équipement (taille fixe) serait coupée
    BOTTOM_MARGIN = 52  # hauteur réservée à la barre d'onglets (34 px + marges, sans ligne vide)
    TABS = TAB_NAMES
    FONT_SCALE = 1.0  # à ajuster si la police du jeu paraît trop petite / grande
    TOP, BOTTOM = 96, 776  # en-tête sur deux lignes : titre et boutons, puis micro / version / synchro
    HEADER_ROW2 = 56
    BRAND_LOGO = (
        60  # logo de l'en-tête (px), titre à sa hauteur                  # haut de la deuxième ligne de l'en-tête
    )
    HEADER_LINE = 88  # filet sous l'en-tête
    SLOT, PITCH = 54, 64

    def __init__(self, links=None, icons=None, settings=None, llm=None):
        pygame.init()
        UI.instance = self  # (utilisé par les tests automatiques)
        self._track_y = None  # (suivi de la hauteur du contenu des réglages)
        self.cur = "app"  # fenêtre en cours de traitement : "app" ou "overlay"
        self._modals = {}  # une fenêtre modale par fenêtre (app / overlay)
        self._quit_now = False  # « Oui » dans la confirmation : la boucle principale s'arrête
        # lancé seul (« Lancer WoW Assistant.bat ») : la fenêtre « Quitter » propose aussi de fermer son terminal
        self.standalone_console = os.environ.get("AETHERTWIN_WOW_CONSOLE") == "1"
        self.keep_terminal = False  # code de sortie 3 : le lanceur garde son terminal ouvert
        self._ctx_store = {"overlay": None}
        self.overlay_win = self.overlay_ren = None  # 2e fenêtre SDL (overlay), indépendante de la fenêtre principale
        self.overlay_on = False
        self.overlay_visible = True
        self.overlay_error = ""
        self._ov_mouse = None
        self._app_mouse = None  # souris dans la fenêtre principale (quand l'overlay est ouvert)
        mousepos.provider = self.mouse_pos
        self.W, self.H = self.saved_size(settings)
        # Fenêtre redimensionnable : l'interface se recalcule à la nouvelle taille (voir `_on_resize`).
        try:
            self.screen = pygame.display.set_mode((self.W, self.H), pygame.RESIZABLE, 32)  # 32 bits : surfaces alpha
        except pygame.error:
            self.screen = pygame.display.set_mode((self.W, self.H), 0, 32)
        pygame.display.set_caption(
            "WoW Assistant" + (" — bac à sable" if os.environ.get("WOW_ASSISTANT_SANDBOX") else "")
        )
        self._app_window = None
        try:
            self.app_sdl_window()  # ancré tout de suite : voir `app_sdl_window`
        except Exception:
            pass

        self.links = links or LinkResolver()
        self.icons = icons or IconCache()
        try:
            self.icons.set_locale(i18n.language())  # noms lus sur Wowhead : dans la langue de l'appli
        except Exception:
            pass
        self.settings = settings
        self.llm = llm
        self.media = None  # MediaStore (rendus Battle.net), branché par main.py
        self.bestiary = None  # Bestiary (journal de combat + addon), branché par main.py
        self.viewer3d = None  # Viewer3D (vue 3D facultative de Wowhead), branché par main.py
        self.engine3d = None  # AetherWow3D (vue 3D locale, fichiers du jeu), branché par main.py
        self._engine_rect = None  # cadre de la vue 3D locale sur la dernière image (souris)
        self._view3d = None  # (clé, chargeur) de ce que la vue 3D doit montrer (image en cours)
        self._embed = None  # cadre (logique) où incruster la vue 3D sur cette image
        self._can_embed = None
        self.market = None  # Market (prix HdV : Battle.net, TSM, Auctionator), branché par main.py
        self.manager = None  # WidgetManager (mode overlay)
        self.chat = None  # ChatState (widget Assistant)
        self.webhost = None  # WebHost (widgets web dans des processus isolés)
        self.vision = None  # VisionManager (captures d'écran)
        self.voice = None  # VoiceManager (micro, STT, TTS)
        self.actions = {}  # fonctions fournies par main.py (changer de mode, verrouiller, focus...)
        self.on_submit = {}  # touche Entrée dans un champ de saisie -> fonction
        self._clip_stack = []
        self.overlay_active = False  # True si le style transparent Windows est appliqué
        self.refresh_requested = False
        self.refresh_note = ("", 0.0)
        self._scrollbars = []
        self._drag = None
        self._cache = {}
        self.apply_metal()  # or, bronze ou argent (réglages)
        self.using_game_font = False
        self.fonts = self._load_fonts()
        self.background = self._build_background()

        self.W, self.H = self.screen.get_size()
        self.BOTTOM = self.H - self.BOTTOM_MARGIN
        self.active_tab = 0
        self.tab_order = self.saved_tab_order(settings, len(self.TABS))  # ordre d'affichage des onglets
        self._tab_rects = []  # [(rect, onglet)] de la dernière image, dans l'ordre affiché
        self._tab_drag = None  # Ctrl + glisser un onglet : {"tab": onglet, "x": position de la souris}
        self.scroll = {}  # clé de zone -> décalage
        self.inputs = {}  # clé de champ -> texte saisi
        self.focus = None  # champ de saisie actif
        self.state = {
            "spell_line": 0,
            "quest_id": None,
            "bag_type": None,
            "bag_view": "bags",
            "bank_tab": 0,
            "profession": None,
            "craftable_only": False,
            "collection": "mounts",
            "range": "7d",
            "ach_cat": None,
            "ach_open": [],
            "ach_filter": "all",
            "mount_filter": "all",
            "pet_filter": "all",
            "pet_type": None,
            "toy_filter": "all",
            "sel": {},
            "tm_open": [],
            "tm_class": None,
            "tm_sel": None,
            "activity_view": "evolution",
            "event_filter": "all",
            "stat_cat": None,
            "rep_group": None,
        }
        self._sel_regions = {}  # texte sélectionnable : clé -> (fenêtre, zone, lignes, image)
        self._selection = None  # {"key", "a": (ligne, car.), "b": (ligne, car.)}
        self._sel_drag = False
        self._buttons, self._tips, self._scroll_regions = [], [], []
        self._clip = None
        self._scrollbar = None
        self.ctx = None
        # saisie : curseur, « tout sélectionner », répétition des touches, menu du clic droit
        self._caret = (None, 0)  # (champ, position du curseur dans le texte)
        self._focus_prev = None  # champ qui avait la saisie à l'image précédente
        self.select_all = None  # champ dont tout le texte est sélectionné (Ctrl+A)
        self._keys_down = set()  # touches enfoncées : distingue un appui d'une répétition
        self._input_rects = {}  # champ -> (fenêtre, rect, image, début affiché) pour le clic droit / le clic
        self._masked = set()  # champs masqués (clés API) : jamais copiés
        self._frame = 0
        self._menu = None  # menu contextuel : {"win", "key", "rect"}
        try:
            pygame.key.set_repeat(400, 35)  # rester appuyé répète la touche (effacer, flèches, lettres)
        except pygame.error:
            pass

    # ================================================================== ressources
    def _load_fonts(self):
        sizes = {"tiny": 12, "small": 15, "medium": 18, "large": 24, "title": 30, "huge": 34}
        friz = WoWConfig.font_path("FRIZQT__.TTF")  # police du jeu si elle est installée
        fonts = {}
        for key, size in sizes.items():
            size = int(size * self.FONT_SCALE)
            font = None
            if friz:
                try:
                    font = pygame.font.Font(friz, size)
                except (pygame.error, OSError):
                    font = None
            if font is None:
                font = pygame.font.SysFont("segoeui,arial,dejavusans", size + 1, bold=key in ("title", "huge"))
            else:
                self.using_game_font = True
            fonts[key] = font
        return fonts

    # La police du jeu (Friz Quadrata) ne contient que les caractères latins : on remplace les symboles
    _GLYPHS = (("⚙  ", ""), ("↻  ", ""), ("🎤  ", ""), ("▸ ", "> "), ("▾ ", "v "), ("→", "->"), ("•", "-"))

    def _glyphs(self, text):
        text = str(text)
        for old, new in self._GLYPHS:
            if old in text:
                text = text.replace(old, new)
        return text

    @property
    def ellipsis(self):
        return "..." if self.using_game_font else "…"

    def _build_background(self):
        # Texture personnalisée si elle existe et est valide (background.tga / png / jpg)
        for ext in ("tga", "png", "jpg"):
            path = os.path.join(WoWConfig.ADDON_TEXTURES_DIR or "", f"background.{ext}")
            if os.path.isfile(path):
                try:
                    image = pygame.image.load(path).convert()
                    image = pygame.transform.smoothscale(image, (self.W, self.H))
                    shade = pygame.Surface((self.W, self.H))
                    shade.set_alpha(150)
                    image.blit(shade, (0, 0))
                    return image
                except pygame.error:
                    pass  # fichier de remplacement non valide : dégradé par défaut
        surface = pygame.Surface((self.W, self.H))
        top, bottom = C["bg_top"], C["bg_bottom"]
        for y in range(self.H):
            t = y / self.H
            color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            pygame.draw.line(surface, color, (0, y), (self.W, y))
        return surface

    # ================================================================== outils publics (utilisés par tabs.py)
    def color(self, color):
        return C[color] if isinstance(color, str) else color

    def text(self, text, font, color, pos, anchor="topleft", shadow=False, raw=False):
        """Affiche un texte (traduit si l'interface est en anglais ; `raw` : saisie de l'utilisateur, telle quelle)."""
        if shadow and color == "gold" and font in self.TITLE_FONTS:
            return self.title(text, font, pos, anchor, raw=raw)  # titres dorés : police des titres, en or
        color = self.color(color)
        text = self._glyphs(text if raw else i18n.tr(text))
        surface = self.fonts[font].render(text, True, color)
        rect = surface.get_rect(**{anchor: pos})
        if self._track_y is not None:
            self._track_y = max(self._track_y, rect.bottom)
        if shadow:
            self.screen.blit(self.fonts[font].render(text, True, (0, 0, 0)), rect.move(1, 1))
        self.screen.blit(surface, rect)
        return rect

    def width(self, text, font):
        """Largeur à l'écran d'un libellé, une fois traduit (pour dimensionner boutons et onglets)."""
        return self.fonts[font].size(self._glyphs(i18n.tr(text)))[0]

    def fit(self, text, font, max_width, raw=False):
        f = self.fonts[font]
        text = self._glyphs(text if raw else i18n.tr(text))
        if f.size(text)[0] <= max_width:
            return text
        dots = self.ellipsis
        while text and f.size(text + dots)[0] > max_width:
            text = text[:-1]
        return text + dots

    def wrap(self, text, font, width):
        lines, current = [], ""
        for word in self._glyphs(i18n.tr(text)).split(" "):
            test = (current + " " + word).strip()
            if not current or self.fonts[font].size(test)[0] <= width:
                current = test
            else:
                lines.append(current)
                current = word
        if current:
            lines.append(current)
        return lines or [""]

    def frame(self, rect, title=None):
        """Cadre à liseré doré, ombre douce et coins ornés (dessinés ici, aucune image du jeu)."""
        x, y, w, h = (int(v) for v in rect)
        if w > 4 and h > 4:
            self.screen.blit(
                self._frame_surface(w, h, shadow=getattr(self, "mode", "app") != "overlay"), (x - 8, y - 8)
            )
        if title:
            self.header((x + 10, y + 8, w - 20, 26), title)

    def header(self, rect, text):
        """Bandeau de section : fond en dégradé, liseré bronze, losanges aux bouts, titre en or centré."""
        x, y, w, h = (int(v) for v in rect)
        self.screen.blit(self._header_surface(w, h), (x, y))
        self.title(text, "medium", (x + w // 2, y + h // 2), anchor="center")

    def centered_line(self, pieces, cx, y, max_width=None):
        """Une ligne de morceaux [(texte, police, couleur)] centrée sur cx, posés sur une même ligne de base
        (les polices de tailles différentes restent alignées). Le dernier morceau est raccourci s'il déborde."""
        pieces = [(self._glyphs(i18n.tr(t)), f, col) for t, f, col in pieces]
        if max_width:
            head = sum(self.fonts[f].size(t)[0] for t, f, _ in pieces[:-1])
            last, f, col = pieces[-1]
            pieces[-1] = (self.fit(last, f, max(20, max_width - head), raw=True), f, col)
        total = sum(self.fonts[f].size(t)[0] for t, f, _ in pieces)
        base = y + max(self.fonts[f].get_ascent() for _, f, _ in pieces)
        px = cx - total // 2
        for t, f, col in pieces:
            self.text(t, f, col, (px, base - self.fonts[f].get_ascent()), raw=True)
            px += self.fonts[f].size(t)[0]

    def title_bar(self, rect, text, dim=False):
        """Barre de titre d'un widget de l'overlay : bandeau du Hub, losange à gauche, titre en or centré (gris quand
        le mode Focus l'a réduit), raccourci pour laisser la place aux boutons de droite."""
        x, y, w, h = (int(v) for v in rect)
        self.screen.blit(self._header_surface(w, h, right_mark=False), (x, y))
        shown = self.title_fit(text, "small", w - 120)
        self.title(shown, "small", (x + w // 2, y + h // 2), anchor="center", color="gray" if dim else None, raw=True)

    def _header_surface(self, w, h, right_mark=True):
        cache = self._cache.setdefault("headers", {})
        if (w, h, right_mark) not in cache:
            surf = self._rounded_gradient((w, h), (52, 46, 36), (26, 24, 24), 6)
            border = self._rounded_gradient((w, h), *self.BRONZE, 6)
            inner = pygame.Surface((w, h), pygame.SRCALPHA)
            pygame.draw.rect(inner, (255, 255, 255, 255), (1, 1, w - 2, h - 2), border_radius=5)
            border.blit(inner, (0, 0), special_flags=pygame.BLEND_RGBA_SUB)  # ne garde que le liseré
            surf.blit(border, (0, 0))
            self._shine(surf, (255, 232, 170, 40), (6, 1), (w - 7, 1))
            for cx in (7, w - 8) if right_mark else (7,):
                cy = h // 2
                pygame.draw.polygon(surf, self.ORNAMENT, [(cx, cy - 4), (cx + 4, cy), (cx, cy + 4), (cx - 4, cy)])
            cache[(w, h, right_mark)] = surf
        return cache[(w, h, right_mark)]

    def bar(self, rect, percent, fill, back):
        x, y, w, h = rect
        pygame.draw.rect(self.screen, back, rect, border_radius=4)
        if percent > 0:
            pygame.draw.rect(self.screen, fill, (x, y, max(4, int(w * min(percent, 100) / 100)), h), border_radius=4)
        pygame.draw.rect(self.screen, C["frame"], rect, 1, border_radius=4)

    def _register(self, bucket, rect, payload):
        rect = pygame.Rect(rect)
        visible = rect.clip(self._clip) if self._clip else rect
        if visible.w > 0 and visible.h > 0:
            bucket.append((visible, payload))

    def click(self, rect, fn):
        """Zone cliquable (clic gauche)."""
        self._register(self._buttons, rect, fn)

    def click2(self, rect, left, right):
        """Zone cliquable des deux boutons (simulateur de talents : clic gauche ajoute, clic droit retire)."""

        class _Both:
            def __call__(self):
                left()

        both = _Both()
        both.right = right
        self._register(self._buttons, rect, both)

    def tip(self, rect, tip):
        """Infobulle au survol : dict {'rows': [(texte, couleur, texte_droit)], 'border': couleur, 'footer': texte}
        ou fonction qui le renvoie (calculé seulement au survol)."""
        self._register(self._tips, rect, tip)

    def link(self, rect, url):
        if url:
            self.click(rect, lambda u=url: self._open_url(u))

    ON_WORDS = (": oui", ": activé", ": activée", ": activées", ": activés", ": on")
    OFF_WORDS = (
        ": non",
        ": désactivé",
        ": désactivée",
        ": désactivées",
        ": désactivés",
        ": coupé",
        ": coupée",
        ": off",
    )

    @classmethod
    def switch_state(cls, label):
        """True / False pour un bouton à deux états (« … : oui », « … : non », « Overlay On »…), sinon None."""
        text = str(label).strip()
        if text.endswith(" On"):
            return True
        if text.endswith(" Off"):
            return False
        low = text.lower()
        if low.endswith(cls.ON_WORDS):
            return True
        if low.endswith(cls.OFF_WORDS):
            return False
        return None

    def pill(self, rect, label, active, fn, font="small", state=None):
        """Petit bouton / sous-onglet. Un bouton à deux états (oui / non, `state` ou libellé) porte un voyant
        vert (allumé) ou rouge (éteint) et un liseré de la même couleur."""
        rect = pygame.Rect(rect)
        if self._track_y is not None:
            self._track_y = max(self._track_y, rect.bottom)
        hover = rect.collidepoint(self.mouse_pos())
        state = self.switch_state(label) if state is None else state
        if rect.w > 4 and rect.h > 4:
            pygame.draw.rect(self.screen, (4, 4, 6), rect.move(0, 2), border_radius=6)  # ombre : le bouton se détache
            self.screen.blit(self._button_surface(rect.size, active, hover), rect.topleft)
        if state is not None and rect.w > 40 and rect.h > 12:
            color = (70, 205, 95) if state else (215, 70, 62)
            pygame.draw.rect(self.screen, color, rect, 1, border_radius=5)
            led = (rect.x + 11, rect.centery)
            pygame.draw.circle(self.screen, tuple(c // 3 for c in color), led, 6)
            pygame.draw.circle(self.screen, color, led, 4)
            pygame.draw.circle(self.screen, (255, 255, 255), (led[0] - 1, led[1] - 1), 1)
            self.text(
                self.fit(label, font, rect.w - 34),
                font,
                "text" if active or state else "light_gray",
                (rect.centerx + 8, rect.centery),
                anchor="center",
            )
        else:
            self.text(
                self.fit(label, font, rect.w - 12),
                font,
                "text" if active else "light_gray",
                rect.center,
                anchor="center",
            )
        self.click(rect, fn)

    def icon(self, kind, ident, rect, border=None, fallback=""):
        """Icône (objet, sort, haut fait) dans rect ; repère coloré tant qu'elle n'est pas disponible."""
        rect = pygame.Rect(rect)
        surf = self.icons.get(ident, rect.w - 4, kind) if ident else None
        pygame.draw.rect(self.screen, (9, 9, 12), rect, border_radius=4)
        if surf:
            self.screen.blit(surf, (rect.x + 2, rect.y + 2))
        elif fallback:
            self.text(fallback[:2].upper(), "small", border or C["gray"], rect.center, anchor="center")
        pygame.draw.rect(self.screen, border or C["frame"], rect, 2, border_radius=4)

    # ------------------------------------------------------------------ zones de découpe (clip)
    def clip_push(self, rect):
        rect = pygame.Rect(rect)
        if self._clip is not None:
            rect = rect.clip(self._clip)
        self._clip_stack.append(self._clip)
        self._clip = rect
        self.screen.set_clip(rect)

    def clip_pop(self):
        self._clip = self._clip_stack.pop() if self._clip_stack else None
        self.screen.set_clip(self._clip)

    # ------------------------------------------------------------------ défilement
    def scroll_begin(self, key, rect, content_h):
        """Ouvre une zone défilante ; retourne l'ordonnée où dessiner le contenu."""
        rect = pygame.Rect(rect)
        max_scroll = max(0, int(content_h - rect.h))
        offset = max(0, min(self.scroll.get(key, 0), max_scroll))
        self.scroll[key] = offset
        self._scroll_regions.append((rect, key, max_scroll))
        self.clip_push(rect)
        self._scrollbar = (rect, content_h, offset) if max_scroll else None
        return rect.y - offset

    def scroll_end(self):
        self.clip_pop()
        if self._scrollbar:
            rect, content_h, offset = self._scrollbar
            key = self._scroll_regions[-1][1]
            track = pygame.Rect(rect.right - 12, rect.y, 10, rect.h)
            thumb_h = max(30, int(rect.h * rect.h / content_h))
            thumb_y = rect.y + int((rect.h - thumb_h) * offset / max(1, content_h - rect.h))
            thumb = pygame.Rect(track.x, thumb_y, 10, thumb_h)
            hovered = thumb.collidepoint(self.mouse_pos()) or (self._drag and self._drag["key"] == key)
            pygame.draw.rect(self.screen, (30, 30, 36), track, border_radius=5)
            pygame.draw.rect(self.screen, C["gold"] if hovered else C["frame_hi"], thumb, border_radius=5)
            # zone d'accroche élargie : glisser la poignée, ou cliquer dans la piste pour y sauter
            self._scrollbars.append(
                {
                    "hit": pygame.Rect(rect.right - 18, rect.y, 18, rect.h),
                    "key": key,
                    "track": track,
                    "thumb": thumb,
                    "max": content_h - rect.h,
                }
            )
        self._scrollbar = None

    # ------------------------------------------------------------------ saisie
    def input_box(self, rect, key, placeholder, mask=False):
        rect = pygame.Rect(rect)
        if self._track_y is not None:
            self._track_y = max(self._track_y, rect.bottom)
        focused = self.focus == key
        pygame.draw.rect(self.screen, (10, 10, 14), rect, border_radius=4)
        pygame.draw.rect(self.screen, C["gold"] if focused else C["frame"], rect, 1, border_radius=4)
        value = self.inputs.get(key, "")
        (self._masked.add if mask else self._masked.discard)(key)
        shown = "•" * len(value) if mask else value
        start = 0
        if focused and self._focus_prev != key:  # le champ vient de recevoir la saisie (clic, pré-remplissage) :
            self._caret = (key, len(value))  # curseur à la fin
            self._focus_prev = key
        elif not focused and self._focus_prev == key:
            self._focus_prev = None
        if focused:
            # le texte défile pour que le curseur reste visible, même dans un champ plus court que le texte
            font, inner = self.fonts["small"], rect.w - 18

            def width(s):
                return font.size(self._glyphs(s))[0]

            caret = self._caret_pos(key)
            while start < caret and width(shown[start:caret]) > inner:
                start += 1
            end = len(shown)
            while end > caret and width(shown[start:end]) > inner:
                end -= 1
            visible = shown[start:end]
            mid = rect.y + rect.h // 2
            if self.select_all == key and visible:
                pygame.draw.rect(
                    self.screen,
                    (58, 78, 120),
                    (rect.x + 6, rect.y + 5, width(visible) + 4, rect.h - 10),
                    border_radius=3,
                )
            if visible:
                self.text(visible, "small", "text", (rect.x + 8, mid), anchor="midleft", raw=True)
            if (pygame.time.get_ticks() // 500) % 2 == 0:
                cx = rect.x + 8 + width(shown[start:caret])
                pygame.draw.line(self.screen, C["gold"], (cx, rect.y + 6), (cx, rect.bottom - 7), 1)
        elif value:
            self.text(
                self.fit(shown, "small", rect.w - 16, raw=True),
                "small",
                "text",
                (rect.x + 8, rect.y + rect.h // 2),
                anchor="midleft",
                raw=True,
            )
        else:
            self.text(placeholder, "small", "gray", (rect.x + 8, rect.y + rect.h // 2), anchor="midleft")
        self._input_rects[key] = (self.cur, rect.copy(), self._frame, start)
        self.click(rect, lambda k=key: self._focus_input(k, self.mouse_pos()[0]))
        return value.strip().lower()

    # ------------------------------------------------------------------ saisie : curseur, presse-papier, menu
    def _caret_pos(self, key):
        """Position du curseur dans le champ (à la fin du texte si le champ vient de recevoir la saisie)."""
        text = self.inputs.get(key, "")
        if self._caret[0] != key:
            self._caret = (key, len(text))
        return max(0, min(self._caret[1], len(text)))

    def _focus_input(self, key, mouse_x=None):
        """Donne la saisie au champ ; un clic place le curseur à l'endroit cliqué."""
        self.focus = key
        self.select_all = None
        text = self.inputs.get(key, "")
        index = len(text)
        entry = self._input_rects.get(key)
        if mouse_x is not None and entry:
            _win, rect, _frame, start = entry
            shown = "•" * len(text) if key in self._masked else text
            font = self.fonts["small"]
            index = start
            while index < len(shown):
                left = font.size(self._glyphs(shown[start:index]))[0]
                right = font.size(self._glyphs(shown[start : index + 1]))[0]
                if rect.x + 8 + (left + right) / 2 >= mouse_x:
                    break
                index += 1
        self._caret = (key, index)
        self._focus_prev = key

    def _input_limit(self, key):
        return 400 if key == "llm_msg" else 200

    def _set_input(self, key, text, caret):
        self.inputs[key] = text
        self._caret = (key, max(0, min(caret, len(text))))
        self.select_all = None
        self.scroll.clear()

    def edit_action(self, action, key=None):
        """Couper / Copier / Coller / Tout sélectionner sur un champ (raccourcis clavier et menu du clic droit)."""
        key = key or self.focus
        if not key:
            return
        self.focus = key
        text = self.inputs.get(key, "")
        caret = self._caret_pos(key)
        if action == "select_all":
            self.select_all = key if text else None
        elif action in ("copy", "cut"):
            if text and key not in self._masked:  # un champ masqué (clé API) n'est jamais copié
                clipboard.set_text(text)
                if action == "cut":
                    self._set_input(key, "", 0)
        elif action == "paste":
            pasted = "".join(
                ch if ch.isprintable() else " " for ch in clipboard.get_text().replace("\r\n", "\n")
            ).strip()
            if not pasted:
                return
            if self.select_all == key:
                text, caret = "", 0
            pasted = pasted[: max(0, self._input_limit(key) - len(text))]
            self._set_input(key, text[:caret] + pasted + text[caret:], caret + len(pasted))

    # ------------------------------------------------------------------ texte sélectionnable (fil de Hermes...)
    def selectable(self, key, rect, lines):
        """Déclare un texte sélectionnable à la souris : lines = [(texte, police, x, y, hauteur)] (toutes les lignes,
        même hors de la zone visible). Dessine le surlignage de la sélection en cours : à appeler avant le texte."""
        rect = pygame.Rect(rect)
        self._sel_regions[key] = (self.cur, rect, lines, self._frame)
        span = self._selection_span(key)
        if not span:
            return
        (la, ca), (lb, cb) = span
        self.clip_push(rect)
        for i in range(la, lb + 1):
            text, font, x, y, h = lines[i]
            start = ca if i == la else 0
            end = cb if i == lb else len(text)
            if end <= start and i != lb:
                end = start
            x0 = x + self.width(text[:start], font)
            x1 = x + self.width(text[:end], font) + (6 if i != lb else 0)
            if x1 > x0 and rect.y - h < y < rect.bottom:
                pygame.draw.rect(self.screen, (70, 96, 150), (x0, y, x1 - x0, h))
        self.clip_pop()

    def _selection_span(self, key):
        sel = self._selection
        if not sel or sel["key"] != key or sel["a"] == sel["b"]:
            return None
        return tuple(sorted((sel["a"], sel["b"])))

    def _sel_hit(self, pos, region_key=None):
        """(clé, (ligne, caractère)) sous la souris, ou None. Hors des lignes : la plus proche (glisser vers le bas)."""
        for key, (win, rect, lines, frame) in self._sel_regions.items():
            if win != self.cur or frame < self._frame - 1 or not lines:
                continue
            if region_key is None and not rect.collidepoint(pos):
                continue
            if region_key is not None and key != region_key:
                continue
            y = max(rect.y, min(pos[1], rect.bottom - 1))
            index = len(lines) - 1
            for i, (_t, _f, _x, ly, lh) in enumerate(lines):
                if y < ly + lh:
                    index = i
                    break
            text, font, x, _ly, _lh = lines[index]
            col = len(text)
            for c in range(len(text) + 1):
                if x + self.width(text[:c], font) > pos[0] + 3:
                    col = max(0, c - 1)
                    break
            return key, (index, col)
        return None

    def selected_text(self, key=None):
        sel = self._selection
        if not sel or (key and sel["key"] != key) or sel["key"] not in self._sel_regions:
            return ""
        lines = self._sel_regions[sel["key"]][2]
        span = self._selection_span(sel["key"])
        if not span:
            return ""
        (la, ca), (lb, cb) = span
        out = []
        for i in range(la, lb + 1):
            text = lines[i][0]
            out.append(text[(ca if i == la else 0) : (cb if i == lb else len(text))])
        return "\n".join(out).strip()

    def select_all_text(self, key):
        lines = self._sel_regions.get(key, (None, None, []))[2]
        if lines:
            self._selection = {"key": key, "a": (0, 0), "b": (len(lines) - 1, len(lines[-1][0]))}

    def copy_selection(self, key=None):
        """Copie la sélection (ou tout le texte de la zone si rien n'est sélectionné). True si quelque chose est
        copié."""
        text = self.selected_text(key)
        if not text and key in self._sel_regions:
            text = "\n".join(line[0] for line in self._sel_regions[key][2]).strip()
        if text:
            clipboard.set_text(text)
            self.notify("Texte copié", 2)
        return bool(text)

    _MENU_ITEMS = (("Couper", "cut"), ("Copier", "copy"), ("Coller", "paste"), ("Tout sélectionner", "select_all"))

    def _open_menu(self, pos):
        """Clic droit : ouvre le menu Couper / Copier / Coller sur le champ de saisie visé. True si un champ est
        visé."""
        for key, (win, rect, frame, _start) in self._input_rects.items():
            if win == self.cur and frame >= self._frame - 1 and rect.collidepoint(pos):
                if self.focus != key:
                    self._focus_input(key)
                w, h = 196, 8 + 28 * len(self._MENU_ITEMS)
                x = max(4, min(pos[0], self.W - w - 4))
                y = max(4, min(pos[1], self.H - h - 4))
                self._menu = {"win": self.cur, "key": key, "rect": pygame.Rect(x, y, w, h)}
                return True
        self._menu = None
        return False

    def _draw_menu(self):
        m = self._menu
        if not m or m["win"] != self.cur:
            return
        rect, key = m["rect"], m["key"]
        self.screen.set_clip(None)
        pygame.draw.rect(self.screen, (18, 18, 24), rect, border_radius=6)
        pygame.draw.rect(self.screen, C["gold"], rect, 1, border_radius=6)
        self.click(rect, lambda: None)  # un clic dans le menu ne traverse pas vers ce qui est dessous
        has_text = bool(self.inputs.get(key, ""))
        mouse = self.mouse_pos()
        for i, (label, action) in enumerate(self._MENU_ITEMS):
            item = pygame.Rect(rect.x + 4, rect.y + 4 + i * 28, rect.w - 8, 28)
            enabled = action == "paste" or (has_text and (action == "select_all" or key not in self._masked))
            if enabled and item.collidepoint(mouse):
                pygame.draw.rect(self.screen, (48, 48, 60), item, border_radius=4)
            self.text(label, "small", "text" if enabled else "gray", (item.x + 10, item.centery), anchor="midleft")
            if enabled:
                self.click(item, lambda a=action, k=key: self.edit_action(a, k))

    # ------------------------------------------------------------------ graphique
    def chart(self, rect, points, color, fmt, title):
        """Courbe simple. points = [(timestamp, valeur)] triés par temps."""
        import time as _time

        x, y, w, h = rect
        points = sorted(points)  # par date croissante
        self.frame(rect, title)
        plot = pygame.Rect(x + 70, y + 46, w - 90, h - 82)
        if len(points) < 2:
            self.text("Pas encore assez de données (au moins 2 points)", "small", "gray", plot.center, anchor="center")
            return
        t0, t1 = points[0][0], points[-1][0]
        values = [p[1] for p in points]
        vmin, vmax = min(values), max(values)
        if vmax == vmin:
            vmin, vmax = vmin - 1, vmax + 1
        pad = (vmax - vmin) * 0.1
        vmin, vmax = vmin - pad, vmax + pad
        for i in range(5):
            gy = plot.y + int(plot.h * i / 4)
            pygame.draw.line(self.screen, (34, 34, 40), (plot.x, gy), (plot.right, gy), 1)
            value = vmax - (vmax - vmin) * i / 4
            self.text(fmt(value), "tiny", "gray", (plot.x - 8, gy), anchor="midright")
        coords = []
        for t, v in points:
            px = plot.x + int(plot.w * (t - t0) / max(1, t1 - t0))
            py = plot.bottom - int(plot.h * (v - vmin) / (vmax - vmin))
            coords.append((px, py))
        pygame.draw.lines(self.screen, color, False, coords, 2)
        for c in coords[-60:]:
            pygame.draw.circle(self.screen, color, c, 3)
        self.text(_time.strftime("%d/%m %H:%M", _time.localtime(t0)), "tiny", "gray", (plot.x, plot.bottom + 8))
        self.text(
            _time.strftime("%d/%m %H:%M", _time.localtime(t1)),
            "tiny",
            "gray",
            (plot.right, plot.bottom + 8),
            anchor="topright",
        )
        last_t, last_v = points[-1]
        self.text(fmt(last_v), "small", color, (plot.right, y + 14), anchor="topright")

    # ================================================================== pièces jointes, notifications, micro
    def draw_attachments(self, x, y, width, measure_only=False):
        """Rangée de miniatures des captures jointes (avec bouton de retrait). Retourne la hauteur utilisée (0 si
        aucune)."""
        vision = self.vision
        if not vision or not vision.attachments:
            return 0
        if measure_only:
            return 62
        px = x
        for i, att in enumerate(list(vision.attachments)):
            thumb = att.thumb_surface((96, 54))
            rect = pygame.Rect(px, y, thumb.get_width(), thumb.get_height())
            self.screen.blit(thumb, rect)
            pygame.draw.rect(self.screen, C["gold"], rect, 1)
            close = pygame.Rect(rect.right - 16, rect.y, 16, 16)
            pygame.draw.rect(self.screen, (20, 20, 24), close)
            pygame.draw.line(
                self.screen, C["light_gray"], (close.x + 4, close.y + 4), (close.right - 4, close.bottom - 4), 1
            )
            pygame.draw.line(
                self.screen, C["light_gray"], (close.x + 4, close.bottom - 4), (close.right - 4, close.y + 4), 1
            )
            self.click(close, lambda n=i: vision.remove(n))
            px += rect.w + 8
            if px > x + width - 130:
                break
        self.text(f"{len(vision.attachments)} image(s) jointe(s)", "tiny", "gray", (px + 4, y + 20))
        return 62

    def _draw_toasts(self):
        """Notification : nouvelle image détectée dans le presse-papier (Win + Maj + S)."""
        vision = self.vision
        toast = vision.active_toast() if vision else None
        if toast is None:
            return
        rect = pygame.Rect(self.W - 410, 64 if self.mode == "app" else 52, 390, 118)
        self.frame(rect)
        self.text("Capture détectée dans le presse-papier", "small", "gold", (rect.x + 14, rect.y + 10))
        thumb = toast.thumb_surface((128, 72))
        self.screen.blit(thumb, (rect.x + 14, rect.y + 34))
        pygame.draw.rect(
            self.screen, C["frame_hi"], (rect.x + 14, rect.y + 34, thumb.get_width(), thumb.get_height()), 1
        )
        self.text("La joindre à votre prochaine question ?", "tiny", "light_gray", (rect.x + 156, rect.y + 38))

        def accept():
            vision.accept_toast()
            self.notify("Capture jointe à votre prochaine question")
            if "after_attach" in self.actions:
                self.actions["after_attach"]()

        self.pill((rect.x + 156, rect.y + 62, 100, 30), "Joindre", True, accept, font="tiny")
        self.pill((rect.x + 264, rect.y + 62, 100, 30), "Ignorer", False, vision.dismiss_toast, font="tiny")

    def header_chip(self, x, text, color, align="left", max_w=None):
        """Mini bulle de l'en-tête (version, personnage, synchro) : fond sombre, liseré et voyant de la couleur."""
        color = C.get(color, color) if isinstance(color, str) else color
        max_w = max_w or self.W
        width = min(max_w, self.width(text, "tiny") + 40)
        left = x - width if align == "right" else x
        rect = pygame.Rect(left, self.HEADER_ROW2, width, 28)
        pygame.draw.rect(self.screen, (16, 16, 20), rect, border_radius=14)
        pygame.draw.rect(self.screen, color, rect, 1, border_radius=14)
        pygame.draw.circle(self.screen, color, (rect.x + 14, rect.centery), 4)
        shown = self.fit(text, "tiny", width - 34)
        self.text(shown, "tiny", "text", (rect.x + 24, rect.centery), anchor="midleft")
        if shown != self._glyphs(i18n.tr(text)):
            self.tip(rect, {"rows": [(text, C["light_gray"], "")]})
        return rect

    def _draw_voice_chip(self):
        """État du micro (écoute, transcription, lecture) avec niveau sonore."""
        voice = self.voice
        if not voice or (voice.status == "off" and not voice.error):
            return
        status = voice.status
        text = "Micro indisponible — détails : Paramètres > Voix" if status == "error" else voice.STATUS_LABELS[status]
        if status == "idle":
            key = self.settings.get("voice.ptt_key", "F8") if self.settings else "F8"
            text += f" · maintenir {key}" if voice.mode == "ptt" else " · activation vocale"
        unusable = status == "idle" and not voice.transcriber.is_configured()
        if unusable:  # le micro entend, mais personne ne transcrit : on le dit au lieu d'échouer
            text += " · reconnaissance non configurée (Paramètres > Voix)"
        color = {"listening": C["red"], "transcribing": C["orange"], "speaking": C["blue"], "error": C["red"]}.get(
            status, C["green"]
        )
        if unusable:
            color = C["orange"]
        width = max(210, min(self.W - 40, self.width(text, "tiny") + 90))
        rect = (
            pygame.Rect(getattr(self, "_row2_left", 24), self.HEADER_ROW2, width, 28)
            if self.mode == "app"
            else pygame.Rect(20, self.H - 44, width, 28)
        )
        pygame.draw.rect(self.screen, (16, 16, 20), rect, border_radius=14)
        pygame.draw.rect(self.screen, color, rect, 1, border_radius=14)
        pygame.draw.circle(self.screen, color, (rect.x + 14, rect.centery), 5)
        self.text(self.fit(text, "tiny", width - 90), "tiny", "text", (rect.x + 26, rect.centery), anchor="midleft")
        meter = pygame.Rect(rect.right - 54, rect.centery - 4, 44, 8)
        pygame.draw.rect(self.screen, (40, 40, 46), meter, border_radius=3)
        pygame.draw.rect(
            self.screen, color, (meter.x, meter.y, int(meter.w * min(1.0, voice.level * 2)), meter.h), border_radius=3
        )
        return rect if self.mode == "app" else None

    # ================================================================== fenêtres : application + overlay
    OVERLAY_TITLE = "WoW Assistant - overlay"
    _CTX_KEYS = (
        "screen",
        "W",
        "H",
        "_buttons",
        "_tips",
        "_scroll_regions",
        "_scrollbars",
        "_clip_stack",
        "_clip",
        "_drag",
    )

    @property
    def mode(self):
        """Fenêtre en cours de traitement : "app" (onglets) ou "overlay" (widgets transparents)."""
        return self.cur

    @property
    def modal(self):
        return self._modals.get(self.cur)

    @modal.setter
    def modal(self, value):
        if value is None:
            self._modals.pop(self.cur, None)
        else:
            self._modals[self.cur] = value

    def any_modal(self, kind):
        """(fenêtre, modale) de la première modale du type demandé, ou (None, None)."""
        for name in ("app", "overlay"):
            m = self._modals.get(name)
            if m and m["type"] == kind:
                return name, m
        return None, None

    def use(self, name):
        """Bascule le contexte de dessin/événements sur la fenêtre « app » ou « overlay »."""
        if name == self.cur:
            return
        if name == "overlay" and not self._ctx_store.get("overlay"):
            return
        self._ctx_store[self.cur] = {k: getattr(self, k) for k in self._CTX_KEYS}
        self.cur = name
        for k, v in self._ctx_store[name].items():
            setattr(self, k, v)

    def mouse_pos(self):
        """Position de la souris dans la fenêtre courante (hors de la fenêtre : très loin)."""
        if self.cur == "overlay":
            return self._ov_mouse or (-9999, -9999)
        if self.overlay_win is not None:  # deux fenêtres : seule la position vue par la nôtre
            return self._app_mouse or (-9999, -9999)  # (sinon une infobulle de l'overlay s'affiche ici)
        if self._ov_mouse is None or pygame.mouse.get_focused():
            return pygame.mouse.get_pos()
        return (-9999, -9999)

    def open_overlay(self, size, pos, opacity=100):
        """Ouvre l'overlay dans une 2e fenêtre : la fenêtre principale reste telle quelle, sur son écran."""
        size = (max(200, int(size[0])), max(150, int(size[1])))
        pos = (int(pos[0]), int(pos[1]))
        self.use("app")
        try:
            from pygame._sdl2.video import Renderer, Window

            if self.overlay_win is None:
                win = Window(self.OVERLAY_TITLE, size=size, position=pos, borderless=True)
                try:
                    ren = Renderer(win, accelerated=0)  # rendu logiciel : compatible avec la transparence Windows
                except Exception:
                    ren = Renderer(win)
                self.overlay_win, self.overlay_ren = win, ren
            else:
                self.overlay_win.size = size
                self.overlay_win.position = pos
            self.overlay_win.show()
        except Exception as e:
            self.overlay_error = f"Overlay impossible : {e}"
            self.overlay_on = False
            return False
        surface = pygame.Surface(size).convert()
        surface.fill(overlay_win.COLOR_KEY)
        self._ctx_store["overlay"] = {
            "screen": surface,
            "W": size[0],
            "H": size[1],
            "_buttons": [],
            "_tips": [],
            "_scroll_regions": [],
            "_scrollbars": [],
            "_clip_stack": [],
            "_clip": None,
            "_drag": None,
        }
        self.overlay_hwnd = overlay_win.find_window(self.OVERLAY_TITLE)
        self.overlay_active = overlay_win.apply_overlay_style(self.overlay_hwnd, opacity)
        self.overlay_on = self.overlay_visible = True
        self.overlay_error = ""
        if self.manager:
            self.manager.set_screen_size(size)
        return True

    def close_overlay(self):
        self.use("app")
        self._modals.pop("overlay", None)
        self.overlay_on = False
        if self.overlay_win is not None:
            try:
                self.overlay_win.hide()
            except Exception:
                pass

    def set_overlay_visible(self, visible):
        self.overlay_visible = bool(visible)
        if self.overlay_win is not None and self.overlay_on:
            try:
                (self.overlay_win.show if visible else self.overlay_win.hide)()
                if visible:
                    overlay_win.set_topmost(self.overlay_hwnd, True)
            except Exception:
                pass

    def set_overlay_opacity(self, opacity):
        if self.overlay_on:
            overlay_win.apply_overlay_style(getattr(self, "overlay_hwnd", None), opacity)

    def move_overlay(self, pos):
        """Déplace la fenêtre overlay (suit la fenêtre de WoW)."""
        try:
            self.overlay_win.position = (int(pos[0]), int(pos[1]))
        except Exception:
            pass

    def app_sdl_window(self, renew=False):
        """L'objet `Window` de la fenêtre principale, **gardé** tant que l'appli vit.

        pygame 2.6 range l'adresse de cet objet dans la fenêtre SDL et la donne à chaque événement de fenêtre
        (`event.window`). Un objet temporaire (`Window.from_display_module().position = …`) est libéré aussitôt :
        les événements suivants pointent alors vers une mémoire réutilisée, les compteurs de références de Python
        sont faussés et l'appli finit par planter au hasard dans python311.dll (constaté du 23 au 28/11).
        `renew` : après un `set_mode`, le nouvel objet est créé avant que l'ancien ne soit libéré."""
        if renew or getattr(self, "_app_window", None) is None:
            from pygame._sdl2.video import Window

            self._app_window = Window.from_display_module()
        return self._app_window

    def raise_app(self):
        """Remet la fenêtre principale au premier plan."""
        try:
            win = self.app_sdl_window()
            win.restore()
            win.focus()
        except Exception:
            pass

    def app_window_position(self):
        try:
            return tuple(self.app_sdl_window().position)
        except Exception:
            return None

    def move_app(self, pos):
        try:
            self.app_sdl_window().position = (int(pos[0]), int(pos[1]))
        except Exception:
            pass

    def set_mode(self, mode, size=None, pos=None, opacity=100):
        """Compatibilité : "overlay" ouvre l'overlay (2e fenêtre), "app" le ferme."""
        if mode == "overlay":
            size = size or pygame.display.get_desktop_sizes()[0]
            return self.open_overlay(size, pos or (0, 0), opacity)
        self.close_overlay()
        return True

    def draw_overlay(self, ctx):
        """Dessine uniquement les widgets sur fond transparent (couleur-clé) dans la fenêtre overlay."""
        if not self.overlay_on or not self._ctx_store.get("overlay"):
            return
        self.use("overlay")
        try:
            self.ctx = ctx
            self._overlay_3d = None  # zone de la vue 3D du widget Équipement (posée au dessin)
            self._engine_rect_ov = None
            self.screen.set_clip(None)
            self.screen.fill(overlay_win.COLOR_KEY)
            self._buttons, self._tips, self._scroll_regions, self._scrollbars = [], [], [], []
            self._clip_stack, self._clip = [], None
            mouse = self.mouse_pos()
            if self.manager:
                self.manager.draw(self, ctx)
            self._draw_toasts()
            self._draw_voice_chip()
            if self.modal:
                self._buttons, self._tips, self._scroll_regions, self._scrollbars = [], [], [], []
                self._draw_modal()
            self._draw_menu()
            for rect, tip in reversed(self._tips):
                if rect.collidepoint(mouse) and not self._menu:
                    self._draw_tip(tip() if callable(tip) else tip, mouse)
                    break
            self._present_overlay()
        finally:
            self.use("app")

    def _present_overlay(self):
        if not (self.overlay_visible and self.overlay_ren):
            return
        try:
            from pygame._sdl2.video import Texture

            texture = Texture.from_surface(self.overlay_ren, self.screen)
            self.overlay_ren.clear()
            texture.draw()
            self.overlay_ren.present()
        except Exception as e:
            self.overlay_error = f"Affichage de l'overlay : {e}"

    # ================================================================== image complète
    def draw(self, ctx):
        self.ctx = ctx
        self._frame += 1
        self.screen.blit(self.background, (0, 0))
        self._buttons, self._tips, self._scroll_regions = [], [], []
        self._clip = None
        self._view3d = self._embed = None
        self._engine_rect = None
        mouse = self.mouse_pos()

        # logo et titre sur la hauteur des deux lignes, à gauche ; boutons en haut à droite
        self._brand_right = self._draw_brand((24, (self.HEADER_LINE - self.BRAND_LOGO) // 2 + 7))
        # 2e ligne, à droite du titre : version suivie, micro, état de la synchro
        row2 = self._brand_right + 28
        row2 = self.header_chip(row2, features.label() or "Retail", C["gold"]).right + 10
        c = getattr(ctx, "character", None)
        if c is not None and getattr(c, "name", ""):
            who = f"{c.name}  ·  niveau {c.level}" if getattr(c, "level", 0) else c.name
            row2 = self.header_chip(row2, who, getattr(c, "class_color", C["light_gray"])).right + 10
        self._row2_left = row2
        pygame.draw.line(self.screen, C["header_border"], (24, self.HEADER_LINE), (self.W - 24, self.HEADER_LINE), 1)

        self._scrollbars = []
        rect = pygame.Rect(20, self.TOP, self.W - 40, self.BOTTOM - self.TOP)
        if self.active_tab == 0:
            self._draw_dashboard(ctx)
        else:
            tabs.DRAWERS[self.active_tab](self, ctx, rect)
        self._draw_tab_bar(ctx)
        self._draw_toasts()
        chip = self._draw_voice_chip()
        self._draw_status_row(ctx, chip.right + 16 if chip else self._row2_left)
        self._sync_view3d()

        if self.modal:
            self._buttons, self._tips, self._scroll_regions, self._scrollbars = [], [], [], []
            self._draw_modal()
        self._draw_menu()
        for rect, tip in reversed(self._tips):
            if rect.collidepoint(mouse) and not self._menu:
                self._draw_tip(tip() if callable(tip) else tip, mouse)
                break

    # ------------------------------------------------------------------ barre d'onglets + état
    @staticmethod
    def tab_widths(wanted, min_w, available):
        """Largeurs des onglets : celles voulues si elles tiennent ; sinon on rogne d'abord les plus larges (les
        libellés courts restent entiers), jamais sous 36 px. La barre ne dépasse pas `available`."""
        widths = [max(min_w, w) for w in wanted]
        while sum(widths) > available and max(widths) > 36:
            widths[widths.index(max(widths))] -= 1
        return widths

    def title_fit(self, text, font, max_width):
        """Comme `fit`, dans la police des titres (le texte rendu est déjà traduit : à afficher avec raw=True)."""
        f = self.title_font(font)
        text = self._glyphs(i18n.tr(text))
        if f.size(text)[0] <= max_width:
            return text
        while text and f.size(text + self.ellipsis)[0] > max_width:
            text = text[:-1]
        return text + self.ellipsis

    def _button_surface(self, size, active, hover):
        """Bouton : dégradé sombre, liseré bronze (or s'il est actif), reflet en haut."""
        cache = self._cache.setdefault("buttons", {})
        key = (size, active, hover)
        if key not in cache:
            if len(cache) > 400:
                cache.clear()
            w, h = size
            top, bottom = (
                ((84, 70, 40), (40, 34, 24))
                if active
                else (((62, 58, 54), (30, 29, 32)) if hover else ((50, 47, 46), (25, 24, 28)))
            )
            surf = self._rounded_gradient((w, h), top, bottom, 5)
            lo, hi = self.BRONZE if active or hover else ((150, 128, 88), (76, 66, 50))
            border = self._rounded_gradient((w, h), lo, hi, 5)
            inner = pygame.Surface((w, h), pygame.SRCALPHA)
            thick = 2 if active else 1
            pygame.draw.rect(inner, (255, 255, 255, 255), (thick, thick, w - 2 * thick, h - 2 * thick), border_radius=4)
            border.blit(inner, (0, 0), special_flags=pygame.BLEND_RGBA_SUB)
            surf.blit(border, (0, 0))
            self._shine(surf, (255, 236, 180, 44 if active or hover else 30), (5, thick), (w - 6, thick))
            cache[key] = surf
        return cache[key]

    def red_button_surface(self, size, hover):
        """Petit bouton rouge (réduire, fermer) : dégradé rouge, liseré clair, plus vif au survol."""
        cache = self._cache.setdefault("red_buttons", {})
        if (size, hover) not in cache:
            w, h = size
            top, bottom = ((214, 64, 52), (140, 28, 24)) if hover else ((168, 44, 38), (100, 20, 18))
            surf = self._rounded_gradient((w, h), top, bottom, 4)
            border = self._rounded_gradient((w, h), (236, 140, 120), (120, 36, 30), 4)
            inner = pygame.Surface((w, h), pygame.SRCALPHA)
            pygame.draw.rect(inner, (255, 255, 255, 255), (1, 1, w - 2, h - 2), border_radius=3)
            border.blit(inner, (0, 0), special_flags=pygame.BLEND_RGBA_SUB)
            surf.blit(border, (0, 0))
            cache[(size, hover)] = surf
        return cache[(size, hover)]

    def _tab_surface(self, size, active, hover):
        """Onglet du bas : dégradé, liseré bronze (doré et plus épais pour l'onglet actif), reflet, coins arrondis
        en bas ; l'onglet actif porte un filet d'or qui le relie au contenu."""
        cache = self._cache.setdefault("tabs", {})
        key = (size, active, hover)
        if key not in cache:
            w, h = size
            top, bottom = (
                ((70, 58, 32), (30, 27, 22))
                if active
                else (((40, 38, 36), (20, 20, 23)) if hover else ((30, 29, 32), (16, 16, 19)))
            )
            surf = pygame.Surface((w, h), pygame.SRCALPHA)
            fill = self._rounded_gradient((w, h + 8), top, bottom, 7)
            surf.blit(fill, (0, -8))  # coins arrondis seulement en bas
            lo, hi = self.BRONZE if active else ((110, 96, 70), (58, 52, 42))
            border = self._rounded_gradient((w, h + 8), lo, hi, 7)
            inner = pygame.Surface((w, h + 8), pygame.SRCALPHA)
            thick = 2 if active else 1
            pygame.draw.rect(
                inner, (255, 255, 255, 255), (thick, thick, w - 2 * thick, h + 8 - 2 * thick), border_radius=6
            )
            border.blit(inner, (0, 0), special_flags=pygame.BLEND_RGBA_SUB)
            surf.blit(border, (0, -8))
            if active:
                pygame.draw.line(surf, self.ORNAMENT, (4, 0), (w - 5, 0), 2)
                self._shine(surf, (255, 236, 180, 60), (6, 3), (w - 7, 3))
            cache[key] = surf
        return cache[key]

    def visible_tabs(self):
        """Onglets affichés, dans l'ordre choisi : ceux qui n'existent pas dans la version du jeu suivie (hauts
        faits, collections sur Classic Era / TBC) sont cachés."""
        return [i for i in self.tab_order if features.tab_available(self.TABS[i])]

    def _draw_tab_bar(self, ctx):
        x, y = 24, self.BOTTOM + 8
        shown = self.visible_tabs()
        if self.active_tab not in shown and shown:
            self._switch_tab(shown[0])
        titles = {i: features.tab_title(self.TABS[i]) for i in shown}
        # les onglets tiennent sur la largeur : marges réduites, puis police plus petite si besoin
        available = self.W - 48 - 5 * (len(shown) - 1)
        font, pad, min_w = "small", 26, 92
        for font, pad, min_w in (
            ("small", 26, 92),
            ("small", 16, 70),
            ("small", 10, 56),
            ("tiny", 10, 48),
            ("mini", 8, 40),
        ):
            if sum(max(min_w, self.title_width(titles[i], font) + pad) for i in shown) <= available:
                break
        widths = dict(
            zip(
                shown,
                self.tab_widths([self.title_width(titles[i], font) + pad for i in shown], min_w, available),
                strict=False,
            )
        )
        self._tab_rects = []
        for index in shown:
            name = titles[index]
            width = widths[index]
            name = self.title_fit(name, font, width - 8)
            active = index == self.active_tab
            hover = not active and pygame.Rect(x, y, width, 34).collidepoint(self.mouse_pos())
            rect = pygame.Rect(x, y - (4 if active else 0), width, 38 if active else 34)
            self.screen.blit(self._tab_surface(rect.size, active, hover), rect.topleft)
            if active:
                self.title(name, font, rect.center, anchor="center", raw=True)
            else:
                self.title(name, font, rect.center, anchor="center", color="light_gray" if hover else "gray", raw=True)
            self.click(rect, lambda i=index: self._switch_tab(i))
            self.tip(rect, {"rows": [("Ctrl + glisser : déplacer l'onglet", C["light_gray"], "")]})
            self._tab_rects.append((rect, index))
            x += width + 5
        if self._tab_drag:
            marker = self.tab_drop_marker()
            if marker is not None:
                pygame.draw.rect(self.screen, C["gold"], (marker - 2, y - 6, 4, 42), border_radius=2)

        # en-tête : boutons Overlay / Actualiser / Paramètres sur tous les onglets (1re ligne)
        self._draw_header_buttons()

    def _draw_status_row(self, ctx, left):
        """2e ligne de l'en-tête : état de la synchro (et message d'actualisation) aligné à droite, après le micro."""
        right_edge = self.W - 24
        room = right_edge - left
        if room < 60:
            return
        lines = list(getattr(ctx, "status_lines", None) or [])
        note, until = self.refresh_note
        if note and time.time() < until:
            lines.append(note)
        if not lines:
            return
        line = note if note and note in lines else lines[0]  # une bulle : l'état de la synchro (ou l'actualisation)
        color = C["green"] if line == note else (C["orange"] if len(lines) > 1 and line != lines[0] else C["gray"])
        rect = self.header_chip(right_edge, line, color, align="right", max_w=room)
        if len(lines) > 1:  # le reste au survol de la bulle
            self.tip(rect, {"rows": [(text, C["light_gray"], "") for text in lines]})

    def _draw_header_buttons(self):
        """Overlay + Actualiser + Paramètres généraux, en haut à droite de chaque onglet. Retourne le bord gauche
        utilisé."""
        settings_rect = pygame.Rect(self.W - 24 - 210, 10, 210, 34)
        refresh_rect = pygame.Rect(settings_rect.x - 8 - 130, 10, 130, 34)
        overlay_rect = pygame.Rect(refresh_rect.x - 8 - 150, 10, 150, 34)
        self.pill(settings_rect, "Paramètres généraux", False, self.open_settings, font="small")
        self.pill(refresh_rect, "Actualiser", False, lambda: setattr(self, "refresh_requested", True), font="small")
        on = bool(self.overlay_on)
        self.pill(
            overlay_rect,
            "Overlay On" if on else "Overlay Off",
            on,
            lambda: self.actions["to_overlay"]() if "to_overlay" in self.actions else None,
            font="small",
        )
        self.tip(
            refresh_rect,
            {
                "rows": [
                    ("Relit le fichier de l'addon tout de suite.", C["light_gray"], ""),
                    ("WoW n'écrit ses données qu'au /reload ou /ha save.", C["gray"], ""),
                ]
            },
        )
        self.tip(
            overlay_rect,
            {
                "rows": [
                    ("Fenêtre transparente au premier plan avec des widgets déplaçables.", C["light_gray"], ""),
                    ("Raccourcis globaux (Windows) : voir Paramètres généraux > Interface.", C["gray"], ""),
                ]
            },
        )
        if "characters" not in self.actions:
            return overlay_rect.x - 16
        chars_rect = pygame.Rect(overlay_rect.x - 8 - 130, 10, 130, 34)
        self.pill(chars_rect, "Personnages", False, self.open_characters, font="small")
        self.tip(
            chars_rect,
            {
                "rows": [
                    ("Recharger un personnage déjà vu, même jeu fermé.", C["light_gray"], ""),
                    ("Toutes les versions du jeu installées.", C["gray"], ""),
                ]
            },
        )
        return chars_rect.x - 16

    # ------------------------------------------------------------------ personnages déjà vus
    def open_characters(self):
        try:
            entries = self.actions["characters"]()
        except Exception as e:  # noqa: BLE001 - jamais bloquant
            self.notify(f"Personnages illisibles : {e}", 5)
            return
        self.scroll.pop("characters", None)
        self.modal = {"type": "characters", "entries": entries, "current": self.actions["character_key"]()}

    def _draw_characters(self, m):
        from character import CLASS_COLORS
        from snapcache import version_label

        w, h = 760, 560
        rect = pygame.Rect((self.W - w) // 2, (self.H - h) // 2, w, h)
        self.frame(rect, "Personnages")
        x, y = rect.x + 24, rect.y + 48
        self.text("Cliquez sur un personnage pour l'afficher, même si le jeu est fermé.", "small", "light_gray", (x, y))
        self.text("Actualiser (ou une sauvegarde du jeu) revient au personnage joué.", "tiny", "gray", (x, y + 24))
        area = pygame.Rect(x, y + 56, w - 48, h - 180)
        entries = m["entries"]
        if not entries:
            self.text(
                "Aucun personnage mémorisé pour l'instant : jouez-en un avec l'addon (/ha save).",
                "small",
                "gray",
                area.center,
                anchor="center",
            )
        else:
            row_h = 52
            top = self.scroll_begin("characters", area, len(entries) * row_h)
            for i, e in enumerate(entries):
                ry = top + i * row_h
                if ry + row_h < area.y or ry > area.bottom:
                    continue
                row = pygame.Rect(area.x, ry, area.w - 14, row_h - 6)
                current = e["key"] == m.get("current")
                hover = row.collidepoint(pygame.mouse.get_pos())
                if current or hover:
                    pygame.draw.rect(self.screen, C["row_hover"], row, border_radius=5)
                if current:
                    pygame.draw.rect(self.screen, C["gold"], row, 1, border_radius=5)
                color = CLASS_COLORS.get(str(e.get("classFile") or "").upper(), C["text"])
                self.text(self.fit(e["name"] or "?", "medium", 250), "medium", color, (row.x + 12, row.y + 4))
                realm = f"  ·  {e['realm']}" if e.get("realm") else ""
                detail = f"Niveau {e['level']}  ·  {e.get('spec') or ''} {e.get('class') or ''}".replace("  ", " ")
                self.text(self.fit(detail.strip() + realm, "tiny", 420), "tiny", "light_gray", (row.x + 12, row.y + 28))
                self.text(
                    version_label(e.get("version")) or "—",
                    "small",
                    "gold",
                    (row.right - 12, row.y + 4),
                    anchor="topright",
                )
                day = time.strftime("%d/%m/%Y %H:%M", time.localtime(e["when"])) if e.get("when") else ""
                self.text(day, "tiny", "gray", (row.right - 12, row.y + 28), anchor="topright")
                self.click(row.clip(area), lambda k=e["key"]: self._pick_character(k))
            self.scroll_end()
        self.pill((rect.right - 24 - 140, rect.bottom - 58, 140, 38), "Fermer", False, self.close_modal)

    def _pick_character(self, key):
        self.close_modal()
        self.actions["load_character"](key)

    def _draw_raidbots_buttons(self, rect):
        """Cadre d'équipement : « Profil Raidbots » / « Résultat Raidbots » (simc.py). Absent sur Forever."""
        if not features.has("raidbots"):
            return
        x, y, w, h = rect
        half = (w - 6) // 2
        simc_rect, paste_rect = pygame.Rect(x, y, half, h), pygame.Rect(x + half + 6, y, w - half - 6, h)
        self.pill(simc_rect, "Profil Raidbots", False, self.copy_simc_profile, font="tiny")
        self.pill(paste_rect, "Résultat Raidbots", False, self.paste_raidbots_result, font="tiny")
        self.tip(
            simc_rect,
            {
                "rows": [
                    ("Copie votre profil SimulationCraft (équipement porté, talents)", C["light_gray"], ""),
                    ("et ouvre raidbots.com : collez-le dans Droptimizer ou Top Gear.", C["gray"], ""),
                ]
            },
        )
        self.tip(
            paste_rect,
            {
                "rows": [
                    ("Sur le rapport Raidbots : Ctrl+A, Ctrl+C, puis cliquez ici :", C["light_gray"], ""),
                    ("gardé dans les connaissances du coach et analysé par Hermes.", C["gray"], ""),
                ]
            },
        )

    def copy_simc_profile(self):
        import clipboard
        import simc

        region = (self.settings.get("bnet.region") if self.settings else "") or "eu"
        text = simc.profile(getattr(self, "last_snapshot", None) or {}, region=region)
        if not text:
            self.notify("Pas encore de données du personnage (/reload en jeu).")
            return
        try:
            clipboard.set_text(text)
        except Exception as e:  # noqa: BLE001
            self.notify(f"Copie impossible : {e}")
            return
        self.notify("Profil SimulationCraft copié : collez-le sur raidbots.com (Droptimizer, Top Gear).", 8)
        self._open_url(simc.RAIDBOTS_URL)

    def paste_raidbots_result(self):
        import clipboard
        import simc

        try:
            text = clipboard.get_text() or ""
        except Exception:  # noqa: BLE001
            text = ""
        if not simc.looks_like_result(text):
            self.notify("Copiez d'abord la page du rapport Raidbots (Ctrl+A puis Ctrl+C dans le navigateur).", 8)
            return
        text = text.strip()[:6000]
        link = simc.report_link(text)
        kb = getattr(self, "knowledge", None)
        if kb is not None:
            when = time.strftime("%d/%m/%Y")
            kb.add(
                "équipement", f"Simulation Raidbots du {when}", text[:1100], source=link or "joueur", status="joueur"
            )
        chat = getattr(self, "chat", None)
        if chat is not None and chat.uses_hermes() and "Hermes" in self.TABS:
            import chatview

            if chatview.send_from(self, chat, "hermes_msg", simc.RESULT_PROMPT + text):
                self._switch_tab(self.TABS.index("Hermes"))
                return
        self.ask_assistant("Simulation Raidbots", simc.RESULT_PROMPT + text)

    def set_language(self, code):
        """Français ou anglais : appliqué tout de suite, gardé dans settings.json."""
        i18n.load(code)
        if self.settings is not None:
            self.settings.set("ui.language", code)
            self.settings.save()
        self.notify("Langue : français." if code == "fr" else "Language: English.")

    def notify(self, text, seconds=5):
        self.refresh_note = (text, time.time() + seconds)

    def _switch_tab(self, index):
        self.active_tab = index
        self.focus = None

    # ------------------------------------------------------------------ en-tête aux couleurs d'AetherTwin
    BRAND_ACCENT = ((46, 196, 214), (143, 227, 238), (242, 165, 65))  # cyan → clair → ambre, comme le Hub
    BRAND_MUTED = (143, 154, 171)

    @staticmethod
    def _brand_font(files, size, bold=False):
        """Police Segoe UI de Windows (légère, grasse…) ; sinon la police système."""
        folder = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
        for name in files:
            path = os.path.join(folder, name)
            if os.path.isfile(path):
                try:
                    return pygame.font.Font(path, size)
                except (pygame.error, OSError):
                    pass
        return pygame.font.SysFont("segoeui,arial,dejavusans", size, bold=bold)

    def _brand_surfaces(self):
        """Logo, « WoW Assistant - », « Aether » (léger), « Twin » (gras, dégradé) : préparés une fois."""
        cached = self._cache.get("brand")
        if cached:
            return cached
        logo = None
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "core", "web", "logo-256.png")
        if os.path.isfile(path):
            try:
                logo = pygame.transform.smoothscale(
                    pygame.image.load(path).convert_alpha(), (self.BRAND_LOGO, self.BRAND_LOGO)
                )
            except pygame.error:
                logo = None
        light = self._brand_font(("segoeuil.ttf", "segoeuisl.ttf", "segoeui.ttf"), 40)
        bold = self._brand_font(("segoeuib.ttf", "seguisb.ttf"), 40, bold=True)
        serif = self._brand_font(("palab.ttf", "constanb.ttf", "georgiab.ttf", "cambriab.ttf"), 48, bold=True)
        accent = list(zip((0.0, 0.55, 1.0), self.BRAND_ACCENT, strict=False))
        space = light.render(" ", True, (0, 0, 0)).get_width()
        parts = [  # (surface, ascent, espace après) : alignées sur une même ligne de base
            (*self._metal_text(serif, "WoW"), space),
            (self._gradient_text(bold, "Assistant", accent), bold.get_ascent(), 0),
            (light.render(" - ", True, self.BRAND_MUTED), light.get_ascent(), 0),
            (light.render("Aether", True, (232, 237, 243)), light.get_ascent(), 0),
            (self._gradient_text(bold, "Twin", accent), bold.get_ascent(), 0),
        ]
        cached = {"logo": logo, "parts": parts}
        self._cache["brand"] = cached
        return cached

    @staticmethod
    def _ramp_color(stops, k):
        """Couleur à la position k (0 → 1) d'un dégradé [(position, (r, g, b))…]."""
        for (k0, c0), (k1, c1) in zip(stops, stops[1:], strict=False):
            if k <= k1:
                f = (k - k0) / max(1e-6, k1 - k0)
                return tuple(int(a + (b - a) * f) for a, b in zip(c0, c1, strict=False))
        return stops[-1][1]

    @classmethod
    def _gradient_text(cls, font, text, stops, vertical=False):
        """Texte peint d'un dégradé (horizontal par défaut), comme « Twin » sur le logo."""
        surf = font.render(text, True, (255, 255, 255)).convert_alpha()
        w, h = surf.get_size()
        ramp = pygame.Surface((w, h), pygame.SRCALPHA)
        span = (h if vertical else w) - 1
        for i in range(span + 1):
            color = (*cls._ramp_color(stops, i / max(1, span)), 255)
            pygame.draw.line(ramp, color, (0, i) if vertical else (i, 0), (w, i) if vertical else (i, h))
        surf.blit(ramp, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        return surf

    METAL_GOLD = [
        (0.0, (255, 246, 200)),
        (0.38, (247, 205, 96)),
        (0.52, (214, 146, 38)),
        (0.60, (176, 104, 22)),
        (0.82, (232, 170, 60)),
        (1.0, (128, 72, 18)),
    ]

    # or plus simple pour les petits titres : le reflet du grand « WoW » brouillerait des lettres de 15 à 24 px
    TITLE_GOLD = [(0.0, (255, 242, 190)), (0.45, (255, 210, 80)), (1.0, (200, 132, 30))]

    @classmethod
    def _metal_text(cls, font, text, stops=None, outline=2):
        """Lettres d'or martelé, dessinées ici (aucune image du jeu) : dégradé vertical à reflet, liseré clair,
        contour brun sombre et ombre portée. Rend (surface, ascent dans la surface) ; la marge vaut 3 px."""
        face = cls._gradient_text(font, text, stops or cls.METAL_GOLD, vertical=True)
        dark = font.render(text, True, (44, 24, 8)).convert_alpha()
        shine = font.render(text, True, (255, 250, 225)).convert_alpha()
        shadow = font.render(text, True, (0, 0, 0)).convert_alpha()
        shadow.set_alpha(150)
        pad, (w, h) = 3, face.get_size()
        out = pygame.Surface((w + 2 * pad + 2, h + 2 * pad + 3), pygame.SRCALPHA)
        out.blit(shadow, (pad + outline, pad + outline + 1))
        for dx in range(-outline, outline + 1):  # contour sombre
            for dy in range(-outline, outline + 1):
                if (dx or dy) and dx * dx + dy * dy <= outline * outline + 1:
                    out.blit(dark, (pad + dx, pad + dy))
        if outline > 1:
            out.blit(shine, (pad, pad - 1))  # liseré clair en haut des lettres
        out.blit(face, (pad, pad))
        return out, font.get_ascent() + pad

    # ------------------------------------------------------------------ titres en or et cadres « premium »
    TITLE_FONTS = ("medium", "large", "title", "huge")
    TITLE_SIZES = {"mini": 11, "tiny": 12, "small": 15, "medium": 18, "large": 24, "title": 30, "huge": 34}

    def title_font(self, key):
        """Police des titres : celle du jeu si elle est installée, sinon une police à empattements de Windows."""
        fonts = self._cache.setdefault("title_fonts", {})
        if key not in fonts:
            size = int(self.TITLE_SIZES[key] * self.FONT_SCALE) + (0 if self.using_game_font else 1)
            friz = WoWConfig.font_path("FRIZQT__.TTF")
            font = None
            if friz:
                try:
                    font = pygame.font.Font(friz, size)
                except (pygame.error, OSError):
                    font = None
            fonts[key] = font or self._brand_font(
                ("palab.ttf", "constanb.ttf", "georgiab.ttf", "cambriab.ttf"), size, bold=True
            )
        return fonts[key]

    def title_width(self, text, font):
        return self.title_font(font).size(self._glyphs(i18n.tr(text)))[0]

    def title(self, text, font, pos, anchor="topleft", color=None, raw=False):
        """Titre dans la police des titres : en or (contour, ombre) sans `color`, sinon de cette couleur avec ombre.
        Rend le rectangle du texte (sans la marge du contour)."""
        text = self._glyphs(text if raw else i18n.tr(text))
        cache = self._cache.setdefault("titles", {})
        key = (text, font, color)
        if key not in cache:
            if len(cache) > 600:
                cache.clear()
            f = self.title_font(font)
            if color is None:
                cache[key] = self._metal_text(
                    f,
                    text,
                    self.TITLE_GOLD if font != "huge" else None,
                    outline=1 if font in ("tiny", "small", "medium") else 2,
                )[0]
            else:
                plain = f.render(text, True, self.color(color))
                out = pygame.Surface((plain.get_width() + 8, plain.get_height() + 9), pygame.SRCALPHA)
                out.blit(f.render(text, True, (0, 0, 0)), (4, 5))
                out.blit(plain, (3, 3))
                cache[key] = out
        surf = cache[key]
        rect = pygame.Rect(0, 0, surf.get_width() - 8, surf.get_height() - 9)
        setattr(rect, anchor, pos)
        if self._track_y is not None:
            self._track_y = max(self._track_y, rect.bottom)
        self.screen.blit(surf, (rect.x - 3, rect.y - 3))
        return rect

    @staticmethod
    def _shine(surf, rgba, start, end):
        """Reflet translucide fondu dans la surface. `pygame.draw` remplacerait les pixels au lieu de les mélanger :
        le fond (le magenta transparent de l'overlay) passerait au travers."""
        (x0, y0), (x1, _) = start, end
        line = pygame.Surface((max(1, x1 - x0 + 1), 1), pygame.SRCALPHA)
        line.fill(rgba)
        surf.blit(line, (x0, y0))

    @staticmethod
    def _rounded_gradient(size, top, bottom, radius):
        """Rectangle arrondi rempli d'un dégradé vertical (surface avec transparence)."""
        w, h = size
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        for y in range(h):
            k = y / max(1, h - 1)
            pygame.draw.line(
                surf, tuple(int(a + (b - a) * k) for a, b in zip(top, bottom, strict=False)) + (255,), (0, y), (w, y)
            )
        mask = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, w, h), border_radius=radius)
        surf.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        return surf

    BRONZE = ((190, 152, 78), (92, 72, 40))  # liseré doré, du haut (éclairé) vers le bas
    ORNAMENT = (232, 190, 96)

    def _corner_marks(self, surf, rect, length=12):
        """Équerres dorées aux quatre coins et petit losange : la touche « cadre de jeu »."""
        x, y, w, h = rect
        gold, dark = self.ORNAMENT, (40, 28, 12)
        for cx, cy, sx, sy in (
            (x, y, 1, 1),
            (x + w - 1, y, -1, 1),
            (x, y + h - 1, 1, -1),
            (x + w - 1, y + h - 1, -1, -1),
        ):
            for color, off in ((dark, 1), (gold, 0)):
                pygame.draw.line(
                    surf, color, (cx + off * sx, cy + off * sy), (cx + (length + off) * sx, cy + off * sy), 2
                )
                pygame.draw.line(
                    surf, color, (cx + off * sx, cy + off * sy), (cx + off * sx, cy + (length + off) * sy), 2
                )
            pygame.draw.polygon(
                surf,
                gold,
                [(cx + 3 * sx, cy), (cx + 6 * sx, cy + 3 * sy), (cx + 3 * sx, cy + 6 * sy), (cx, cy + 3 * sy)],
            )

    def _frame_surface(self, w, h, shadow=True):
        """Cadre prêt à poser (ombre, liseré bronze en dégradé, fond en dégradé, reflet, coins) : un par taille.
        Sans `shadow` en overlay : une ombre translucide sur le magenta transparent laisserait un halo violet."""
        cache = self._cache.setdefault("frames", {})
        if (w, h, shadow) in cache:
            return cache[(w, h, shadow)]
        if len(cache) > 300:
            cache.clear()
        m = 8
        surf = pygame.Surface((w + 2 * m, h + 2 * m), pygame.SRCALPHA)
        for i, alpha in enumerate((18, 28, 40, 60) if shadow else ()):  # ombre douce, décalée vers le bas
            pygame.draw.rect(
                surf, (0, 0, 0, alpha), (m - 6 + i, m - 4 + i + 2, w + 12 - 2 * i, h + 12 - 2 * i), border_radius=10
            )
        pygame.draw.rect(surf, (6, 6, 8), (m - 3, m - 3, w + 6, h + 6), border_radius=9)
        surf.blit(self._rounded_gradient((w + 4, h + 4), *self.BRONZE, 8), (m - 2, m - 2))
        surf.blit(self._rounded_gradient((w - 2, h - 2), (27, 26, 31), (13, 13, 16), 6), (m + 1, m + 1))
        self._shine(surf, (255, 232, 170, 46), (m + 8, m + 2), (m + w - 9, m + 2))  # reflet sous le liseré
        self._corner_marks(surf, (m - 2, m - 2, w + 4, h + 4))
        cache[(w, h, shadow)] = surf
        return surf

    def _draw_brand(self, pos):
        """En-tête « WoW Assistant - AetherTwin » ; rend l'abscisse de son bord droit."""
        b = self._brand_surfaces()
        x, y = pos
        if b["logo"] is not None:
            self.screen.blit(b["logo"], (x, y))
            x += b["logo"].get_width() + 12
        baseline = y + self.BRAND_LOGO // 2 + 15  # ligne de base commune, centrée sur le logo
        for surf, ascent, after in b["parts"]:
            self.screen.blit(surf, (x, baseline - ascent))
            x += surf.get_width() + after
        return x

    # ------------------------------------------------------------------ taille de la fenêtre et ordre des onglets
    @classmethod
    def saved_size(cls, settings):
        """Dernière taille enregistrée de la fenêtre, jamais sous le minimum ; sinon la taille d'origine."""
        size = settings.get("app.size") if settings else None
        if isinstance(size, (list, tuple)) and len(size) == 2 and all(isinstance(v, int) for v in size):
            return max(cls.MIN_W, size[0]), max(cls.MIN_H, size[1])
        return cls.W, cls.H

    @staticmethod
    def saved_tab_order(settings, count):
        """Ordre enregistré des onglets s'il contient bien chaque onglet une fois, sinon l'ordre d'origine."""
        order = settings.get("ui.tab_order") if settings else None
        if isinstance(order, list) and sorted(order) == list(range(count)):
            return list(order)
        if isinstance(order, list) and len(set(order)) == len(order) and set(order) < set(range(count)):
            return list(order) + [i for i in range(count) if i not in order]  # onglet ajouté depuis : à la fin
        return list(range(count))

    def _on_resize(self, width, height):
        """Nouvelle taille de la fenêtre : on redessine à cette taille (pas d'étirement)."""
        w, h = max(self.MIN_W, int(width)), max(self.MIN_H, int(height))
        surface = pygame.display.get_surface()
        if surface is None or surface.get_size() != (w, h):  # trop petite (on revient au minimum) ou pas encore suivie
            surface = pygame.display.set_mode((w, h), pygame.RESIZABLE, 32)
            try:
                self.app_sdl_window(renew=True)
            except Exception:
                pass
        self.screen = surface
        self.W, self.H = self.screen.get_size()
        self.BOTTOM = self.H - self.BOTTOM_MARGIN
        self.background = self._build_background()
        if self.settings:
            self.settings.set("app.size", [self.W, self.H])

    def tab_drop_index(self, x):
        """Place (dans l'ordre affiché, sans l'onglet déplacé) où l'onglet tombera si on le lâche en `x`."""
        others = [rect for rect, tab in self._tab_rects if tab != self._tab_drag["tab"]]
        return sum(1 for rect in others if rect.centerx < x)

    def tab_drop_marker(self):
        others = [rect for rect, tab in self._tab_rects if tab != self._tab_drag["tab"]]
        if not others:
            return None
        place = self.tab_drop_index(self._tab_drag["x"])
        return others[place].x - 3 if place < len(others) else others[-1].right + 3

    def move_tab(self, tab, place):
        """Range l'onglet `tab` à la place `place` de l'ordre affiché (onglets cachés de la version non comptés),
        et l'enregistre."""
        order = [t for t in self.tab_order if t != tab]
        shown = [t for t in self.visible_tabs() if t != tab]
        if 0 <= place < len(shown):
            order.insert(order.index(shown[place]), tab)
        elif shown:
            order.insert(order.index(shown[-1]) + 1, tab)
        else:
            order.insert(max(0, min(place, len(order))), tab)
        self.tab_order = order
        if self.settings:
            self.settings.set("ui.tab_order", order)
            self.settings.save()

    # ================================================================== onglet Personnage
    def dashboard_columns(self):
        """(x, largeur) des trois colonnes de l'onglet Personnage pour la largeur actuelle de la fenêtre.
        À 1620 px : 460, 460 et 628, comme avant ; plus large, tout s'élargit ; la fiche garde au moins 628."""
        gap, avail = 16, self.W - 40
        sheet_w = max(628, round(avail * 628 / 1580))
        col_w = (avail - sheet_w - 2 * gap) // 2
        x1, x2 = 20, 20 + col_w + gap
        return (x1, col_w), (x2, col_w), (x2 + col_w + gap, self.W - 20 - (x2 + col_w + gap))

    PANEL_GAP = 10
    CHAR_H = 336  # fiche du personnage (en haut à gauche) : texte aéré, les métiers dessous

    @staticmethod
    def split_column(total, panels, gap=10):
        """Hauteurs des panneaux d'une colonne : `panels` = [(minimum, besoin du contenu)].
        Si tout tient, l'espace en trop est partagé à parts égales ; sinon chacun reçoit son minimum plus une part
        de ce qu'il reste, proportionnelle à ce qui lui manque. La somme (écarts compris) vaut toujours `total`."""
        space = total - gap * (len(panels) - 1)
        mins = [m for m, _ in panels]
        wants = [max(m, w) for m, w in panels]
        if sum(wants) <= space:
            extra = space - sum(wants)
            heights = [w + extra // len(panels) for w in wants]
        elif sum(mins) >= space:
            heights = [max(1, space * m // max(1, sum(mins))) for m in mins]
        else:
            room, short = space - sum(mins), [w - m for m, w in zip(mins, wants, strict=False)]
            heights = [m + room * s // max(1, sum(short)) for m, s in zip(mins, short, strict=False)]
        heights[-1] += space - sum(heights)  # l'arrondi va au dernier panneau : la colonne tombe juste
        return heights

    def dashboard_heights(self, ctx):
        """(gauche, milieu) : hauteurs des panneaux de l'onglet Personnage pour le contenu affiché à cet instant."""
        body, gap = self.BOTTOM - self.TOP, self.PANEL_GAP
        professions = len(ctx.craft.professions) if ctx.craft and ctx.craft.professions else 1
        session = ctx.session
        session_lines = 2 if session and (session["seconds"] or session["levels"] or session["money"]) else 1
        prof_rows = (professions + 2) // 3  # grille d'icônes, 3 par rangée
        left = self.split_column(
            body - self.CHAR_H - gap,
            [(48 + 96 + 10, 48 + 96 * prof_rows + 10), (48 + 24 + 14, 48 + 24 * session_lines + 14)],
            gap,
        )
        prof_want = 48 + 96 * prof_rows + 10
        if left[0] > prof_want:  # pas de vide sous la grille des métiers
            left = [prof_want, left[0] + left[1] - prof_want]
        quests = len(ctx.quests.quests) or 1
        inv = ctx.inventory
        items = len(inv.top_items(60)) if inv is not None else 0
        recipes = 34 if ctx.craft is not None and ctx.craft.recipes else 0
        inv_rows = (96 + 22 * 3 + recipes + 12, 96 + 22 * max(1, items) + recipes + 12)
        if inv is not None and inv.bags:  # barre des sacs + sac ouvert, comme en jeu
            slots = max((b["slots"] for b in inv.bags), default=16)
            win = 34 + ((slots + 3) // 4) * 46 - 4 + 38
            inv_rows = (136 + win + 12, 136 + win + 12)
        middle = self.split_column(body, [(62 + 26 * 3 + 12, 62 + 26 * quests + 12), inv_rows], gap)
        return [self.CHAR_H] + left, middle

    def _draw_dashboard(self, ctx):
        c = ctx.character
        (x1, w1), (x2, w2), (x3, w3) = self.dashboard_columns()
        body, gap = self.BOTTOM - self.TOP, self.PANEL_GAP
        (h_char, h_prof, h_sess), (h_quest, h_inv) = self.dashboard_heights(ctx)
        self._draw_character(c, (x1, self.TOP, w1, h_char))
        self._draw_professions(ctx.craft, (x1, self.TOP + h_char + gap, w1, h_prof))
        self._draw_session(ctx, (x1, self.TOP + h_char + h_prof + 2 * gap, w1, h_sess))
        self._draw_sheet(c, (x3, self.TOP, w3, body))
        self._draw_quests(ctx.quests, (x2, self.TOP, w2, h_quest))
        self._draw_inventory(ctx.inventory, ctx.craft, (x2, self.TOP + h_quest + gap, w2, h_inv))

    def _draw_character(self, c, rect):
        x, y, w, h = rect
        self.frame(rect)
        self.text(
            self.fit(c.name or "—", "title", w - 30),
            "title",
            c.class_color,
            (x + w // 2, y + 14),
            anchor="midtop",
            shadow=True,
        )
        who = " ".join(part for part in (c.class_name, c.spec) if part)
        self.text(
            self.fit(f"Niveau {c.level}  ·  {who}", "medium", w - 30),
            "medium",
            "text",
            (x + w // 2, y + 58),
            anchor="midtop",
        )
        # race · faction · royaume, centrés sous le pseudo (chaque morceau garde sa couleur)
        pieces = [(f"{c.race or '—'}  ·  ", "small", "light_gray"), (c.faction or "—", "small", c.faction_color)]
        if c.realm:
            pieces.append((f"  ·  {c.realm}", "small", "gray"))
        self.centered_line(pieces, x + w // 2, y + 92, w - 30)

        self.bar((x + 16, y + 126, w - 32, 18), c.xp_percent, C["xp"], C["xp_back"])
        if c.xp_max:
            text = f"{c.xp:,} / {c.xp_max:,}  ({c.xp_percent:.0f} %)".replace(",", " ")
            if c.rested_xp:
                text += f"   repos : {c.rested_xp:,}".replace(",", " ")
        else:
            text = "Niveau maximum"
        self.text(self.fit(text, "small", w - 30), "small", "light_gray", (x + w // 2, y + 152), anchor="midtop")

        # tout le bas du panneau est centré, comme le pseudo
        gold, silver, cop = Character.split_money(c.money)
        self.centered_line(
            [
                ("Or   ", "small", "gray"),
                (f"{gold:,} or".replace(",", " "), "medium", "gold"),
                (f"     {silver} arg  {cop} cu", "small", "light_gray"),
            ],
            x + w // 2,
            y + 188,
            w - 30,
        )
        self.text(
            self.fit(f"Zone : {c.location or '—'}", "small", w - 32),
            "small",
            "light_gray",
            (x + w // 2, y + 226),
            anchor="midtop",
        )
        if c.played_total:
            self.centered_line(
                [("Temps de jeu   ", "small", "gray"), (format_duration(c.played_total), "medium", "text")],
                x + w // 2,
                y + 264,
                w - 30,
            )
            self.text(
                f"Ce niveau : {format_duration(c.played_level)}",
                "small",
                "light_gray",
                (x + w // 2, y + 300),
                anchor="midtop",
            )
        else:
            self.centered_line(
                [
                    ("Temps de jeu   ", "small", "gray"),
                    ("en attente (reçu après la connexion en jeu)", "small", "gray"),
                ],
                x + w // 2,
                y + 268,
                w - 30,
            )

    def _draw_professions(self, craft, rect):
        x, y, w, h = rect
        self.frame(rect, "Métiers")
        py = y + 48
        if craft and craft.professions:  # grille d'icônes, comme l'onglet Métiers
            import tabs

            cw = (w - 32 - 16) // 3
            for i, (name, info) in enumerate(list(craft.professions.items())[: 3 * max(1, (h - 58) // 96)]):
                short, spell = tabs._profession_look(name)
                cell = pygame.Rect(x + 16 + (i % 3) * (cw + 8), py + (i // 3) * 96, cw, 88)
                pygame.draw.rect(self.screen, (26, 26, 30), cell, border_radius=8)
                pygame.draw.rect(self.screen, (80, 70, 50), cell, 1, border_radius=8)
                icon = pygame.Rect(cell.centerx - 22, cell.y + 8, 44, 44)
                self.icon("icon", spell, icon, border=C["gold"], fallback=short)
                level, maxl = info["level"], info.get("max_level", 0)
                self.text(
                    self.fit(short, "small", cw - 8), "small", "text", (cell.centerx, cell.y + 54), anchor="midtop"
                )
                self.text(
                    f"{level}/{maxl}" if maxl else str(level),
                    "tiny",
                    "light_gray",
                    (cell.centerx, cell.y + 71),
                    anchor="midtop",
                )
                self.tip(cell, {"rows": [(name, C["gold"], f"{level}/{maxl}" if maxl else str(level))]})
            return
        if craft and craft.professions:
            rows = max(1, (h - 48 - 14) // 24)
            name_w = min(170, int((w - 32) * 0.42))  # nom | barre | niveau : tout tient dans le cadre
            value_w = self.width("999/999", "small") + 8
            bar_x = x + 16 + name_w + 10
            bar_w = max(20, x + w - 16 - value_w - 8 - bar_x)
            for name, info in list(craft.professions.items())[:rows]:
                level, maxl = info["level"], info.get("max_level", 0)
                self.text(self.fit(name, "small", name_w), "small", "text", (x + 16, py))
                if maxl:
                    self.bar((bar_x, py + 3, bar_w, 12), 100 * level / maxl, C["green"], (28, 46, 32))
                self.text(
                    f"{level}/{maxl}" if maxl else str(level),
                    "small",
                    "light_gray",
                    (x + w - 16, py),
                    anchor="topright",
                )
                py += 24
        else:
            self.text("Aucun métier détecté", "small", "gray", (x + 16, py))

    def _draw_session(self, ctx, rect):
        """Gains depuis le lancement, puis l'activité récente du personnage jusqu'en bas du panneau."""
        x, y, w, h = rect
        session = getattr(ctx, "session", None)
        self.frame(rect, "Session")
        py = y + 48
        if session and (session["seconds"] or session["levels"] or session["money"]):
            money = session["money"]
            sign = "+" if money >= 0 else "-"
            gold, silver, _ = Character.split_money(abs(money))
            self.text(f"Or : {sign}{gold} or {silver} arg", "small", "green" if money >= 0 else "red", (x + 16, py))
            self.text(
                f"Niveaux gagnés : {session['levels']}", "small", "light_gray", (x + w - 16, py), anchor="topright"
            )
        else:
            self.text("Pas encore de changement depuis le lancement", "small", "gray", (x + 16, py))
        py += 34
        activity, char = getattr(ctx, "activity", None), getattr(ctx, "character", None)
        rows = (y + h - 14 - py - 26) // 24
        if activity is None or char is None or rows < 1:
            return
        events = activity.recent(char.key, rows)
        pygame.draw.line(self.screen, (70, 60, 44), (x + 16, py - 8), (x + w - 16, py - 8))
        self.text("Activité récente", "small", "gold", (x + 16, py))
        py += 26
        if not events:
            self.text("Rien encore : l'activité s'ajoute à chaque écriture du jeu", "small", "gray", (x + 16, py))
            return
        from theme import EVENT_COLORS

        today = time.strftime("%d/%m")
        for event in events:
            t = time.localtime(event.get("t", 0))
            when = time.strftime("%H:%M", t) if time.strftime("%d/%m", t) == today else time.strftime("%d/%m", t)
            self.text(when, "tiny", "gray", (x + 16, py + 2))
            pygame.draw.circle(self.screen, EVENT_COLORS.get(event.get("kind"), C["gray"]), (x + 66, py + 9), 4)
            self.text(self.fit(event.get("text", ""), "small", w - 96), "small", "light_gray", (x + 78, py))
            py += 24

    def _draw_quests(self, tracker, rect):
        x, y, w, h = rect
        self.frame(rect, f"Quêtes ({tracker.count()}/{tracker.max_quests})")
        if not tracker.quests:
            self.text("Aucune quête dans le journal", "small", "gray", (x + 16, y + 48))
            return
        ready = len(tracker.ready_to_turn_in())
        if ready:
            self.text(f"{ready} à rendre", "small", "green", (x + w - 16, y + 40), anchor="topright")
        ordered = sorted(tracker.quests, key=lambda q: 0 if q["status"] == "complete" else 1)
        py = y + 62
        rows = max(1, (h - 62 - 12) // 26)
        if len(ordered) > rows:
            rows = max(1, rows - 1)  # une ligne pour « … et N autres »
        inner = w - 32
        zone_w = int(inner * 0.30)  # nom | état | zone, à la largeur du panneau
        labels = [
            f"{QuestTracker.progress(q)[0]}/{QuestTracker.progress(q)[1]}"
            if QuestTracker.progress(q)[1] and q["status"] == "incomplete"
            else QuestTracker.status_label(q)
            for q in ordered[:rows]
        ]
        label_w = min(int(inner * 0.28), max(40, *(self.width(lb, "small") for lb in labels)) + 4)
        name_w = inner - zone_w - label_w - 16
        for quest in ordered[:rows]:
            done, count = QuestTracker.progress(quest)
            color = {"complete": "green", "failed": "red"}.get(quest["status"], "text")
            self.text(self.fit(f"[{quest['level']}] {quest['name']}", "small", name_w), "small", color, (x + 16, py))
            label = QuestTracker.status_label(quest)
            if count and quest["status"] == "incomplete":
                label = f"{done}/{count}"
            self.text(self.fit(label, "small", label_w), "small", color, (x + 16 + name_w + 8, py))
            self.text(self.fit(quest["zone"], "small", zone_w), "small", "gray", (x + w - 16 - zone_w, py))
            py += 26
        if len(ordered) > rows:
            self.text(
                self.fit(f"… et {len(ordered) - rows} autres  (onglet Journal des quêtes)", "small", inner),
                "small",
                "gray",
                (x + 16, py),
            )

    def _draw_inventory(self, inv, craft, rect):
        x, y, w, h = rect
        self.frame(rect, "Sacs")
        total = inv.capacity
        used = inv.slots_used if inv.slots_used is not None else inv.get_total_items()
        percent = 100 * used / total if total else 0
        self.bar((x + 16, y + 46, w - 32, 14), percent, C["red"] if percent >= 95 else C["green"], (28, 46, 32))
        if not inv.bags:
            self.text(
                f"{used}/{total} emplacements  ·  {inv.free_slots()} libres", "small", "light_gray", (x + 16, y + 66)
            )
        if inv.bags:  # barre des sacs (clic : ouvrir) et le sac ouvert
            import tabs

            opened = self.state.get("dash_bag", 0)
            if not any(b["bag"] == opened for b in inv.bags):
                opened = inv.bags[0]["bag"]
            bx = x + (w - (len(inv.bags) * 54 - 10)) // 2  # barre centrée sous la jauge
            for bag in inv.bags:
                cell = pygame.Rect(bx, y + 74, 44, 44)
                sel = bag["bag"] == opened
                if sel:
                    pygame.draw.rect(self.screen, C["gold"], cell.inflate(6, 6), 2, border_radius=6)
                tabs.bag_icon(self, bag, cell, C["gold"] if sel else (110, 90, 60))
                self.text(
                    str(bag["slots"]),
                    "tiny",
                    "text",
                    (cell.right - 3, cell.bottom - 1),
                    anchor="bottomright",
                    shadow=True,
                )
                self.tip(
                    cell,
                    {"rows": [(tabs._bag_name(self, bag), C["gold"], ""), ("Clic : ouvrir ce sac", C["gray"], "")]},
                )
                self.click(cell, lambda b=bag["bag"]: self.state.update(dash_bag=b))
                bx += 54
            bag = next(b for b in inv.bags if b["bag"] == opened)
            win_w = 24 + 4 * tabs._BAG_SLOT + 3 * tabs._BAG_GAP
            tabs._bag_window(self, bag, (x + (w - win_w) // 2, y + 134), tabs._BAG_SLOT, lambda item: True)
            rows = (bag["slots"] + tabs._BAG_COLS - 1) // tabs._BAG_COLS
            py = y + 134 + 34 + rows * (tabs._BAG_SLOT + tabs._BAG_GAP) - tabs._BAG_GAP + 12 + 26 + 18
            lines = [(f"{used}/{total} emplacements en tout  ·  {inv.free_slots()} libres", "light_gray")]
            gray = sum(1 for b in inv.bags for it in b["contents"].values() if it.get("quality") == 0)
            if gray:
                lines.append((f"{gray} objet{'s' if gray > 1 else ''} gris à vendre", "gray"))
            if craft is not None and craft.recipes:
                lines.append((f"Recettes fabricables : {len(craft.craftable_recipes(inv))}", "gold"))
            for text, color in lines:
                if py + 22 > y + h - 8:
                    break
                self.text(self.fit(text, "small", w - 32), "small", color, (x + w // 2, py), anchor="midtop")
                py += 24
            return
        py = y + 96
        recipes = 34 if craft is not None and craft.recipes else 0
        for item in inv.top_items(max(1, (h - 96 - recipes - 12) // 22)):
            color = QUALITY_COLORS.get(item.get("quality", 1), (255, 255, 255))
            self.text(self.fit(item["name"], "small", w - 130), "small", color, (x + 16, py))
            self.text(f"x{item['quantity']}", "small", "light_gray", (x + w - 16, py), anchor="topright")
            py += 22
        if craft is not None and craft.recipes:
            self.text(
                f"Recettes fabricables : {len(craft.craftable_recipes(inv))}", "small", "gold", (x + 16, y + h - 28)
            )

    # ------------------------------------------------------------------ fenêtre de personnage
    def _draw_sheet(self, c, rect):
        x, y, w, h = rect
        self.frame(rect)
        self.text(
            self.fit(c.display_title, "large", w - 40),
            "large",
            "text",
            (x + w // 2, y + 28),
            anchor="midtop",
            shadow=True,
        )
        self.text(
            self.fit(c.subtitle, "medium", w - 40),
            "medium",
            c.class_color,
            (x + w // 2, y + 58),
            anchor="midtop",
            shadow=True,
        )

        top = y + 102
        left_x = x + 14
        model_x = left_x + self.SLOT + 8
        model_w = 218
        right_x = model_x + model_w + 8
        stats_x = right_x + self.SLOT + 12
        stats_w = x + w - 14 - stats_x

        for row, (slot_id, label) in enumerate(EQUIPMENT_LAYOUT["left"]):
            self._draw_slot((left_x, top + row * self.PITCH), slot_id, label, c.equipment.get(slot_id))
        for row, (slot_id, label) in enumerate(EQUIPMENT_LAYOUT["right"]):
            self._draw_slot((right_x, top + row * self.PITCH), slot_id, label, c.equipment.get(slot_id))

        model_h = 8 * self.PITCH - (self.PITCH - self.SLOT)
        self._draw_model_placeholder((model_x, top, model_w, model_h), c)
        if c.name:  # Forever : pas de royaume
            self.view3d_box((model_x, top, model_w, model_h), self.char3d_key(c), lambda: self.character_3d(c))
            self.barber_hint(c, (model_x, top, model_w, model_h))

        bottom_y = top + 8 * self.PITCH + 4
        weapons = EQUIPMENT_LAYOUT["bottom"] + ([(18, "À distance")] if 18 in c.equipment else [])  # Era / TBC
        total_w = len(weapons) * self.SLOT + (len(weapons) - 1) * 10
        wx = model_x + (model_w - total_w) // 2
        for i, (slot_id, label) in enumerate(weapons):
            self._draw_slot((wx + i * (self.SLOT + 10), bottom_y), slot_id, label, c.equipment.get(slot_id))
        if c.name:  # casque / cape : sous les armes, hors de la vue 3D
            self.helm_cloak_pills(
                c, (model_x, top, model_w, model_h), below=(model_x + model_w // 2, bottom_y + self.SLOT + 10)
            )

        self._draw_stats((stats_x, top, stats_w, model_h + 70), c)
        self._draw_raidbots_buttons((stats_x, y + h - 42, stats_w, 28))
        ids = [it["id"] for it in c.equipment.values()]
        if ids:  # diagnostic : seulement sur la fiche du personnage
            ready, total = self.icons.stats(ids)
            self.text(
                f"Icônes équipement : {ready}/{total}", "tiny", "gray", (x + w - 14, y + h - 62), anchor="topright"
            )

    def _draw_model_placeholder(self, rect, c):
        tint = tuple(int(v * 0.16) + 18 for v in c.class_color)
        if c.name and c.realm and self.bnet_images():
            key = f"char:{c.realm}:{c.name}"
            self.media.request(key, lambda: self.media.bnet.character_render(c.realm, c.name))
            if self.media_view(rect, key, "Rendu officiel du personnage", tint, "person"):
                return
        self.model_placeholder(rect, "Modèle 3D", tint, shape="person")

    # ------------------------------------------------------------------ vue 3D (facultative)
    VIEW3D_STRIP = 28  # bandeau au-dessus de la vue incrustée (aide + bouton Image / 3D)

    def view3d_enabled(self):
        if not (self.settings and self.settings.get("model3d.enabled", False) and self.media is not None):
            return False
        if self.engine3d_active():  # vue locale : Battle.net seulement pour Retail
            return True
        return self.viewer3d is not None and self.media.available()

    def bnet_images(self):
        """Images Battle.net (rendus fixes) : seulement sans moteur 3D local, qui les remplace partout."""
        return self.media is not None and self.media.available() and not self.engine3d_active()

    def engine3d_active(self):
        """Vue 3D locale (AetherWow3D) choisie et utilisable ; sinon la visionneuse de Wowhead."""
        return bool(
            self.engine3d is not None
            and self.settings
            and self.settings.get("model3d.engine", "aetherwow3d") == "aetherwow3d"
        )

    def view3d_embeddable(self):
        if self._can_embed is None:
            self._can_embed = bool(self.viewer3d is not None and self.viewer3d.can_embed() and self._main_hwnd())
        return self._can_embed

    def _main_hwnd(self):
        try:
            return pygame.display.get_wm_info().get("window")
        except pygame.error:
            return None

    def view3d_box(self, box, key, loader):
        """Vue 3D (option activée) sur le cadre d'un aperçu : incrustée dans la fenêtre (rotation à la souris, molette :
        zoom, Ctrl+clic : déplacer), sinon bouton qui ouvre la page dans le navigateur. Rien si l'option est coupée."""
        if not self.view3d_enabled():
            return
        box = pygame.Rect(box)
        if self.engine3d_active():
            self._engine_box(box, key, loader)
            return
        self._view3d = (key, loader)
        if not self.view3d_embeddable():
            rect = (box.right - 84, box.y + 6, 78, 24)
            self.pill(rect, "Vue 3D", self.viewer3d.window_open(), self._open_view3d, font="tiny")
            self.tip(
                pygame.Rect(rect),
                {
                    "rows": [
                        ("Vue 3D (visionneuse de Wowhead)", C["gold"], ""),
                        ("Ouvre la page dans le navigateur ; elle suit la sélection.", C["light_gray"], ""),
                    ]
                },
            )
            return
        flat = bool(self.state.get("view3d_flat"))
        strip = pygame.Rect(box.x, box.y, box.w, self.VIEW3D_STRIP)
        if not flat:
            pygame.draw.rect(self.screen, (11, 11, 14), strip, border_top_left_radius=6, border_top_right_radius=6)
        if self.viewer3d.error:
            hint, color = "Vue 3D : " + self.viewer3d.error, "red"
        elif flat:
            hint, color = "", "gray"
        else:
            hint, color = (
                (
                    "Glisser : tourner  ·  molette : zoom  ·  Ctrl+glisser : déplacer"
                    if box.w >= 420
                    else "Souris · molette · Ctrl"
                ),
                "gray",
            )
            self.tip(
                strip,
                {
                    "rows": [
                        ("Vue 3D (visionneuse de Wowhead)", C["gold"], ""),
                        ("Glisser : tourner · molette : zoom", C["light_gray"], ""),
                        ("Ctrl + glisser : déplacer le modèle", C["light_gray"], ""),
                    ]
                },
            )
            self._embed = pygame.Rect(box.x + 1, box.y + self.VIEW3D_STRIP, box.w - 2, box.h - self.VIEW3D_STRIP - 1)
        if hint:
            self.text(self.fit(hint, "tiny", box.w - 100), "tiny", color, (box.x + 8, box.y + 7))
        pill = (box.right - 76, box.y + 3, 72, 22)
        self.pill(
            pill,
            "Image" if not flat else "3D",
            False,
            lambda: self.state.update(view3d_flat=not self.state.get("view3d_flat")),
            font="tiny",
        )
        self.tip(
            pygame.Rect(pill),
            {
                "rows": [
                    ("Image Battle.net" if not flat else "Vue 3D (Wowhead)", C["gold"], ""),
                    ("Bascule entre l'image fixe et la vue 3D.", C["light_gray"], ""),
                ]
            },
        )

    def _engine_for(self, window):
        """Vue AetherWow3D de la fenêtre principale, ou celle de l'overlay (widget Équipement) : deux vues pour ne
        pas reconstruire sans cesse quand les deux fenêtres montrent des modèles différents. Tables partagées."""
        if window == "app" or self.engine3d is None:
            return self.engine3d
        if getattr(self, "_engine_overlay", None) is None:
            from aetherwow3d.view import EngineView

            self._engine_overlay = EngineView(self.engine3d.wow_root, self.engine3d.cache_dir)
            self._engine_overlay._assets = self.engine3d._assets
        return self._engine_overlay

    def _engine_box(self, box, key, loader):
        """Vue 3D locale (AetherWow3D) dessinée dans la fenêtre à partir des fichiers du jeu installé : la description
        du modèle (Battle.net, en cache) est la même que pour Wowhead, seul l'affichage change."""
        import features

        pill = (box.right, box.y + 3, 0, 22)  # plus de bascule « Image » : le moteur local remplace les images
        strip = pygame.Rect(box.x, box.y, box.w, self.VIEW3D_STRIP)
        pygame.draw.rect(self.screen, (11, 11, 14), strip, border_top_left_radius=6, border_top_right_radius=6)
        view = pygame.Rect(box.x + 1, box.y + self.VIEW3D_STRIP, box.w - 2, box.h - self.VIEW3D_STRIP - 1)
        pygame.draw.rect(self.screen, (16, 16, 20), view)
        media_key = "3d:" + key
        self.media.request(media_key, loader)
        model = self.media.value(media_key)
        engine = self._engine_for(self.cur)
        if model:
            engine.show(model, model.get("folder") or features.current_folder())
            message = engine.draw(self.screen, view)
            if self.cur == "app":
                self._engine_rect = view
            else:
                self._engine_rect_ov = view
        elif self.media.state(media_key) == "erreur":
            message = "Vue 3D : " + self.media.error(media_key)
        else:
            message = "Chargement du modèle…"
        if message:
            self.text(
                self.fit(message, "small", view.w - 24),
                "small",
                "red" if engine.error else "gray",
                view.center,
                anchor="center",
            )
        anim = engine.animation_name() if model else ""
        right = pill[0]
        if anim and len(engine.animations) > 1:
            rect = (pill[0] - 178, box.y + 3, 144, 22)  # ‹ Anim. : … ›, comme le modèle de Hermes
            self.pill((rect[0] - 26, rect[1], 22, 22), "‹", False, engine.previous_animation, font="tiny")
            self.pill(rect, self.fit("Anim. : " + anim, "tiny", 136), False, engine.next_animation, font="tiny")
            self.pill((rect[0] + rect[2] + 4, rect[1], 22, 22), "›", False, engine.next_animation, font="tiny")
            self.tip(
                pygame.Rect(rect),
                {
                    "rows": [
                        ("Animation", C["gold"], ""),
                        ("‹ › : animation précédente ou suivante du modèle.", C["light_gray"], ""),
                    ]
                },
            )
            right = rect[0] - 26
        hint = (
            "Glisser : tourner  ·  molette : zoom  ·  Ctrl+glisser : déplacer"
            if right - box.x >= 420
            else "Souris · molette · Ctrl"
        )
        self.text(self.fit(hint, "tiny", right - box.x - 16), "tiny", "gray", (box.x + 8, box.y + 7))
        self.tip(
            pygame.Rect(box.x, box.y, right - box.x, self.VIEW3D_STRIP),
            {
                "rows": [
                    ("Vue 3D AetherWow3D (fichiers du jeu installé)", C["gold"], ""),
                    ("Glisser : tourner · molette : zoom", C["light_gray"], ""),
                    ("Ctrl + glisser : déplacer le modèle", C["light_gray"], ""),
                ]
            },
        )

    def _open_view3d(self):
        try:
            self.viewer3d.open_window()
        except OSError as e:
            self.notify(f"Vue 3D impossible : {e}")

    def character_3d(self, c):
        """Toutes versions : race, sexe, objets (transmogrification comprise sur Retail) et personnalisation retenue
        par l'addon au barbier, lus dans les fichiers du jeu par le moteur local : jamais Battle.net quand il est là
        (sans personnalisation connue : celle par défaut de la race). Sans moteur local (visionneuse Wowhead) :
        description Battle.net (Retail)."""
        import features
        import model3d

        folder = features.current_folder()
        options = c.customization_options() if hasattr(c, "customization_options") else []
        if self.engine3d is None:
            if folder == "_retail_" and c.realm and self.media is not None and self.media.available():
                return model3d.character_model(self.media.bnet, c.realm, c.name)
            raise ValueError("vue 3D locale (AetherWow3D) indisponible")
        from aetherwow3d.snapshot import describe
        from aetherwow3d.view import community_data_ready, fetch_community_data

        if not community_data_ready(self.engine3d.cache_dir):
            fetch_community_data(self.engine3d.cache_dir)
        settings = getattr(self, "settings", None)
        hidden = {1} if settings and settings.get("model3d.hide_helm") else set()
        if settings and settings.get("model3d.hide_cloak"):
            hidden.add(15)
        equipment = {
            slot: {"id": item.get("id"), "appearance": item.get("appearance"), "hiddenVisual": item.get("hiddenVisual")}
            for slot, item in c.equipment.items()
            if slot not in hidden
        }
        return describe(self.engine3d.assets(folder), c.race_file, c.sex, equipment, options=options)

    def char3d_key(self, c):
        """Clé du modèle 3D du personnage : change avec le casque et la cape montrés ou masqués."""
        flags = "".join(k[0] for k in ("helm", "cloak") if self.settings and self.settings.get(f"model3d.hide_{k}"))
        return f"char:{c.realm}:{c.name}:{flags}"

    def helm_cloak_pills(self, c, box, below=None):
        """Casque et cape montrés ou masqués (comme l'option du jeu). `below` = (centre x, haut) : sous la vue 3D,
        hors du cadre ; sinon en bas à droite de la vue."""
        if not (c.name and self.engine3d_active() and self.view3d_enabled() and self.settings):
            return
        box = pygame.Rect(box)
        bottom = box.bottom - 8
        if below is None and features.current_folder() == "_retail_" and not c.customization_options():
            bottom -= 15 * len(self.wrap(self.BARBER_HINT, "tiny", box.w - 24)[:2]) + 12  # au-dessus de l'aide
        for i, (key, label) in enumerate((("hide_cloak", "Cape"), ("hide_helm", "Casque"))):
            shown = not self.settings.get(f"model3d.{key}")
            if below is not None:
                rect = (below[0] + 3 - (i + 1) * 84 - i * 6 + 87, below[1], 84, 24)
            else:
                rect = (box.right - 8 - (i + 1) * 84 - i * 6, bottom - 24, 84, 24)
            self.pill(
                rect,
                label,
                shown,
                lambda k=key: (
                    self.settings.set(f"model3d.{k}", not self.settings.get(f"model3d.{k}")),
                    self.settings.save(),
                ),
                font="tiny",
                state=shown,
            )
            self.tip(
                pygame.Rect(rect),
                {
                    "rows": [
                        (f"{label} : {'montré' if shown else 'masqué'}", C["gold"], ""),
                        ("Clic : montrer ou masquer sur le modèle 3D.", C["light_gray"], ""),
                    ]
                },
            )

    BARBER_HINT = (
        "Le jeu ne transmet la personnalisation qu'au barbier. L'addon la retiendra dès ta prochaine "
        "visite chez un barbier."
    )

    def barber_hint(self, c, box):
        """Retail sans personnalisation connue : une ligne discrète en bas du cadre 3D (disparaît une fois réglé)."""
        import features

        if (
            features.current_folder() != "_retail_"
            or c.customization_options()
            or not self.engine3d_active()
            or not self.view3d_enabled()
        ):
            return
        box = pygame.Rect(box)
        lines = self.wrap(self.BARBER_HINT, "tiny", box.w - 24)[:2]
        top = box.bottom - 8 - 15 * len(lines)
        shade = pygame.Surface((box.w - 4, 15 * len(lines) + 10), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 150))
        self.screen.blit(shade, (box.x + 2, top - 5))
        for i, line in enumerate(lines):
            self.text(line, "tiny", "orange", (box.centerx, top + i * 15), anchor="midtop", raw=True)

    # ------------------------------------------------------------------ modèles hors personnage (jeu d'abord)
    def _creature_cache(self):
        if getattr(self, "_creatures3d", None) is None and self.engine3d is not None:
            from aetherwow3d.creature_cache import CreatureCache

            self._creatures3d = CreatureCache(
                self.engine3d.wow_root, os.path.join(self.engine3d.cache_dir, "creature_displays.json")
            )
        return getattr(self, "_creatures3d", None)

    def _bnet_ready(self):
        return self.media is not None and self.media.available()

    def item_name(self, item_id):
        """Nom d'un objet : cache d'icônes, sinon table ItemSparse des fichiers du jeu (lue une fois, en arrière-plan),
        sinon "" (l'appelant garde son repli)."""
        if not item_id:
            return ""
        name = self.icons.display_name(item_id) if self.icons is not None else ""
        if name or self.engine3d is None:
            return name or ""
        import features

        folder = features.current_folder() or "_retail_"
        store = self.__dict__.setdefault("_item_names", {})
        if folder not in store:
            store[folder] = None

            def run(folder=folder):
                try:
                    store[folder] = self.engine3d.assets(folder).table("ItemSparse")
                except Exception:
                    store[folder] = False

            threading.Thread(target=run, daemon=True, name="noms-objets").start()
        table = store.get(folder)
        if not table:
            return ""
        try:
            row = table.row(int(item_id)) or {}
        except Exception:
            return ""
        return str(row.get("Display_lang") or "")

    def _creature_table_display(self, folder, npc_id):
        """Modèle d'un PNJ dans la table « Creature » du jeu (mascottes, montures, quelques PNJ), ou 0."""
        try:
            row = self.engine3d.assets(folder).table("Creature").row(int(npc_id)) or {}
        except Exception:
            return 0
        displays = row.get("DisplayID") or []
        displays = displays if isinstance(displays, (list, tuple)) else [displays]
        return next((int(d) for d in displays if d), 0)

    def _display_folder(self, folder, display):
        """Version dont les fichiers ont ce modèle : la version jouée, sinon Retail (modèle plus récent)."""
        for candidate in (folder, "_retail_"):
            try:
                if self.engine3d.assets(candidate).table("CreatureDisplayInfo").row(int(display)) is not None:
                    return candidate
            except Exception:
                continue
        return ""

    def creature_3d(self, npc_id, caption="", display=0):
        """Créature (bestiaire, mascotte). Modèle noté par l'addon en la croisant, sinon cache du jeu, sinon
        table « Creature » des fichiers du jeu, sinon Battle.net. Absent de la version jouée : celui de Retail."""
        import features
        import model3d

        folder = features.current_folder() or "_retail_"
        if not display and npc_id:
            cache = self._creature_cache()
            display = cache.display_id(folder, npc_id) if cache else 0
        if not display and npc_id and self.engine3d is not None:
            display = self._creature_table_display(folder, npc_id) or (
                folder != "_retail_" and self._creature_table_display("_retail_", npc_id)
            )
        if display and npc_id and self.engine3d is not None and not self._display_folder(folder, display):
            # modèle envoyé par le serveur mais absent des fichiers installés (ex. Forever) : celui des tables
            display = (
                self._creature_table_display(folder, npc_id)
                or self._creature_table_display("_retail_", npc_id)
                or display
            )
        if display:
            model = model3d.display_model(display, caption)
            if self.engine3d is not None:
                where = self._display_folder(folder, display)
                if where and where != folder:
                    model["folder"] = where
            return model
        if self.engine3d is None and self._bnet_ready():  # visionneuse Wowhead seulement
            return model3d.creature_model(self.media.bnet, npc_id, caption)
        raise ValueError("créature pas encore vue en jeu : son modèle s'affichera après l'avoir croisée")

    def mount_3d(self, mount_id, caption=""):
        import features
        import model3d

        if self.engine3d is not None:
            try:
                rows = self.engine3d.assets(features.current_folder()).rows_by("MountXDisplay", "MountID")
                display = next(
                    (r["CreatureDisplayInfoID"] for r in rows.get(int(mount_id), []) if r.get("CreatureDisplayInfoID")),
                    0,
                )
                if display:
                    return model3d.display_model(display, caption)
            except Exception:  # table absente de cette version
                pass
            raise ValueError("monture absente des fichiers de cette version du jeu")
        return model3d.mount_model(self.media.bnet, mount_id, caption)

    def pet_3d(self, species_id, creature_id=0, caption=""):
        import features
        import model3d

        if not creature_id and self.engine3d is not None:
            try:
                row = self.engine3d.assets(features.current_folder()).table("BattlePetSpecies").row(int(species_id))
                creature_id = (row or {}).get("CreatureID", 0)
            except Exception:
                pass
        if creature_id:
            try:
                return self.creature_3d(creature_id, caption)
            except Exception:
                if self.engine3d is not None or not self._bnet_ready():
                    raise
        if self.engine3d is not None:
            raise ValueError("mascotte absente des fichiers de cette version du jeu")
        return model3d.pet_model(self.media.bnet, species_id, creature_id, caption)

    def _sync_view3d(self):
        """En fin d'image : place (ou masque) la vue incrustée et lui donne le modèle de l'aperçu affiché."""
        if self.viewer3d is None:
            return
        embedded = False
        if self.view3d_embeddable():
            rect = None
            hwnd = self._main_hwnd()
            if self._embed is not None and not self.modal and not self._menu and self.view3d_enabled():
                import model3d

                rect = model3d.client_rect(hwnd, (self.W, self.H), self._embed)
            embedded = self.viewer3d.embed(hwnd, rect) or rect is not None
        if not self._view3d or not (embedded or self.viewer3d.window_open()):
            return
        key, loader = self._view3d
        media_key = "3d:" + key
        self.media.request(media_key, loader)
        model = self.media.value(media_key)
        if model:
            self.viewer3d.show(model)
        elif self.media.state(media_key) == "erreur":
            self.viewer3d.show({"kind": "none", "message": "Vue 3D : " + self.media.error(media_key)})
        else:
            self.viewer3d.show({"kind": "none", "message": "Chargement du modèle…"})

    def media_view(self, rect, key, caption, tint, shape="object"):
        """Image Battle.net dans un emplacement de modèle ; False si elle n'est pas affichable (placeholder alors
        dessiné ici avec l'état : chargement ou erreur)."""
        x, y, w, h = rect
        image = self.media.surface(key)
        if image is None:
            state = self.media.state(key)
            self.model_placeholder(
                rect, caption, tint, shape, note="chargement…" if state in ("en cours", "absente") else "indisponible"
            )
            if state == "erreur":
                self.tip(
                    pygame.Rect(rect),
                    {"rows": [(self.media.error(key), C["orange"], "")], "footer": "Clic : réessayer"},
                )
                self.click(pygame.Rect(rect), lambda: self.media.retry(key))
            return True
        pygame.draw.rect(self.screen, (8, 8, 11), rect, border_radius=4)
        cached = self._cache.get(("media", key, w, h))
        if cached is None:
            cached = self._cache[("media", key, w, h)] = fit_image(image, w - 8, h - 8)
        self.screen.blit(cached, (x + (w - cached.get_width()) // 2, y + (h - cached.get_height()) // 2))
        pygame.draw.rect(self.screen, C["frame_lo"], rect, 1, border_radius=4)
        self.text("Rendu Battle.net", "tiny", "gray", (x + w - 6, y + h - 4), anchor="bottomright")
        return True

    def model_placeholder(self, rect, caption="Modèle 3D", tint=(40, 40, 46), shape="object", note="à venir"):
        """Emplacement réservé au futur modèle 3D (personnage, monture, mascotte, objet...)."""
        x, y, w, h = rect
        pygame.draw.rect(self.screen, (8, 8, 11), rect, border_radius=4)
        pygame.draw.rect(self.screen, C["frame_lo"], rect, 1, border_radius=4)
        cx, cy = x + w // 2, y + h // 2 - 10
        scale = min(w, h) / 440
        if shape == "person":
            pygame.draw.circle(self.screen, tint, (cx, cy - int(110 * scale * 1.4)), int(34 * scale * 1.4))
            pygame.draw.polygon(
                self.screen,
                tint,
                [
                    (cx - int(70 * scale * 1.4), cy + int(120 * scale * 1.4)),
                    (cx - int(46 * scale * 1.4), cy - int(70 * scale * 1.4)),
                    (cx + int(46 * scale * 1.4), cy - int(70 * scale * 1.4)),
                    (cx + int(70 * scale * 1.4), cy + int(120 * scale * 1.4)),
                ],
            )
        else:
            r = int(min(w, h) * 0.22)
            pygame.draw.circle(self.screen, tint, (cx, cy), r)
            pygame.draw.circle(self.screen, tuple(min(255, v + 14) for v in tint), (cx, cy), r, 3)
        self.text(caption, "medium", "gray", (cx, y + h - 46), anchor="center")
        self.text(note, "small", "gray", (cx, y + h - 24), anchor="center")

    def detail_buttons(self, x, y, url, title, context):
        """Deux boutons standard : ouvrir sur Wowhead / envoyer à l'assistant (Hermes)."""
        if url:
            self.pill((x, y, 190, 32), "Ouvrir sur Wowhead", False, lambda u=url: self._open_url(u))
            x += 200
        self.pill((x, y, 210, 32), "Envoyer à Hermes", False, lambda: self.ask_assistant(title, context, url))

    def _draw_slot(self, pos, slot_id, label, item, size=None):
        size = size or self.SLOT
        rect = pygame.Rect(pos[0], pos[1], size, size)
        pygame.draw.rect(self.screen, (9, 9, 12), rect, border_radius=4)
        if not item:
            pygame.draw.rect(self.screen, (52, 52, 58), rect, 1, border_radius=4)
            self.text(
                self.fit(SLOT_SHORT.get(slot_id, label[:4]), "tiny", rect.w - 4),
                "tiny",
                (78, 78, 86),
                rect.center,
                anchor="center",
            )  # police plus large sous Linux : le libellé tient dans la case
            return
        quality = QUALITY_COLORS.get(item.get("quality", 1), (255, 255, 255))
        icon = self.icons.get(item["id"], size - 6)
        if icon:
            self.screen.blit(icon, (rect.x + 3, rect.y + 3))
        else:
            dark = tuple(int(v * 0.22) for v in quality)
            pygame.draw.rect(self.screen, dark, rect.inflate(-6, -6), border_radius=3)
            self.text((item.get("name") or label)[:2].upper(), "medium", quality, rect.center, anchor="center")
        pygame.draw.rect(self.screen, quality, rect, 2, border_radius=4)
        ilvl = item.get("ilvl")
        if ilvl:
            self.text(
                f"{int(ilvl)}",
                "tiny",
                (255, 255, 255),
                (rect.right - 4, rect.bottom - 3),
                anchor="bottomright",
                shadow=True,
            )
        self.tip(rect, lambda it=item: self._equipment_tip(it))
        self.link(rect, self.links.url_for(item))

    def _draw_stats(self, rect, c):
        x, y, w, _ = rect
        self.header((x, y, w, 28), "Niveau d'objet")
        pygame.draw.rect(self.screen, C["panel_alt"], (x, y + 32, w, 44), border_radius=4)
        self.text(f"{c.ilvl:g}", "title", "text", (x + w // 2, y + 54), anchor="center", shadow=True)

        y += 88
        label, value = c.primary_stat()
        self.header((x, y, w, 28), "Caractéristiques")
        y = self._stat_rows(
            x,
            y + 32,
            w,
            [
                (f"{label} :", f"{value}"),
                ("Endurance :", f"{c.get_stat('stamina')}"),
                ("Armure :", f"{c.armor}"),
            ],
        )

        y += 12
        self.header((x, y, w, 28), "Améliorations")
        rows = [("Coup critique :", f"{c.crit:g}%"), ("Hâte :", f"{c.haste:g}%"), ("Maîtrise :", f"{c.mastery:g}%")]
        if c.versatility:
            rows.append(("Polyvalence :", f"{c.versatility:g}%"))
        y = self._stat_rows(x, y + 32, w, rows)

        # état de l'équipement : la durabilité vient de l'infobulle exportée par l'addon
        items = [it for it in c.equipment.values() if it]
        worn = [(int(it.get("durability", 0)), int(it["maxDurability"])) for it in items if it.get("maxDurability")]
        y += 12
        self.header((x, y, w, 28), "Équipement")
        rows = [("Pièces équipées :", str(len(items)))]
        if worn:
            average = round(100 * sum(d for d, _ in worn) / max(1, sum(m for _, m in worn)))
            low = sum(1 for d, m in worn if d < 0.3 * m)
            rows.append(("Durabilité :", f"{average} %"))
            rows.append(("À réparer :", f"{low} pièce{'s' if low > 1 else ''}" if low else "rien"))
        else:
            rows.append(("Durabilité :", "pas encore lue"))
        self._stat_rows(x, y + 32, w, rows)

    def _stat_rows(self, x, y, w, rows):
        for i, (label, value) in enumerate(rows):
            if i % 2 == 0:
                pygame.draw.rect(self.screen, C["panel_alt"], (x, y, w, 24))
            self.text(label, "small", "label", (x + 8, y + 3))
            self.text(value, "small", "text", (x + w - 8, y + 3), anchor="topright")
            y += 24
        return y

    # ================================================================== infobulles
    def _equipment_tip(self, item):
        quality = QUALITY_COLORS.get(item.get("quality", 1), (255, 255, 255))
        rows = []
        for line in item.get("tooltip", []):
            rows.append(
                (
                    clean_wow_text(str(line.get("l", ""))),
                    hex_to_rgb(line.get("c")),
                    clean_wow_text(str(line.get("r", ""))),
                )
            )
        if not rows:  # pas d'infobulle exportée : résumé minimal
            rows.append((item.get("name", ""), quality, ""))
            if item.get("ilvl"):
                rows.append((f"Niveau d'objet {int(item['ilvl'])}", C["gold"], ""))
            if item.get("maxDurability"):
                rows.append(
                    (f"Durabilité : {int(item.get('durability', 0))} / {int(item['maxDurability'])}", C["text"], "")
                )
        url = self.links.url_for(item)
        return {"rows": rows, "border": quality, "footer": "Clic : ouvrir sur Wowhead" if url else ""}

    def _tip_clear_of_3d(self, tx, ty, width, height, mouse):
        """La vue 3D est une vraie fenêtre posée par-dessus : une infobulle dessinée dessous serait cachée.
        On la place donc de l'autre côté de la souris, sinon à côté de la vue 3D."""
        view = getattr(self, "_overlay_3d", None) if self.cur == "overlay" else self._embed
        if view is None:
            return tx
        view = pygame.Rect(view)
        if not view.colliderect((tx, ty, width, height)):
            return tx
        for x in (mouse[0] - width - 14, mouse[0] + 18, view.x - width - 6, view.right + 6):
            if 8 <= x <= self.W - width - 8 and not view.colliderect((x, ty, width, height)):
                return x
        return tx

    def _draw_tip(self, tip, mouse):
        if isinstance(tip, str):  # texte seul : une ligne (une infobulle mal formée ne doit pas tout arrêter)
            tip = {"rows": [(tip, C["light_gray"], "")]}
        max_w = 400
        font = self.fonts["small"]
        line_h = font.get_linesize() + 2
        rows = []
        for left, color, right in tip.get("rows", []):
            color = self.color(color)
            right = i18n.tr(right) if right else right
            right_w = font.size(right)[0] + 16 if right else 0
            for i, piece in enumerate(self.wrap(left, "small", max_w - right_w)):
                rows.append((piece, color, right if i == 0 else ""))
        footer = i18n.tr(tip.get("footer", ""))
        border = self.color(tip.get("border") or C["frame_hi"])

        width = 140
        for left, _, right in rows:
            width = max(width, font.size(left)[0] + (font.size(right)[0] + 24 if right else 0))
        width = min(width, max_w) + 20
        height = len(rows) * line_h + 16 + (line_h + 4 if footer else 0)

        tx, ty = mouse[0] + 18, mouse[1] + 14
        if tx + width > self.W - 8:
            tx = mouse[0] - width - 14
        if ty + height > self.H - 8:
            ty = self.H - height - 8
        tx, ty = max(8, tx), max(8, ty)
        tx = self._tip_clear_of_3d(tx, ty, width, height, mouse)

        box = pygame.Surface((width, height), pygame.SRCALPHA, 32)  # profondeur explicite (pilote sans affichage)
        pygame.draw.rect(box, (10, 10, 16, 238), (0, 0, width, height), border_radius=5)
        pygame.draw.rect(box, (*border, 255), (0, 0, width, height), 1, border_radius=5)
        self.screen.blit(box, (tx, ty))

        py = ty + 8
        for left, color, right in rows:
            self.screen.blit(font.render(left, True, color), (tx + 10, py))
            if right:
                surf = font.render(right, True, color)
                self.screen.blit(surf, (tx + width - 10 - surf.get_width(), py))
            py += line_h
        if footer:
            self.screen.blit(self.fonts["tiny"].render(footer, True, C["gray"]), (tx + 10, py + 4))

    # ================================================================== événements
    def _event_context(self, event):
        win = getattr(event, "window", None)
        if win is not None and self.overlay_win is not None and getattr(win, "id", None) == self.overlay_win.id:
            return "overlay"
        return "app"

    def handle_events(self, events):
        try:
            for event in events:
                if event.type == pygame.QUIT:
                    self.request_quit()
                    continue
                if event.type == getattr(pygame, "WINDOWCLOSE", -1):
                    # Dès que l'overlay a existé (même masqué), SDL gère deux fenêtres : la croix de la fenêtre
                    # principale n'envoie plus QUIT mais WINDOWCLOSE. Il faut donc quitter ici.
                    if self._event_context(event) == "overlay":
                        self.close_overlay()  # fermer l'overlay ne quitte pas l'application
                        continue
                    self.request_quit()
                    continue
                if event.type == getattr(pygame, "WINDOWFOCUSLOST", -1):
                    self._keys_down.clear()  # les relâchements de touches ne nous parviendront pas
                name = self._event_context(event)
                if name == "overlay":
                    if event.type == pygame.MOUSEMOTION or event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
                        self._ov_mouse = tuple(event.pos)
                elif event.type in (pygame.MOUSEMOTION, pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
                    self._app_mouse = tuple(event.pos)
                elif event.type == getattr(pygame, "WINDOWLEAVE", -1) and name == "overlay":
                    self._ov_mouse = None
                if event.type == getattr(pygame, "WINDOWLEAVE", -1):
                    if name == "overlay":
                        self._ov_mouse = None
                    else:
                        self._app_mouse = None
                    continue
                if event.type == getattr(pygame, "WINDOWENTER", -1):
                    continue
                self.use(name)
                if not self._handle_event(event):
                    self.request_quit()
                if self._quit_now:
                    return False
            return not self._quit_now
        finally:
            self.use("app")

    def _handle_event(self, event):
        if event.type == getattr(pygame, "WINDOWSIZECHANGED", -1):
            if self.cur == "app":
                self._on_resize(event.x, event.y)
            return True
        if self.cur == "app" and self._handle_tab_drag(event):
            return True
        if (
            self.cur == "app"
            and self.engine3d is not None
            and not self.modal
            and self._menu is None
            and self.engine3d.handle_event(event, self._engine_rect, self.mouse_pos())
        ):
            return True
        if (
            self.cur == "overlay"
            and getattr(self, "_engine_overlay", None) is not None
            and self._menu is None
            and self._engine_overlay.handle_event(event, getattr(self, "_engine_rect_ov", None), self.mouse_pos())
        ):
            return True
        in_menu = (
            self._menu is not None
            and self._menu["win"] == self.cur
            and hasattr(event, "pos")
            and self._menu["rect"].collidepoint(event.pos)
        )
        if (
            self.mode == "overlay"
            and self.manager
            and not self.modal
            and not in_menu
            and event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION, pygame.MOUSEBUTTONUP)
            and self.manager.on_event(event, self)
        ):
            return True

        if event.type == pygame.KEYUP:
            self._keys_down.discard(event.key)
            return True

        if getattr(self, "_hk_capture", None) and self._hotkey_capture_event(event):
            return True

        if event.type == pygame.DROPFILE and self.chat is not None:  # fichier glissé sur la fenêtre : joint à Hermes
            ok, text = self.chat.attach_file(event.file)
            self.notify(text, 6)
            return True

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 3:
            for rect, fn in reversed(self._buttons):
                if rect.collidepoint(event.pos) and hasattr(fn, "right"):
                    fn.right()
                    return True
            if not self._open_menu(event.pos):  # clic droit sur un champ : Couper / Copier / Coller
                hit = self._sel_hit(event.pos)
                if hit:  # clic droit sur un texte : copie la sélection (ou tout le texte)
                    self.copy_selection(hit[0])
            return True

        if event.type == pygame.KEYDOWN:
            repeated = event.key in self._keys_down
            self._keys_down.add(event.key)
            self._menu = None
            # la répétition ne sert qu'à l'édition d'un champ : jamais pour Échap / Entrée ni hors saisie
            if repeated and not (self.focus and event.key not in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER)):
                return True
            if self.focus:
                self._type(event)
                return True
            mods = getattr(event, "mod", 0) or 0
            if mods & pygame.KMOD_CTRL and not mods & pygame.KMOD_ALT and event.key in (pygame.K_c, pygame.K_a):
                if event.key == pygame.K_c and self._selection:
                    self.copy_selection(self._selection["key"])
                    return True
                hit = self._sel_hit(self.mouse_pos())
                if event.key == pygame.K_a and hit:
                    self.select_all_text(hit[0])
                    return True
            if self.modal:
                if self.modal.get("type") == "quit" and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.confirm_quit()
                elif event.key == pygame.K_ESCAPE:
                    self.close_modal()
                return True
            if event.key == pygame.K_ESCAPE:
                if self.mode == "overlay":
                    return True  # l'overlay ne se ferme pas avec Échap
                return False
            if self.mode == "overlay":
                return True
            shown = self.visible_tabs()
            if pygame.K_1 <= event.key <= pygame.K_9 and event.key - pygame.K_1 < len(shown):
                self._switch_tab(shown[event.key - pygame.K_1])
            elif event.key == pygame.K_0 and len(shown) >= 10:
                self._switch_tab(shown[9])

        elif event.type == pygame.MOUSEWHEEL:
            pos = self.mouse_pos()
            for rect, key, _ in reversed(self._scroll_regions):
                if rect.collidepoint(pos):
                    self.scroll[key] = max(0, self.scroll.get(key, 0) - event.y * 48)
                    break

        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.focus = None  # un clic ailleurs ferme la saisie (le champ la rouvre s'il est cliqué)
            self.select_all = None
            if not in_menu and self._start_scrollbar_drag(event.pos):
                self._menu = None
                return True
            self._selection, self._sel_drag = None, False
            for rect, fn in reversed(self._buttons):
                if rect.collidepoint(event.pos):
                    fn()
                    break
            else:
                hit = None if in_menu else self._sel_hit(event.pos)
                if hit:  # début d'une sélection de texte (glisser)
                    self._selection = {"key": hit[0], "a": hit[1], "b": hit[1]}
                    self._sel_drag = True
            self._menu = None  # tout clic referme le menu contextuel

        elif event.type == pygame.MOUSEMOTION and self._drag:
            self._drag_scrollbar(event.pos[1])

        elif event.type == pygame.MOUSEMOTION and self._sel_drag and self._selection:
            hit = self._sel_hit(event.pos, self._selection["key"])
            if hit:
                self._selection["b"] = hit[1]

        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self._drag = None
            self._sel_drag = False
        return True

    def _handle_tab_drag(self, event):
        """Ctrl + clic gauche maintenu sur un onglet, glisser, lâcher : l'onglet change de place."""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and pygame.key.get_mods() & pygame.KMOD_CTRL:
            for rect, tab in self._tab_rects:
                if rect.collidepoint(event.pos):
                    self._tab_drag = {"tab": tab, "x": event.pos[0]}
                    self._menu = None
                    return True
            return False
        if not self._tab_drag:
            return False
        if event.type == pygame.MOUSEMOTION:
            self._tab_drag["x"] = event.pos[0]
            return True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            place = self.tab_drop_index(event.pos[0])
            tab, self._tab_drag = self._tab_drag["tab"], None
            self.move_tab(tab, place)
            return True
        return False

    # ------------------------------------------------------------------ barres de défilement glissables
    def _start_scrollbar_drag(self, pos):
        for bar in reversed(self._scrollbars):
            if bar["hit"].collidepoint(pos):
                thumb = bar["thumb"]
                grab = pos[1] - thumb.y if thumb.collidepoint(pos) else thumb.h // 2  # clic dans la piste : on saute
                self._drag = {
                    "key": bar["key"],
                    "track": bar["track"],
                    "thumb_h": thumb.h,
                    "max": bar["max"],
                    "grab": grab,
                }
                self._drag_scrollbar(pos[1])
                return True
        return False

    def _drag_scrollbar(self, mouse_y):
        d = self._drag
        track_range = max(1, d["track"].h - d["thumb_h"])
        ratio = (mouse_y - d["grab"] - d["track"].y) / track_range
        self.scroll[d["key"]] = max(0, min(d["max"], int(ratio * d["max"])))

    def _type(self, event):
        key = self.focus
        text = self.inputs.get(key, "")
        caret = self._caret_pos(key)
        selected = self.select_all == key
        mods = getattr(event, "mod", 0) or 0
        # AltGr est vu comme Ctrl+Alt sous Windows : AltGr+0 (« @ » en AZERTY) n'est pas un raccourci
        ctrl = bool(mods & pygame.KMOD_CTRL) and not mods & pygame.KMOD_ALT
        shift = bool(mods & pygame.KMOD_SHIFT)
        k = event.key
        if k in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER):
            self.focus = None
            self.select_all = None
            callback = self.on_submit.get(key)
            if callback and k != pygame.K_ESCAPE:
                callback()
                if key == "chat_msg":
                    self.focus = key  # on garde la main sur le champ pour enchaîner les messages
        elif ctrl and k == pygame.K_a:
            self.edit_action("select_all", key)
        elif ctrl and k == pygame.K_c:
            self.edit_action("copy", key)
        elif ctrl and k == pygame.K_x:
            self.edit_action("cut", key)
        elif (ctrl and k == pygame.K_v) or (shift and k == pygame.K_INSERT):
            self.edit_action("paste", key)
        elif ctrl:
            pass  # autre raccourci Ctrl : ne rien écrire dans le champ
        elif k == pygame.K_BACKSPACE:
            if selected:
                self._set_input(key, "", 0)
            elif caret > 0:
                self._set_input(key, text[: caret - 1] + text[caret:], caret - 1)
        elif k == pygame.K_DELETE:
            if selected:
                self._set_input(key, "", 0)
            elif caret < len(text):
                self._set_input(key, text[:caret] + text[caret + 1 :], caret)
        elif k in (pygame.K_LEFT, pygame.K_HOME, pygame.K_RIGHT, pygame.K_END):
            if k == pygame.K_HOME or (selected and k == pygame.K_LEFT):
                caret = 0
            elif k == pygame.K_END or (selected and k == pygame.K_RIGHT):
                caret = len(text)
            else:
                caret += -1 if k == pygame.K_LEFT else 1
            self._caret = (key, max(0, min(caret, len(text))))
            self.select_all = None
        elif event.unicode and event.unicode.isprintable():
            if selected:
                text, caret = "", 0
            if len(text) < self._input_limit(key):
                self._set_input(key, text[:caret] + event.unicode + text[caret:], caret + len(event.unicode))

    # ================================================================== fenêtres modales
    def request_quit(self):
        """Croix de la fenêtre, Alt+F4 ou Échap : on demande confirmation ; seuls « Oui » et Entrée quittent.
        Windows envoie DEUX événements pour un seul clic sur la croix (WINDOWCLOSE puis QUIT) : une demande alors
        que la question est déjà posée est ignorée (elle valait « Oui » : l'appli se fermait aussitôt)."""
        previous = self.cur
        self.use("app")
        try:
            m = self.modal
            if m and m.get("type") == "quit":
                return
            self.focus = None
            self._menu = None
            remembered = self.settings.get("quit.close_terminal")
            self.modal = {"type": "quit", "previous": m, "close_terminal": remembered is True, "remember": True}
        finally:
            self.use(previous)

    def confirm_quit(self):
        """« Oui » ou Entrée dans la fenêtre « Quitter » : choix du terminal appliqué (et retenu si demandé)."""
        m = self.modal or {}
        if self.standalone_console and m.get("type") == "quit":
            close = bool(m.get("close_terminal"))
            self.settings.set("quit.close_terminal", close if m.get("remember") else None)
            self.settings.save()
            self.keep_terminal = not close
        self._quit_now = True

    def close_modal(self):
        m = self.modal
        if m and m.get("type") == "quit" and m.get("previous"):
            self.modal = m["previous"]  # « Non » : on retrouve la fenêtre qui était ouverte
            return
        self.modal = None
        self.focus = None

    def ask_assistant(self, title, context, url="", suggestions=None, prefill=""):
        """Ouvre la fenêtre d'envoi à l'assistant (Hermes) avec le contexte fourni (quête, objet, ensemble...)."""
        self.modal = {
            "type": "compose",
            "title": title,
            "context": context,
            "url": url,
            "suggestions": suggestions
            or ["Explique-moi ça simplement.", "Comment l'obtenir ou le faire ?", "Que me conseilles-tu ?"],
            "stage": "input",
            "job": None,
            "answer": "",
            "error": "",
        }
        self.inputs["llm_msg"] = prefill
        self.on_submit["llm_msg"] = self._modal_send
        self.focus = "llm_msg"
        self.scroll.pop("llm_answer", None)

    def _modal_send(self):
        m = self.modal
        if not m or m["type"] != "compose" or m["stage"] != "input":
            return
        message = self.inputs.get("llm_msg", "").strip() or "Explique-moi et guide-moi."
        if not self.llm or not self.llm.is_configured():
            m["stage"], m["error"] = (
                "answer",
                (
                    "Assistant non configuré : ouvrez les Paramètres généraux "
                    "(onglet Personnage) pour choisir l'endpoint API ou l'exécutable."
                ),
            )
            return
        images = self.vision.payload() if self.vision else []
        note = "\n".join(n for n in (features.version_note(), features.coach_note()) if n)
        m["job"] = self.llm.ask(
            f"{m['context']}\n\n" + (f"{note}\n\n" if note else "") + f"Question : {message}" + i18n.answer_note(),
            images,
        )
        if self.vision:
            self.vision.clear()
        m["stage"] = "wait"

    def _draw_modal(self):
        if self.mode != "overlay":  # en overlay, un voile noir cacherait la transparence
            dim = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
            dim.fill((0, 0, 0, 175))
            self.screen.blit(dim, (0, 0))
        self.click(pygame.Rect(0, 0, self.W, self.H), lambda: None)  # les clics hors de la fenêtre sont ignorés
        if self.modal["type"] == "quit":
            self._draw_quit()
        elif self.modal["type"] == "compose":
            self._draw_compose(self.modal)
        elif self.modal["type"] == "characters":
            self._draw_characters(self.modal)
        elif self.modal["type"] == "guide":
            import guide

            guide.draw(self, self.modal)
        else:
            self._draw_settings(self.modal)

    def _check(self, rect, label, checked, on_click):
        """Case à cocher : un carré (plein si coché) et son libellé, cliquables ensemble."""
        box = pygame.Rect(rect[0], rect[1] + 2, 18, 18)
        pygame.draw.rect(self.screen, (20, 18, 14), box, border_radius=3)
        pygame.draw.rect(self.screen, C["gold"], box, 2, border_radius=3)
        if checked:
            pygame.draw.rect(self.screen, C["gold"], box.inflate(-8, -8), border_radius=2)
        self.text(label, "small", "text", (box.right + 10, rect[1] + 1))
        self.click(pygame.Rect(rect), on_click)

    def _draw_quit(self):
        m = self.modal
        extra = 74 if self.standalone_console else 0
        w, h = 460, 190 + extra
        rect = pygame.Rect((self.W - w) // 2, (self.H - h) // 2, w, h)
        self.frame(rect, "WoW Assistant")
        self.text("Quitter WoW Assistant ?", "large", "gold", (rect.centerx, rect.y + 62), anchor="center", shadow=True)
        self.text("Entrée : oui  —  Échap : non", "tiny", "gray", (rect.centerx, rect.y + 92), anchor="center")
        if self.standalone_console:
            cx = rect.x + 70
            self._check(
                (cx, rect.y + 116, w - 140, 24),
                "Fermer aussi le terminal",
                m.get("close_terminal"),
                lambda: m.update(close_terminal=not m.get("close_terminal")),
            )
            self._check(
                (cx, rect.y + 146, w - 140, 24),
                "Se souvenir du choix",
                m.get("remember"),
                lambda: m.update(remember=not m.get("remember")),
            )
        by = rect.bottom - 62
        self.pill((rect.centerx - 140, by, 130, 38), "Oui", True, self.confirm_quit)
        self.pill((rect.centerx + 10, by, 130, 38), "Non", False, self.close_modal)

    def _draw_compose(self, m):
        w, h = 960, 640
        rect = pygame.Rect((self.W - w) // 2, (self.H - h) // 2, w, h)
        self.frame(rect, "Assistant — Hermes")
        x, y = rect.x + 24, rect.y + 50
        self.text(self.fit(m["title"], "large", w - 48), "large", "gold", (x, y), shadow=True)

        if m["stage"] == "wait" and m["job"].done:
            m["answer"], m["error"], m["stage"] = m["job"].text, m["job"].error, "answer"
            self.scroll.pop("llm_answer", None)
            if not m["error"] and "speak" in self.actions:
                self.actions["speak"](m["answer"])

        if m["stage"] == "answer":
            area = pygame.Rect(x, y + 44, w - 48, h - 190)
            pygame.draw.rect(self.screen, (10, 10, 14), area, border_radius=5)
            lines = []
            body = m["error"] or m["answer"]
            for paragraph in body.split("\n"):
                lines += self.wrap(paragraph, "small", area.w - 40) if paragraph.strip() else [""]
            top = self.scroll_begin("llm_answer", area.inflate(-8, -8), len(lines) * 22 + 16)
            for i, line in enumerate(lines):
                ry = top + 8 + i * 22
                if area.y - 22 < ry < area.bottom:
                    self.text(line, "small", "red" if m["error"] else "text", (area.x + 14, ry))
            self.scroll_end()
            by = rect.bottom - 64
            self.pill(
                (x, by, 190, 36), "Nouvelle question", False, lambda: m.update(stage="input", answer="", error="")
            )
            self.pill((x + 200, by, 120, 36), "Fermer", False, self.close_modal)
            return

        # --- contexte envoyé
        self.text("Contexte joint à votre message", "small", "label", (x, y + 44))
        box = pygame.Rect(x, y + 68, w - 48, 170)
        pygame.draw.rect(self.screen, (10, 10, 14), box, border_radius=5)
        pygame.draw.rect(self.screen, C["frame"], box, 1, border_radius=5)
        lines = []
        for paragraph in m["context"].split("\n"):
            lines += self.wrap(paragraph, "small", box.w - 28) if paragraph.strip() else [""]
        for i, line in enumerate(lines[:7]):
            self.text(self.fit(line, "small", box.w - 28), "small", "light_gray", (box.x + 14, box.y + 8 + i * 22))
        if len(lines) > 7:
            self.text(f"… (+{len(lines) - 7} lignes)", "small", "gray", (box.x + 14, box.bottom - 24))

        if m["stage"] == "wait":
            dots = "." * (1 + (pygame.time.get_ticks() // 400) % 3)
            self.text("Réflexion en cours" + dots, "large", "gold", (rect.centerx, rect.centery + 80), anchor="center")
            self.text(
                "(l'assistant peut mettre plusieurs secondes à répondre)",
                "small",
                "gray",
                (rect.centerx, rect.centery + 116),
                anchor="center",
            )
            self.pill((x, rect.bottom - 64, 120, 36), "Annuler", False, self.close_modal)
            return

        # --- saisie du message
        py = y + 256
        px = x
        for suggestion in m["suggestions"]:
            pw = self.width(suggestion, "small") + 26
            if px + pw > rect.right - 24:
                px, py = x, py + 34
            self.pill(
                (px, py, pw, 28),
                suggestion,
                False,
                lambda t=suggestion: (self.inputs.update(llm_msg=t), setattr(self, "focus", "llm_msg")),
            )
            px += pw + 8
        self.input_box((x, py + 42, w - 48, 40), "llm_msg", "Votre message (Entrée pour envoyer)…")
        info = self.llm.describe() if self.llm else "Assistant non configuré"
        self.text(self.fit("Assistant : " + info, "small", w - 48), "small", "gray", (x, py + 92))
        if self.voice and self.voice.status == "listening":
            self.text("● J'écoute…", "small", "red", (rect.right - 24, py + 92), anchor="topright")
        self.draw_attachments(x, py + 118, w - 48)
        by = rect.bottom - 64
        self.pill((x, by, 160, 36), "Envoyer", True, self._modal_send)
        self.pill((x + 170, by, 120, 36), "Annuler", False, self.close_modal)
        self.pill(
            (x + 300, by, 150, 36),
            "Capture",
            False,
            lambda: self.actions["capture"]() if "capture" in self.actions else None,
        )
        self.pill((x + 460, by, 190, 36), "Message vocal", False, self._modal_voice)

    def _modal_voice(self):
        """Enregistre une phrase (arrêt au silence) et la transcrit. Le résultat s'affiche dans le champ de message
        (fenêtre d'envoi) ou dans l'état du test (réglages)."""
        if not self.voice:
            self.notify("Module vocal indisponible")
            return
        m = self.modal
        if m and m["type"] == "settings":
            m["status"], m["status_ok"] = "", True
        if not self.voice.record_once():
            if m and m["type"] == "settings":
                m["status"], m["status_ok"] = self.voice.error or "Micro indisponible", False
            else:
                self.notify(self.voice.error or "Micro indisponible", 7)
        else:
            self.focus = None

    # ------------------------------------------------------------------ paramètres généraux
    _SETTINGS_FIELDS = (
        ("set_endpoint", "llm.endpoint"),
        ("set_model", "llm.model"),
        ("set_key", "llm.api_key"),
        ("set_exe", "llm.exe_path"),
        ("set_args", "llm.exe_args"),
        ("set_system", "llm.system_prompt"),
        ("set_hk_overlay", "overlay.hotkeys.overlay"),
        ("set_hk_lock", "overlay.hotkeys.lock"),
        ("set_hk_focus", "overlay.hotkeys.focus"),
        ("set_hk_capture", "overlay.hotkeys.capture"),
        ("set_v_ptt", "voice.ptt_key"),
        ("set_v_stt_endpoint", "voice.stt.endpoint"),
        ("set_v_stt_model", "voice.stt.model"),
        ("set_v_stt_key", "voice.stt.api_key"),
        ("set_v_stt_exe", "voice.stt.exe"),
        ("set_v_stt_args", "voice.stt.args"),
        ("set_v_stt_lang", "voice.stt.language"),
        ("set_v_stt_vocab", "voice.stt.vocabulary"),
        ("set_v_tts_exe", "voice.tts.piper_exe"),
        ("set_v_tts_model", "voice.tts.piper_model"),
        ("set_v_tts_hub", "voice.tts.hub_url"),
        ("set_v_tts_hubvoice", "voice.tts.hub_voice"),
        ("set_w_openwebui", "web.openwebui_url"),
        ("set_w_video", "web.video_url"),
        ("set_w_allowed", "web.allowed_hosts"),
    )

    def open_settings(self, page="llm"):
        if not self.settings:
            self.notify("Réglages indisponibles")
            return
        for key, path in self._SETTINGS_FIELDS:
            self.inputs[key] = str(self.settings.get(path, ""))
        self.modal = {
            "type": "settings",
            "page": page,
            "mode": self.settings.get("llm.mode", "api"),
            "icons": bool(self.settings.get("online_icons", True)),
            "models": [],
            "status": "",
            "status_ok": True,
            "bg": None,
            "test": None,
            "found": None,
            "scan": None,
            "checks": [],
            "chk_path": None,
            "chk_at": 0.0,
            "devices": None,
            "dev_error": "",
            "monitors": overlay_win.list_monitors(),
        }
        self.inputs["set_game_path"] = str(self.settings.get("game.path", "") or WoWConfig.WOW_PATH)
        self.focus = None

    def _clear_key(self, input_key, path):
        """Efface une clé API du champ ET de settings.json, tout de suite (sans attendre « Enregistrer »)."""
        had_key = bool(self.inputs.get(input_key) or self.settings.get(path, ""))
        self.inputs[input_key] = ""
        self.settings.set(path, "")
        self.settings.save()
        self.focus = None
        self.notify("Clé API effacée de settings.json" if had_key else "Aucune clé API enregistrée")

    def _clear_key_button(self, rect, input_key, path):
        """Petit bouton « × » à droite d'un champ de clé API : supprime la clé du fichier de réglages."""
        rect = pygame.Rect(rect)
        present = bool(self.inputs.get(input_key) or self.settings.get(path, ""))
        self.pill(rect, "×", present, lambda: self._clear_key(input_key, path))
        self.tip(rect, {"rows": [("Effacer la clé API (du champ et de settings.json)", "text", "")]})

    def _apply_settings_inputs(self, save):
        m = self.modal
        for key, path in self._SETTINGS_FIELDS:
            value = self.inputs.get(key, "")
            self.settings.set(path, value if key == "set_system" else value.strip())
        self.settings.set("llm.mode", m["mode"])
        self.settings.set("online_icons", m["icons"])
        self.icons.enabled = m["icons"]
        if "bn_id" in self.inputs:  # identifiants Battle.net (page Jeu) : « Enregistrer » du bas les garde aussi
            self.settings.set("bnet.client_id", self.inputs.get("bn_id", "").strip())
            self.settings.set("bnet.client_secret", self.inputs.get("bn_secret", "").strip())
        if save:
            ok = self.settings.save()
            m["status"], m["status_ok"] = (
                ("Réglages enregistrés." if ok else "Impossible d'enregistrer settings.json"),
                ok,
            )
            if "settings_changed" in self.actions:
                self.actions["settings_changed"]()

    def _move_app_to(self, index):
        """Place la fenêtre principale sur l'écran choisi (et mémorise le choix)."""
        monitors = overlay_win.list_monitors()
        if index >= len(monitors):
            return
        mx, my, mw, mh = monitors[index]
        self.move_app((mx + max(0, (mw - self.W) // 2), my + max(0, (mh - self.H) // 2)))
        self.settings.set("overlay.app_monitor", index)
        self.settings.save()

    def _toggle_setting(self, path):
        """Interrupteur appliqué tout de suite (et enregistré)."""
        self.settings.set(path, not self.settings.get(path, False))
        self.settings.save()
        if "settings_changed" in self.actions:
            self.actions["settings_changed"]()

    def _set_setting(self, path, value):
        self.settings.set(path, value)
        self.settings.save()
        if "settings_changed" in self.actions:
            self.actions["settings_changed"]()

    def _load_models(self):
        """Modèles de tous les serveurs actifs (liste « Serveurs enregistrés » + endpoint en cours) : chaque
        modèle garde son serveur, le choisir sélectionne aussi le serveur."""
        m = self.modal
        self._apply_settings_inputs(False)
        m["bg"] = {"done": False, "models": [], "error": ""}
        job = m["bg"]
        servers = enabled_servers(self.settings, self.inputs.get("set_endpoint", ""), self.inputs.get("set_key", ""))

        def work():
            errors = []
            for server in servers:
                names, error = list_models_at(server["url"], server["api_key"])
                job["models"] += [(name, server["url"], server["api_key"]) for name in names]
                job.setdefault("providers", {})[server["url"]] = server["provider"]
                if error and not names:
                    errors.append(f"{server['url']} : {error}")
            job["error"] = " ; ".join(errors) or ("aucun serveur actif" if not servers else "")
            job["done"] = True

        threading.Thread(target=work, daemon=True).start()
        m["status"], m["status_ok"] = "Recherche des modèles…", True

    def _test_llm(self):
        m = self.modal
        self._apply_settings_inputs(False)
        m["test"] = self.llm.ask("Réponds uniquement par le mot : OK")
        m["status"], m["status_ok"] = "Test en cours…", True

    def _draw_settings(self, m):
        w, h = 960, 780
        rect = pygame.Rect((self.W - w) // 2, max(0, (self.H - h) // 2), w, min(h, self.H))
        self.frame(rect, "Paramètres généraux")
        x, y = rect.x + 24, rect.y + 48
        px = x
        for key, label in (
            ("game", "Jeu"),
            ("llm", "Assistant IA"),
            ("overlay", "Interface"),
            ("widgets", "Widgets"),
            ("focus", "Mode Focus"),
            ("voice", "Voix"),
            ("vision", "Vision"),
            ("web", "Web"),
        ):
            self.pill((px, y, 108, 30), label, m["page"] == key, lambda k=key: m.update(page=k))
            px += 113
        y += 46

        # résultats des tâches de fond (liste de modèles, test)
        if m["bg"] and m["bg"]["done"]:
            job, m["bg"] = m["bg"], None
            m["models"] = job["models"]
            m["providers"] = job.get("providers", {})
            hosts = len({url for _name, url, _key in job["models"]})
            m["status"], m["status_ok"] = (
                (
                    (
                        f"{len(job['models'])} modèle(s) trouvé(s) sur {hosts} serveur(s)."
                        + (f"  Injoignable : {job['error']}" if job["error"] else "")
                    )
                    if job["models"]
                    else f"Aucun modèle : {job['error']}"
                ),
                bool(job["models"]),
            )
        if m["test"] and m["test"].done:
            job, m["test"] = m["test"], None
            m["status"], m["status_ok"] = (
                (f"Réponse reçue : {job.text[:80]}" if not job.error else f"Échec : {job.error[:120]}"),
                not job.error,
            )

        by = rect.bottom - 62
        body = pygame.Rect(rect.x + 12, y - 4, rect.w - 24, by - 12 - (y - 4))
        key = "settings_" + m["page"]
        top = self.scroll_begin(key, body, m.setdefault("heights", {}).get(key, body.h))
        self._track_y = 0
        {
            "game": self._settings_game,
            "llm": self._settings_llm,
            "overlay": self._settings_overlay,
            "widgets": self._settings_widgets,
            "focus": self._settings_focus,
            "voice": self._settings_voice,
            "vision": self._settings_vision,
            "web": self._settings_web,
        }[m["page"]](m, x, top + 4, rect)
        m["heights"][key] = int(self._track_y - top + 16)
        self._track_y = None
        self.scroll_end()

        self.pill((x, by, 180, 36), "Enregistrer", True, lambda: self._apply_settings_inputs(True))
        self.pill((x + 190, by, 120, 36), "Fermer", False, self.close_modal)
        footer = "settings.json (clé API stockée en clair sur ce PC)"
        if m["page"] != "llm" and m["status"]:
            # le message s'arrête avant la mention de droite : il est abrégé au lieu de la chevaucher
            room = rect.right - 24 - self.fonts["tiny"].size(self._glyphs(footer))[0] - 16 - (x + 330)
            self.text(
                self.fit(m["status"], "small", max(60, room)),
                "small",
                "green" if m["status_ok"] else "red",
                (x + 330, by + 10),
            )
        self.text(footer, "tiny", "gray", (rect.right - 24, by + 12), anchor="topright")

    def _field(self, x, y, label, key, placeholder, label_w, field_w, mask=False):
        self.text(label, "small", "label", (x, y + 8))
        self.input_box((x + label_w, y, field_w, 34), key, placeholder, mask=mask)
        return y + 52

    # ------------------------------------------------------------------ raccourcis : capture par appui
    def _hotkey_field(self, x, y, label, key, default, label_w=230):
        """Raccourci choisi en appuyant sur la touche (ou le bouton de souris) : rien à écrire à la main."""
        self.text(label, "small", "label", (x, y + 8))
        rect = pygame.Rect(x + label_w, y, 300, 34)
        waiting = getattr(self, "_hk_capture", None) == key
        value = self.inputs.get(key, "")
        shown = "Appuie sur une touche… (Échap : annuler)" if waiting else (value or f"aucun  (défaut {default})")
        self.pill(
            rect, shown, waiting, lambda: self._start_hotkey_capture(key), font="small" if not waiting else "tiny"
        )
        self.tip(
            rect,
            {
                "rows": [
                    ("Clique, puis appuie sur la touche voulue, avec Ctrl / Alt / Maj au besoin.", C["light_gray"], ""),
                    ("Toutes les touches (Arrêt défil, Pause, pavé numérique…) et les boutons", C["gray"], ""),
                    ("de souris du milieu, 4 et 5 sont acceptés.", C["gray"], ""),
                ]
            },
        )
        clear = pygame.Rect(rect.right + 8, y, 38, 34)
        self.pill(clear, "×", bool(value), lambda: self.inputs.__setitem__(key, ""))
        self.tip(clear, {"rows": [("Retirer ce raccourci", C["light_gray"], "")]})
        return y + 52

    def _start_hotkey_capture(self, key):
        self.focus = None
        self._hk_capture = key

    # touches de pygame -> noms compris par hotkeys.parse_hotkey et voice.ptt_keys
    _HK_NAMES = {
        "scroll lock": "ScrollLock",
        "pause": "Pause",
        "break": "Pause",
        "print screen": "PrintScreen",
        "insert": "Insert",
        "delete": "Delete",
        "home": "Home",
        "end": "End",
        "page up": "PageUp",
        "page down": "PageDown",
        "space": "Space",
        "tab": "Tab",
        "return": "Enter",
        "enter": "Enter",
        "backspace": "Backspace",
        "caps lock": "CapsLock",
        "up": "Up",
        "down": "Down",
        "left": "Left",
        "right": "Right",
        "[+]": "NumPlus",
        "[-]": "NumMinus",
        "[*]": "NumMul",
        "[/]": "NumDiv",
        "[.]": "NumDel",
        "keypad +": "NumPlus",
        "keypad -": "NumMinus",
        "keypad *": "NumMul",
        "keypad /": "NumDiv",
        "keypad .": "NumDel",
    }
    _HK_MODIFIERS = {
        "left ctrl",
        "right ctrl",
        "left shift",
        "right shift",
        "left alt",
        "right alt",
        "left meta",
        "right meta",
        "left gui",
        "right gui",
        "alt gr",
        "mode",
    }

    def hotkey_name(self, key, mod):
        """Nom d'un raccourci (« Ctrl+Alt+H », « ScrollLock », « Num5 ») ; None pour une touche de modification
        seule."""
        name = pygame.key.name(key).lower()
        if name in self._HK_MODIFIERS or not name:
            return None
        if name.startswith("keypad ") and name[7:].isdigit():
            base = "Num" + name[7:]
        elif name.startswith("[") and name.endswith("]") and name[1:-1].isdigit():
            base = "Num" + name[1:-1]
        elif name in self._HK_NAMES:
            base = self._HK_NAMES[name]
        elif name.startswith("f") and name[1:].isdigit():
            base = name.upper()
        elif len(name) == 1 and name.isalnum():
            base = name.upper()
        else:
            return None
        parts = [
            label
            for flag, label in ((pygame.KMOD_CTRL, "Ctrl"), (pygame.KMOD_ALT, "Alt"), (pygame.KMOD_SHIFT, "Shift"))
            if mod & flag
        ]
        return "+".join(parts + [base])

    def _hotkey_capture_event(self, event):
        """Pendant la capture d'un raccourci : la touche ou le bouton de souris appuyé devient le raccourci."""
        key = self._hk_capture
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self._hk_capture = None
                return True
            name = self.hotkey_name(event.key, event.mod)
            if name:
                self.inputs[key] = name
                self._hk_capture = None
            elif pygame.key.name(event.key).lower() not in self._HK_MODIFIERS:
                self.notify("Touche non prise en charge : choisis-en une autre")
            return True
        if event.type == pygame.MOUSEBUTTONDOWN:
            mouse = {2: "Mouse3", 6: "Mouse4", 7: "Mouse5", 8: "Mouse4", 9: "Mouse5"}.get(event.button)
            if mouse:
                parts = [
                    label
                    for flag, label in (
                        (pygame.KMOD_CTRL, "Ctrl"),
                        (pygame.KMOD_ALT, "Alt"),
                        (pygame.KMOD_SHIFT, "Shift"),
                    )
                    if pygame.key.get_mods() & flag
                ]
                self.inputs[key] = "+".join(parts + [mouse])
                self._hk_capture = None
                return True
            if event.button in (1, 3):  # clic ailleurs : fin de la capture, le clic suit son cours
                self._hk_capture = None
            return False
        return False

    def _toggle_row(self, x, y, label, path, width=520):
        value = bool(self.settings.get(path, False))
        self.pill(
            (x, y, width, 32),
            f"{label} : " + ("oui" if value else "non"),
            value,
            lambda p=path: self._toggle_setting(p),
        )
        return y + 50

    def _settings_icons(self, m, x, y, rect):
        """Source des icônes : fichiers du jeu installé d'abord, Wowhead seulement en secours (désactivable)."""
        self.text("Langue", "small", "label", (x, y + 8))
        lang_x = x + 190
        for code, name in i18n.LANGUAGES.items():
            self.pill((lang_x, y, 130, 32), name, i18n.language() == code, lambda c=code: self.set_language(c))
            lang_x += 140
        y += 52
        local = bool(self.icons.local_ready()) if self.icons is not None else False
        self.text("Icônes", "small", "label", (x, y + 8))
        game = pygame.Rect(x + 190, y, 300, 32)
        self.pill(game, "Icônes du jeu (fichiers locaux)", local, lambda: None, state=local)
        self.tip(
            game,
            {
                "rows": [
                    (
                        "Lues dans les tables et fichiers du jeu installé, pour la version du personnage.",
                        C["light_gray"],
                        "",
                    ),
                    (
                        "Toujours utilisées en premier."
                        if local
                        else "Indisponibles : dossier du jeu introuvable ou définitions des tables pas encore "
                        "téléchargées.",
                        C["gray"],
                        "",
                    ),
                ]
            },
        )
        web = pygame.Rect(x + 500, y, 330, 32)
        self.pill(
            web,
            "Wowhead en secours : " + ("oui" if m["icons"] else "non"),
            m["icons"],
            lambda: m.update(icons=not m["icons"]),
        )
        self.tip(
            web,
            {
                "rows": [
                    (
                        "Seulement pour ce que le jeu installé n'a pas (contenu récent, autre version).",
                        C["light_gray"],
                        "",
                    ),
                    ("Non : aucune requête vers Wowhead (icônes déjà en cache conservées).", C["gray"], ""),
                ]
            },
        )
        return y + 52

    # ------------------------------------------------------------------ page « Jeu »
    def _game_apply(self, path=None):
        """Applique le dossier du jeu tout de suite (sans redémarrer) et l'enregistre."""
        m = self.modal
        path = (path if path is not None else self.inputs.get("set_game_path", "")).strip()
        retail = WoWConfig.normalize_path(path)
        if not retail:
            m["status"], m["status_ok"] = "Dossier invalide : il doit contenir WTF (ou Interface).", False
            return
        self.inputs["set_game_path"] = retail
        self.settings.set("game.path", retail)
        self.settings.save()
        if "game_path_changed" in self.actions:
            self.actions["game_path_changed"](retail)
        m["chk_path"] = None
        m["status"], m["status_ok"] = "Dossier du jeu appliqué.", True

    def _game_scan(self):
        m = self.modal
        job = {"done": False, "paths": []}
        m["scan"] = job
        m["status"], m["status_ok"] = "Recherche de World of Warcraft sur les disques…", True

        def work():
            try:
                job["paths"] = WoWConfig.detect_installs()
            finally:
                job["done"] = True

        threading.Thread(target=work, daemon=True).start()

    def _game_browse(self):
        m = self.modal

        def work():
            try:
                import tkinter
                from tkinter import filedialog

                root = tkinter.Tk()
                root.withdraw()
                root.attributes("-topmost", True)
                chosen = filedialog.askdirectory(title="Dossier de World of Warcraft (ou _retail_)")
                root.destroy()
                if chosen:
                    m["picked"] = chosen
            except Exception as e:
                m["status"], m["status_ok"] = (
                    f"Sélecteur de dossier indisponible ({e}) : colle le chemin dans le champ.",
                    False,
                )

        threading.Thread(target=work, daemon=True).start()

    def _game_install_addons(self):
        """Copie HermesAssistant, AetherQuest et Orihime dans chaque version du jeu (fichiers changés seulement)."""
        m = self.modal
        job = {"done": False, "result": ("", True)}
        m["addons_job"] = job

        def work():
            try:
                import addon_install

                roots = addon_install.addon_roots(WoWConfig.WOW_PATH)
                if not roots:
                    job["result"] = ("Aucun dossier Interface/AddOns : choisis d'abord le dossier du jeu.", False)
                    return
                steps = addon_install.install(roots)
                errors = [e for s in steps for e in s["errors"]]
                copied = sum(len(s["written"]) for s in steps)
                versions = len(roots)
                if errors:
                    job["result"] = (f"{len(errors)} erreur(s) : {errors[0]}", False)
                elif copied:
                    job["result"] = (
                        f"{copied} fichier(s) copié(s) dans {versions} version(s) du jeu ; en jeu : /reload",
                        True,
                    )
                else:
                    job["result"] = (f"Addons déjà à jour dans {versions} version(s) du jeu.", True)
            except Exception as e:
                job["result"] = (f"Copie impossible : {e}", False)
            finally:
                m["chk_path"] = None  # les vérifications au-dessus sont refaites tout de suite
                job["done"] = True

        threading.Thread(target=work, daemon=True).start()

    def _report_problem(self):
        """Copie un brouillon de signalement (versions seulement) et ouvre le formulaire des Issues GitHub."""
        import addon_install
        import report

        text = report.draft(addon_install.addon_roots(WoWConfig.WOW_PATH), i18n.language())
        try:
            clipboard.set_text(text)
            self.modal["report_msg"] = ("Brouillon copié : relis-le et colle-le dans le formulaire.", True)
        except Exception as e:
            self.modal["report_msg"] = (f"Copie impossible : {e}", False)
        webbrowser.open(report.ISSUES_URL)

    def _export_quests(self):
        """Écrit le fichier anonymisé de la base apprise d'Aether Quest et ouvre son dossier ; rien n'est envoyé."""
        import addon_install
        import quest_export
        import report

        try:
            dirs = quest_export.game_dirs_of(addon_install.addon_roots(WoWConfig.WOW_PATH))
            path, data = quest_export.write(dirs, app_version=report.app_version())
            self.modal["quests_msg"] = (quest_export.summary(data) + " : relis le fichier avant de l'envoyer.", True)
            if hasattr(os, "startfile"):
                os.startfile(os.path.dirname(path))  # noqa: S606 (ouvre le dossier dans l'Explorateur)
        except Exception as e:
            self.modal["quests_msg"] = (f"Export impossible : {e}", False)

    def _export_maps(self):
        """Dessine les cartes du Cartographe (trajets enregistrés en jeu) en SVG et ouvre leur dossier."""
        import addon_install
        import carto_export
        import quest_export

        try:
            dirs = quest_export.game_dirs_of(addon_install.addon_roots(WoWConfig.WOW_PATH))
            folder, count = carto_export.write(dirs)
            self.modal["maps_msg"] = (carto_export.summary(count), count > 0)
            if count and hasattr(os, "startfile"):
                os.startfile(folder)  # noqa: S606 (ouvre le dossier dans l'Explorateur)
        except Exception as e:
            self.modal["maps_msg"] = (f"Export impossible : {e}", False)

    def _settings_game(self, m, x, y, rect):
        self.text("Jeu : emplacement de World of Warcraft", "medium", "gold", (x, y), shadow=True)
        import guide

        self.pill((x + rect.w - 48 - 240, y - 4, 240, 32), "Guide de démarrage", False, lambda: guide.open_guide(self))
        y += 34
        for line in (
            "Choisis le dossier « _retail_ » (celui qui contient WTF et Interface). Le dossier du jeu ou même",
            "WTF/Account est accepté : l'appli retrouve _retail_. Le changement est appliqué tout de suite.",
        ):
            self.text(line, "small", "gray", (x, y))
            y += 22
        y += 8
        if m.get("picked"):
            self.inputs["set_game_path"] = m.pop("picked")
            self._game_apply()
        if m["scan"] and m["scan"]["done"]:
            job, m["scan"] = m["scan"], None
            m["found"] = job["paths"]
            m["status"], m["status_ok"] = (
                (
                    f"{len(job['paths'])} installation(s) trouvée(s)."
                    if job["paths"]
                    else "Aucune installation trouvée : utilise Parcourir ou colle le chemin."
                ),
                bool(job["paths"]),
            )
        self.text("Dossier _retail_", "small", "label", (x, y + 8))
        self.input_box((x + 150, y, rect.w - 48 - 150, 34), "set_game_path", "F:/World of Warcraft/_retail_")
        y += 46
        self.pill((x, y, 170, 32), "Appliquer", True, self._game_apply)
        self.pill((x + 180, y, 170, 32), "Parcourir…", False, self._game_browse)
        self.pill((x + 360, y, 230, 32), "Détecter automatiquement", False, self._game_scan)
        y += 58
        if m["found"] is not None:
            self.text("Installations détectées (clique pour choisir) :", "small", "label", (x, y))
            y += 24
            for path in m["found"][:5]:
                self.pill(
                    (x, y, rect.w - 48, 28),
                    path,
                    WoWConfig.normalize_path(self.inputs.get("set_game_path", "")) == path,
                    lambda p=path: self._game_apply(p),
                    font="tiny",
                )
                y += 32
            if not m["found"]:
                self.text("Rien trouvé.", "small", "gray", (x, y))
                y += 24
            y += 6
        # vérifications (mises en cache : on ne scanne pas le disque à chaque image)
        typed = self.inputs.get("set_game_path", "")
        if m["chk_path"] != typed or time.time() - m["chk_at"] > 4:
            m["chk_path"], m["chk_at"] = typed, time.time()
            m["checks"] = WoWConfig.inspect_path(typed)
        self.text("Vérifications", "medium", "gold", (x, y), shadow=True)
        y += 32
        for label, ok, detail in m["checks"]:
            pygame.draw.circle(self.screen, C["green"] if ok else C["red"], (x + 8, y + 10), 6)
            self.text(label, "small", "text", (x + 24, y))
            self.text(self.fit(detail, "small", rect.w - 48 - 280), "small", "gray" if ok else "orange", (x + 270, y))
            y += 26
        y += 6
        job = m.get("addons_job")
        busy = bool(job and not job["done"])
        self.pill(
            (x, y, 340, 32),
            "Installer / mettre à jour les addons",
            False,
            (lambda: None) if busy else self._game_install_addons,
        )
        if job:
            text, ok = ("Copie en cours…", True) if busy else job["result"]
            self.text(
                self.fit(text, "small", rect.w - 48 - 352), "small", "green" if ok else "orange", (x + 352, y + 6)
            )
        y += 40
        self.pill((x, y, 340, 32), "Signaler un problème", False, self._report_problem)
        if m.get("report_msg"):
            text, ok = m["report_msg"]
            self.text(
                self.fit(text, "small", rect.w - 48 - 352), "small", "green" if ok else "orange", (x + 352, y + 6)
            )
        y += 40
        self.pill((x, y, 340, 32), "Préparer mes données de quêtes", False, self._export_quests)
        if m.get("quests_msg"):
            text, ok = m["quests_msg"]
            self.text(
                self.fit(text, "small", rect.w - 48 - 352), "small", "green" if ok else "orange", (x + 352, y + 6)
            )
        y += 40
        self.pill((x, y, 340, 32), "Exporter mes cartes (Cartographe)", False, self._export_maps)
        if m.get("maps_msg"):
            text, ok = m["maps_msg"]
            self.text(
                self.fit(text, "small", rect.w - 48 - 352), "small", "green" if ok else "orange", (x + 352, y + 6)
            )
        y += 40
        connected = WoWConfig.is_wow_installed()
        self.text(
            self.fit(i18n.tr("Dossier actuellement utilisé : ") + WoWConfig.WOW_PATH, "tiny", rect.w - 48),
            "tiny",
            "green" if connected else "red",
            (x, y),
        )
        from tabs_market import bnet_settings

        y += 34
        pygame.draw.line(self.screen, C["header_border"], (x, y), (x + rect.w - 48, y), 1)
        bnet_settings(self, (x, y + 22, rect.w - 48, 220))

    def _settings_llm(self, m, x, y, rect):
        """Hermes Agent en premier, Serveur API dessous : les deux restent affichés, un seul est actif à la fois
        (choisir l'un grise l'autre)."""
        w = rect.w
        label_w, field_w = 190, rect.w - 48 - 190
        hermes = m["mode"] != "api"
        self.text("Assistant IA (orchestrateur : Hermes pour le moment)", "medium", "gold", (x, y), shadow=True)
        y += 44
        # --- 1. Hermes Agent
        self.pill((x, y, 420, 34), "Hermes Agent  (recommandé)", hermes, lambda: m.update(mode="hermes"), state=hermes)
        y += 48
        start = len(self._buttons)
        block = y
        describe = self.llm.hermes.describe() if self.llm else "Hermes Agent"
        self.text(describe, "small", "text", (x + 16, y + 4))
        self.pill(
            (x + w - 48 - 220, y, 220, 30),
            "Ouvrir l'onglet Hermes",
            False,
            lambda: (
                self._apply_settings_inputs(True),
                self.close_modal(),
                self._switch_tab(self.TABS.index("Hermes")),
            ),
        )
        y += 36
        for line in (
            "Session dédiée, skills, mémoire et outils de jeu de Hermes.",
            "Réglages, installation du skill « wow-coach » et des outils de jeu : onglet Hermes.",
        ):
            self.text(line, "tiny", "gray", (x + 16, y))
            y += 20
        y += 12
        if not hermes:
            self._grey_block(pygame.Rect(x - 4, block - 6, w - 40, y - block + 4), start)
        y += 10
        pygame.draw.line(self.screen, C["header_border"], (x, y), (rect.right - 24, y), 1)
        y += 22
        # --- 2. Serveur API (toujours affiché ; grisé quand Hermes est choisi)
        self.pill(
            (x, y, 420, 34),
            "Serveur API  (Ollama, LM Studio, Omniroute…)",
            not hermes,
            lambda: m.update(mode="api"),
            state=not hermes,
        )
        y += 50
        start = len(self._buttons)
        block = y
        y = self._field(
            x,
            y,
            "Endpoint API",
            "set_endpoint",
            "http://127.0.0.1:11434/v1   (ou Open WebUI / Omniroute)",
            label_w,
            field_w,
        )
        y = self._settings_servers(x, y, label_w, rect)
        y = self._field(x, y, "Modèle", "set_model", "nom du modèle (ex. claude-sonnet, llama3…)", label_w, field_w)
        self.pill((x + label_w, y, 250, 30), "Charger la liste des modèles", False, self._load_models)
        y += 44
        if m["models"]:
            px = x + label_w
            several = len({url for _n, url, _k in m["models"]}) > 1
            for name, url, key in m["models"][:24]:
                label = f"{name}  · {m.get('providers', {}).get(url) or self._server_label(url)}" if several else name
                pw = self.width(label, "small") + 24
                if px + pw > rect.right - 24:
                    px, y = x + label_w, y + 36
                chosen = self.inputs.get("set_model") == name and self.inputs.get("set_endpoint", "").rstrip("/") == url
                self.pill(
                    (px, y, pw, 28),
                    label,
                    chosen,
                    lambda n=name, u=url, k=key: self.inputs.update(set_model=n, set_endpoint=u, set_key=k),
                )
                px += pw + 8
            y += 44
        self._clear_key_button((x + label_w + field_w - 38, y, 38, 34), "set_key", "llm.api_key")
        y = self._field(
            x,
            y,
            "Clé API (facultative)",
            "set_key",
            "laisser vide si le serveur n'en demande pas",
            label_w,
            field_w - 46,
            mask=True,
        )
        y = self._field(x, y, "Consigne système", "set_system", "rôle donné à l'assistant", label_w, field_w)
        if hermes:  # Hermes : le rôle vient du skill wow-coach et de sa propre configuration
            self._grey_block(pygame.Rect(x - 4, block - 6, w - 40, y - block), start)
            if self.focus in ("set_endpoint", "set_model", "set_key", "set_system"):
                self.focus = None
        y += 6
        self.pill((x, y, 230, 32), "Tester la connexion", False, self._test_llm)
        if m["status"]:
            self.text(
                self.fit(m["status"], "small", w - 330), "small", "green" if m["status_ok"] else "red", (x + 244, y + 8)
            )
        self._track_y = max(self._track_y or 0, y + 40)

    def _grey_block(self, area, start):
        """Grise une partie de page déjà dessinée et rend ses boutons et champs inactifs (choix exclusif)."""
        veil = pygame.Surface(area.size, pygame.SRCALPHA)
        veil.fill((14, 14, 18, 170))
        self.screen.blit(veil, area.topleft)
        del self._buttons[start:]
        self.click(area, lambda: None)  # un clic dans la partie grisée ne fait rien

    @staticmethod
    def _server_label(url):
        """Nom court d'un serveur pour les boutons : « 127.0.0.1:5750 »."""
        return url.split("://", 1)[-1].split("/", 1)[0]

    def _servers(self):
        return [dict(s) for s in (self.settings.get("llm.servers", []) or []) if isinstance(s, dict)]

    def _save_servers(self, servers):
        self.settings.set("llm.servers", servers)
        self.settings.save()

    def _add_strata(self):
        """Ajoute le serveur Strata local (moteur des gros modèles MoE) à la liste, sans clé."""
        servers = self._servers()
        if any(s.get("url", "").rstrip("/") == STRATA_ENDPOINT for s in servers):
            self.notify("Ce serveur est déjà dans la liste")
            return
        servers.append({"url": STRATA_ENDPOINT, "api_key": "", "enabled": True, "provider": "Strata"})
        self._save_servers(servers)
        self.notify("Strata ajouté à la liste : « Charger la liste des modèles » pour le voir")

    def _add_server(self):
        url = self.inputs.get("set_endpoint", "").strip().rstrip("/")
        if not url:
            self.notify("Renseignez d'abord l'endpoint")
            return
        servers = self._servers()
        if any(s.get("url", "").rstrip("/") == url for s in servers):
            self.notify("Ce serveur est déjà dans la liste")
            return
        servers.append(
            {
                "url": url,
                "api_key": self.inputs.get("set_key", "").strip(),
                "enabled": True,
                "provider": guess_provider(url),
            }
        )
        self._save_servers(servers)
        self.notify("Serveur ajouté à la liste")

    def _toggle_server(self, index):
        servers = self._servers()
        servers[index]["enabled"] = not servers[index].get("enabled", True)
        self._save_servers(servers)

    def _cycle_provider(self, index):
        """Fournisseur suivant de la liste (Ollama, Hub AetherTwin, Strata, Open WebUI, OmniRoute, LM Studio...)."""
        servers = self._servers()
        current = servers[index].get("provider") or guess_provider(servers[index].get("url", ""))
        position = PROVIDERS.index(current) if current in PROVIDERS else -1
        servers[index]["provider"] = PROVIDERS[(position + 1) % len(PROVIDERS)]
        self._save_servers(servers)

    def _remove_server(self, index):
        servers = self._servers()
        del servers[index]
        self._save_servers(servers)

    def _use_server(self, index):
        server = self._servers()[index]
        self.inputs.update(set_endpoint=server.get("url", ""), set_key=server.get("api_key", ""))

    def _settings_servers(self, x, y, label_w, rect):
        """Serveurs enregistrés : plusieurs endpoints gardés en mémoire, chacun actif ou non ; « Charger la liste
        des modèles » interroge tous les serveurs actifs. L'endpoint utilisé pour répondre reste celui du champ."""
        servers = self._servers()
        self.text("Serveurs enregistrés", "small", "gray", (x, y + 6))
        self.pill((x + label_w, y, 300, 28), "Ajouter l'endpoint ci-dessus à la liste", False, self._add_server)
        srect = pygame.Rect(x + label_w + 310, y, 170, 28)
        self.pill(srect, "Ajouter Strata", False, self._add_strata)
        self.tip(
            srect,
            {
                "rows": [
                    ("Strata : gros modèles « mélange d'experts » en local", "text", ""),
                    (STRATA_ENDPOINT, "gray", ""),
                ]
            },
        )
        y += 36
        for i, server in enumerate(servers[:5]):
            on = server.get("enabled", True)
            self.pill((x + label_w, y, 70, 26), "actif" if on else "inactif", on, lambda i=i: self._toggle_server(i))
            provider = server.get("provider") or guess_provider(server.get("url", ""))
            prect = pygame.Rect(x + label_w + 78, y, 132, 26)
            self.pill(prect, provider, False, lambda i=i: self._cycle_provider(i))
            self.tip(prect, {"rows": [("Fournisseur : cliquer pour changer", "text", "")]})
            self.text(
                self.fit(server.get("url", ""), "small", rect.right - x - label_w - 470),
                "small",
                "text" if on else "gray",
                (x + label_w + 220, y + 3),
            )
            self.pill((rect.right - 24 - 160, y, 100, 26), "Utiliser", False, lambda i=i: self._use_server(i))
            self.pill((rect.right - 24 - 52, y, 52, 26), "×", False, lambda i=i: self._remove_server(i))
            y += 32
        if len(servers) > 5:
            self.text(f"… et {len(servers) - 5} autre(s) dans settings.json", "tiny", "gray", (x + label_w, y))
            y += 22
        return y + 6

    # ------------------------------------------------------------------ montants : pièces d'or, d'argent et de cuivre
    COINS = {
        "gold": ((255, 222, 90), (176, 120, 10)),
        "silver": ((236, 238, 244), (128, 132, 142)),
        "copper": ((232, 150, 92), (136, 70, 30)),
    }

    def coin(self, kind, size):
        """Pièce dessinée ici (aucune image du jeu) : disque à dégradé, liseré sombre, reflet."""
        key = ("coin", kind, size)
        surf = self._cache.get(key)
        if surf is None:
            light, dark = self.COINS[kind]
            surf = pygame.Surface((size, size), pygame.SRCALPHA)
            r = size / 2
            for i in range(size):
                k = i / max(1, size - 1)
                color = tuple(int(a + (b - a) * k) for a, b in zip(light, dark, strict=False))
                half = (r * r - (i + 0.5 - r) ** 2) ** 0.5 if abs(i + 0.5 - r) < r else 0
                if half:
                    pygame.draw.line(surf, color, (r - half, i), (r + half - 1, i))
            pygame.draw.circle(surf, (*dark, 255), (int(r), int(r)), int(r), 1)
            pygame.draw.circle(surf, (255, 255, 255, 120), (int(r * 0.7), int(r * 0.7)), max(1, int(r * 0.25)))
            self._cache[key] = surf
        return surf

    def money(self, copper, font, pos, anchor="topright", color="text", sign=""):
        """Montant avec pièces (or, argent, cuivre ; les unités nulles sont omises). Rend la largeur dessinée.
        anchor : topright (colonnes alignées à droite) ou topleft."""
        copper = int(copper or 0)
        g, s, c = copper // 10000, (copper // 100) % 100, copper % 100
        parts = [(f"{g:,}".replace(",", " "), "gold")] if g else []
        if s or (g and c):
            parts.append((str(s), "silver"))
        if c or not parts:
            parts.append((str(c), "copper"))
        size = max(9, int(self.fonts[font].get_height() * 0.62))
        widths = [self.width(text, font) + 2 + size for text, _k in parts]
        sign_w = self.width(sign, font) if sign else 0
        total = sum(widths) + 6 * (len(parts) - 1) + sign_w
        x, y = pos
        if anchor == "topright":
            x -= total
        if sign:
            self.text(sign, font, color, (x, y))
            x += sign_w
        cy = y + self.fonts[font].get_height() // 2
        for (text, kind), wpart in zip(parts, widths, strict=False):
            self.text(text, font, color, (x, y))
            self.screen.blit(self.coin(kind, size), (x + wpart - size, cy - size // 2))
            x += wpart + 6
        return total

    # ------------------------------------------------------------------ métal du thème (or, bronze, argent)
    def apply_metal(self, name=None):
        """Applique le métal choisi aux titres, cadres, boutons et au médaillon de la barre ; vide les caches."""
        name = name or (self.settings.get("ui.metal", "or") if self.settings else "or")
        m = apply_metal_colors(name)
        cls = type(self)
        cls.BRONZE, cls.TITLE_GOLD, cls.METAL_GOLD = m["frame"], m["title"], m["metal"]
        self.metal = name if name in METALS else "or"
        self._cache.clear()

    def metal_ring(self):
        return METALS.get(getattr(self, "metal", "or"), METALS["or"])["ring"]

    def medallion(self, size):
        """Logo de l'appli (celui de l'icône de la minicarte) dans un cercle de la couleur du métal."""
        key = ("medallion", size, getattr(self, "metal", "or"))
        surf = self._cache.get(key)
        if surf is not None:
            return surf
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        r = size // 2
        pygame.draw.circle(surf, (14, 14, 18, 235), (r, r), r - 1)
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "core", "web", "logo-256.png")
        try:
            logo = pygame.transform.smoothscale(pygame.image.load(path).convert_alpha(), (size - 12, size - 12))
            surf.blit(logo, (6, 6))
        except (pygame.error, OSError, FileNotFoundError):
            pass
        ring = self.metal_ring()
        pygame.draw.circle(surf, (0, 0, 0, 160), (r, r), r - 1, 1)
        pygame.draw.circle(surf, ring, (r, r), r - 2, 3)
        pygame.draw.circle(surf, tuple(min(255, c + 40) for c in ring), (r, r), r - 3, 1)
        self._cache[key] = surf
        return surf

    def set_metal(self, name):
        if self.settings:
            self.settings.set("ui.metal", name)
            self.settings.save()
        self.apply_metal(name)

    def _settings_overlay(self, m, x, y, rect):
        self.text("Interface", "medium", "gold", (x, y), shadow=True)
        y += 40
        y = self._settings_icons(m, x, y, rect)
        pygame.draw.line(self.screen, C["header_border"], (x, y), (rect.right - 24, y), 1)
        y += 22
        self.text("Overlay : fenêtre transparente au premier plan", "medium", "gold", (x, y), shadow=True)
        y += 38
        for line in (
            "Seuls les widgets sont visibles : les zones vides laissent passer les clics vers WoW.",
            "WoW doit tourner en mode « Fenêtré » ou « Fenêtré (plein écran) » (pas en plein écran exclusif).",
        ):
            self.text(line, "small", "gray", (x, y))
            y += 24
        y += 20
        y = self._toggle_row(x, y, "Démarrer directement en mode overlay", "overlay.start_in_overlay")
        y = self._toggle_row(x, y, "Se placer sur la fenêtre de WoW", "overlay.anchor_game")
        span = pygame.Rect(x, y, 520, 32)
        y = self._toggle_row(x, y, "Étendre sur l'écran secondaire", "overlay.span_screens")
        self.tip(
            span,
            {
                "rows": [
                    ("L'overlay couvre tous les écrans : les widgets (chat de Hermes…) peuvent", C["light_gray"], ""),
                    ("être posés hors du jeu. Appliqué à la prochaine ouverture de l'overlay.", C["gray"], ""),
                ]
            },
        )
        y = self._toggle_row(x, y, "Verrouiller les widgets (plus de déplacement)", "overlay.locked")
        self.text("Métal des titres et cadres", "small", "label", (x, y + 6))
        px = x + 270
        for key, info in METALS.items():
            self.pill(
                (px, y, 110, 30), info["label"], getattr(self, "metal", "or") == key, lambda k=key: self.set_metal(k)
            )
            px += 118
        y += 44
        self.text("Opacité globale", "small", "label", (x, y + 6))
        px = x + 190
        current = int(self.settings.get("overlay.opacity", 100))
        for value in (40, 60, 80, 100):
            self.pill(
                (px, y, 80, 30), f"{value} %", current == value, lambda v=value: self._set_setting("overlay.opacity", v)
            )
            px += 88
        y += 48
        monitors = m.get("monitors") or [(0, 0, 1920, 1080)]
        self.text("Fenêtre principale sur l'écran", "small", "label", (x, y + 6))
        px = x + 270
        current = int(self.settings.get("overlay.app_monitor", -1))
        for i, (_mx, _my, mw, mh) in enumerate(monitors[:4]):
            self.pill(
                (px, y, 190, 30),
                f"Écran {i + 1}  ({mw}×{mh})",
                current == i,
                lambda idx=i: self._move_app_to(idx),
                font="tiny",
            )
            px += 196
        y += 40
        self.text("Overlay si WoW est introuvable", "small", "label", (x, y + 6))
        px = x + 270
        current = int(self.settings.get("overlay.monitor", 0))
        for i, (_mx, _my, mw, mh) in enumerate(monitors[:4]):
            self.pill(
                (px, y, 190, 30),
                f"Écran {i + 1}  ({mw}×{mh})",
                current == i,
                lambda idx=i: self._set_setting("overlay.monitor", idx),
                font="tiny",
            )
            px += 196
        y += 40
        self.text(
            "La fenêtre principale reste en place quand l'overlay s'ouvre ; sa position est mémorisée à la fermeture.",
            "tiny",
            "gray",
            (x, y),
        )
        y += 26
        self.text("Raccourcis globaux (Windows) — fonctionnent même dans WoW", "medium", "gold", (x, y), shadow=True)
        y += 36
        self.text(
            "Clique sur un raccourci puis appuie sur la touche (ou le bouton de souris) voulue, puis Enregistrer.",
            "tiny",
            "gray",
            (x, y),
        )
        y += 28
        y = self._hotkey_field(x, y, "Afficher / masquer", "set_hk_overlay", "F9")
        y = self._hotkey_field(x, y, "Verrouiller / déverrouiller", "set_hk_lock", "F10")
        y = self._hotkey_field(x, y, "Mode Focus (manuel)", "set_hk_focus", "F11")
        self.pill(
            (x, y + 6, 280, 34),
            "Lancer l'overlay maintenant",
            False,
            lambda: (self.close_modal(), self.actions["to_overlay"]()) if "to_overlay" in self.actions else None,
        )
        self.pill(
            (x + 292, y + 6, 280, 34),
            "Réinitialiser la disposition",
            False,
            lambda: (self.manager.reset(), self.notify("Disposition réinitialisée")) if self.manager else None,
        )

    def _settings_widgets(self, m, x, y, rect):
        self.text("Widgets : activation et comportement en mode Focus", "medium", "gold", (x, y), shadow=True)
        y += 36
        if not self.manager:
            self.text("Gestionnaire de widgets indisponible", "small", "gray", (x, y))
            return
        self.text("Widget", "small", "label", (x, y))
        self.text("Pendant un combat (Mode Focus)", "small", "label", (x + 520, y))
        y += 26
        for wid in self.manager.order:
            spec, entry = self.manager.specs[wid], self.manager.entry(wid)
            if not spec.closable:
                continue
            self.text(spec.title, "small", "text", (x, y + 4))
            self.text(self.fit(spec.note, "tiny", 300), "tiny", "gray", (x, y + 22))
            self.pill(
                (x + 330, y, 120, 30),
                "Actif" if entry["enabled"] else "Masqué",
                entry["enabled"],
                lambda i=wid, v=not entry["enabled"]: self.manager.set_enabled(i, v),
            )
            px = x + 520
            for value, label in (("keep", "Garder"), ("shrink", "Réduire"), ("hide", "Masquer")):
                self.pill(
                    (px, y, 130, 30),
                    label,
                    entry["focus"] == value,
                    lambda i=wid, v=value: self.manager.set_focus_behaviour(i, v),
                )
                px += 136
            y += 50

    def _pill_choice(self, x, y, label, path, choices, label_w=230, pw=150):
        """Choix exclusif appliqué tout de suite : [(valeur, libellé)]."""
        self.text(label, "small", "label", (x, y + 6))
        current = self.settings.get(path)
        px = x + label_w
        for value, text in choices:
            self.pill((px, y, pw, 30), text, current == value, lambda v=value: self._set_setting(path, v))
            px += pw + 8
        return y + 46

    def _voice_device_row(self, m, x, y, rect):
        """Choix du micro : ◀ nom ▶ + actualiser."""
        self.text("Micro (périphérique)", "small", "label", (x, y + 6))
        if m["devices"] is None:
            try:
                m["devices"], m["dev_error"] = self.voice.list_input_devices(), ""
            except Exception as e:
                m["devices"], m["dev_error"] = [], ("sounddevice absent ou illisible : " + str(e)[:80])
        names = [""] + [name for name, _default in m["devices"]]
        current = str(self.settings.get("voice.device", "") or "")
        index = names.index(current) if current in names else 0

        def pick(step):
            self._set_setting("voice.device", names[(index + step) % len(names)])
            if self.voice:
                self.voice.restart()
                m["status"], m["status_ok"] = (self.voice.error, False) if self.voice.error else ("Micro changé.", True)

        label = current or "Micro par défaut de Windows"
        if not current:
            default = [n for n, d in m["devices"] if d]
            if default:
                label += f"  ({default[0][:28]})"
        self.pill((x + 270, y, 34, 30), "<", False, lambda: pick(-1), font="tiny")
        self.pill((x + 308, y, 360, 30), self.fit(label, "tiny", 340), bool(current), lambda: pick(1), font="tiny")
        self.pill((x + 672, y, 34, 30), ">", False, lambda: pick(1), font="tiny")
        self.pill((x + 712, y, 130, 30), "Actualiser", False, lambda: m.update(devices=None), font="tiny")
        problem = m["dev_error"] or ("" if m["devices"] else "Aucun micro détecté par Windows.")
        if problem:
            lines = self.wrap(problem, "tiny", rect.w - 48 - 270)[:2]
            for i, line in enumerate(lines):
                self.text(line, "tiny", "red", (x + 270, y + 36 + i * 16))
            return y + 44 + 16 * len(lines)
        return y + 48

    def _voice_test_status(self, m, x, y, width):
        """État en direct du test du micro (sous les boutons) : écoute, niveau, transcription, résultat. Retourne
        la hauteur."""
        v = self.voice
        if not v:
            return 0
        testing = bool(v._oneshot) or v.status in ("transcribing",)
        if v.error:
            line, color = v.error, "red"
        elif testing:
            line, color = (
                (v.STATUS_LABELS["transcribing"] if v.status == "transcribing" else "Parle maintenant…"),
                "orange",
            )
        else:
            line, color = (
                (m["status"] if m["status"] else "Clique sur « Tester le micro », puis dis une phrase."),
                ("green" if m["status_ok"] else "red"),
            )
        meter = pygame.Rect(x, y + 4, 220, 10)
        pygame.draw.rect(self.screen, (40, 40, 46), meter, border_radius=4)
        pygame.draw.rect(
            self.screen, C["green"], (meter.x, meter.y, int(meter.w * min(1.0, v.level * 2)), meter.h), border_radius=4
        )
        yy = y + 22
        for text in self.wrap(line, "tiny", width)[:3]:
            self.text(text, "tiny", color, (x, yy))
            yy += 17
        if v.notice:
            self.text(self.fit(v.notice, "tiny", width), "tiny", "orange", (x, yy))
            yy += 17
        return yy - y

    def _settings_voice(self, m, x, y, rect):
        self.text("Voix : micro, reconnaissance et lecture des réponses", "medium", "gold", (x, y), shadow=True)
        y += 34
        y = self._toggle_row(x, y, "Micro activé", "voice.enabled", 380)
        y = self._pill_choice(
            x, y, "Mode du micro", "voice.mode", (("ptt", "Appuyer pour parler"), ("vad", "Activation vocale")), pw=190
        )
        y = self._voice_device_row(m, x, y, rect)
        y = self._hotkey_field(x, y, "Touche (appuyer pour parler)", "set_v_ptt", "F8", 270)
        self.text("Sensibilité", "small", "label", (x, y + 6))
        px = x + 270
        for value in (1, 2, 3, 4, 5):
            self.pill(
                (px, y, 60, 30),
                str(value),
                int(self.settings.get("voice.sensitivity", 3)) == value,
                lambda v=value: self._set_setting("voice.sensitivity", v),
            )
            px += 68
        if self.voice:
            meter = pygame.Rect(px + 20, y + 10, 160, 12)
            pygame.draw.rect(self.screen, (40, 40, 46), meter, border_radius=4)
            pygame.draw.rect(
                self.screen,
                C["green"],
                (meter.x, meter.y, int(meter.w * min(1.0, self.voice.level * 2)), meter.h),
                border_radius=4,
            )
        y += 44
        y = self._toggle_row(x, y, "Envoyer le message dès qu'il est transcrit", "voice.auto_send", 520)
        y = self._toggle_row(x, y, "Lire les réponses de l'assistant à voix haute", "voice.speak_answers", 520)
        y = self._pill_choice(
            x,
            y,
            "Reconnaissance (STT)",
            "voice.stt.backend",
            (("api", "Serveur API"), ("exe", "Programme local"), ("faster-whisper", "faster-whisper")),
            pw=190,
        )
        backend = self.settings.get("voice.stt.backend", "api")
        if backend == "api":
            y = self._field(
                x,
                y,
                "Endpoint (…/v1)",
                "set_v_stt_endpoint",
                "http://127.0.0.1:5750/v1  (Hub AetherTwin, Open WebUI, faster-whisper-server…)",
                270,
                640,
            )
            y = self._field(x, y, "Modèle / clé API", "set_v_stt_model", "whisper-1", 270, 300)
            self.input_box((x + 270 + 310, y - 44, 284, 34), "set_v_stt_key", "clé API (facultative)", mask=True)
            self._clear_key_button((x + 270 + 310 + 292, y - 44, 38, 34), "set_v_stt_key", "voice.stt.api_key")
        elif backend == "exe":
            y = self._field(
                x, y, "Programme", "set_v_stt_exe", "whisper-cli.exe (whisper.cpp) ou chemin complet", 270, 640
            )
            y = self._field(x, y, "Arguments", "set_v_stt_args", "-m modele.bin -f {audio} -l fr -nt", 270, 640)
        else:
            # choix parmi les tailles acceptées par faster-whisper (« whisper-1 » est un nom de l'API, il y est refusé)
            y = self._pill_choice(
                x,
                y,
                "Modèle faster-whisper",
                "voice.stt.fw_model",
                tuple(
                    (name, "turbo" if name == "large-v3-turbo" else name) for name in voice_mod.FASTER_WHISPER_MODELS
                ),
                label_w=270,
                pw=96,
            )
            device = getattr(getattr(self.voice, "transcriber", None), "last_device", "") if self.voice else ""
            self.text(
                "Du plus rapide (tiny) au plus précis (large-v3 ; turbo : précis et rapide sur carte graphique)."
                + (f" Calcul : {device}." if device else ""),
                "tiny",
                "gray",
                (x + 270, y - 8),
            )
            y += 18
            y = self._field(
                x,
                y,
                "Mots à reconnaître",
                "set_v_stt_vocab",
                "noms, lieux, sorts… séparés par des virgules (le jeu ajoute déjà perso, zone et quêtes)",
                270,
                640,
            )
            y = self._toggle_row(
                x, y, "Corriger la phrase avec le modèle local (Ollama, un peu plus lent)", "voice.stt.correct", 640
            )
        y = self._pill_choice(
            x,
            y,
            "Voix (TTS)",
            "voice.tts.backend",
            (("sapi", "Voix Windows"), ("piper", "Piper"), ("hub", "Voix du Hub"), ("off", "Désactivée")),
            pw=150,
        )
        if self.settings.get("voice.tts.backend") == "hub":
            y = self._field(x, y, "Adresse du Hub", "set_v_tts_hub", "http://127.0.0.1:5750", 270, 300)
            y = self._field(
                x,
                y,
                "Profil de voix",
                "set_v_tts_hubvoice",
                "vide = celui de l'assistant (aether, narrateur, fuma, robot…)",
                270,
                640,
            )
        if self.settings.get("voice.tts.backend") == "piper":
            y = self._field(x, y, "Piper : programme", "set_v_tts_exe", "piper.exe", 270, 300)
            y = self._field(
                x, y, "Piper : modèle (.onnx)", "set_v_tts_model", "C:\\...\\fr_FR-siwis-medium.onnx", 270, 640
            )
        self.pill(
            (x, y + 4, 200, 32),
            "Tester la voix",
            False,
            lambda: self.voice.speak("Bonjour, ceci est un test de la voix de l'assistant.") if self.voice else None,
        )
        self.pill((x + 212, y + 4, 260, 32), "Tester le micro (une phrase)", False, self._modal_voice)
        self.pill((x + 484, y + 4, 200, 32), "Guide de la voix", False, self._open_voice_guide)
        self._voice_test_status(m, x, y + 46, rect.w - 48)

    def _open_voice_guide(self):
        """Guide de la voix (module voice) servi par le Hub, dans le navigateur."""
        import webbrowser

        base = (self.settings.get("voice.tts.hub_url") or "http://127.0.0.1:5750").strip().rstrip("/")
        base = base[:-3] if base.endswith("/v1") else base
        if not base.startswith(("http://127.0.0.1", "http://localhost")):
            base = "http://127.0.0.1:5750"
        webbrowser.open(base + "/static/guide.html?g=voice")

    def _settings_web(self, m, x, y, rect):
        self.text("Widgets web : Open WebUI et lecteur vidéo", "medium", "gold", (x, y), shadow=True)
        y += 34
        for line in (
            "Chaque page s'affiche dans un processus séparé (aucun code web ne s'exécute dans l'appli), sans pont vers",
            "l'appli, limitée aux domaines autorisés ci-dessous. Ce n'est pas un bac à sable Windows complet.",
            "Nécessite pywebview :  pip install pywebview   (WebView2 est déjà présent sur Windows 10/11).",
        ):
            self.text(line, "small", "gray", (x, y))
            y += 24
        y += 16
        y = self._field(x, y, "Adresse d'Open WebUI", "set_w_openwebui", "http://127.0.0.1:8080", 230, 660)
        y = self._field(x, y, "Adresse du lecteur vidéo", "set_w_video", "https://www.youtube.com/", 230, 660)
        y = self._field(
            x,
            y,
            "Domaines autorisés",
            "set_w_allowed",
            "localhost, youtube.com, twitch.tv   (sous-domaines inclus)",
            230,
            660,
        )
        y = self._pill_choice(
            x,
            y,
            "Échelle Windows",
            "web.scale",
            ((1.0, "100 %"), (1.25, "125 %"), (1.5, "150 %"), (2.0, "200 %")),
            pw=110,
        )
        self.text(
            "À ajuster si la fenêtre web n'est pas alignée avec son widget (mise à l'échelle de l'affichage).",
            "tiny",
            "gray",
            (x + 230, y - 8),
        )
        y += 30
        for wid, label in (("openwebui", "Open WebUI"), ("video", "Lecteur vidéo")):
            enabled = bool(self.manager and self.manager.entry(wid)["enabled"])
            state = ""
            if self.webhost:
                state = (
                    ("  —  " + self.webhost.errors[wid])
                    if wid in self.webhost.errors
                    else ("  —  en cours" if self.webhost.is_running(wid) else "")
                )
            self.pill(
                (x, y, 330, 32),
                f"Widget {label} : " + ("affiché" if enabled else "masqué"),
                enabled,
                lambda w=wid, v=not enabled: self.manager.set_enabled(w, v) if self.manager else None,
            )
            self.text(
                self.fit(state, "small", 520),
                "small",
                "red" if "—  " in state and wid in (self.webhost.errors if self.webhost else {}) else "gray",
                (x + 346, y + 8),
            )
            y += 50
        self.text(
            "Les widgets web s'affichent dans l'overlay (Paramètres > Interface > Lancer l'overlay).",
            "small",
            "gray",
            (x, y + 6),
        )

    def _settings_vision(self, m, x, y, rect):
        self.text("Vision : captures d'écran jointes aux questions", "medium", "gold", (x, y), shadow=True)
        y += 36
        for line in (
            "Bouton « Capture » : l'overlay se masque un instant, la fenêtre de WoW est capturée, puis il réapparaît.",
            "Impr. écran, Win + Maj + S : toute image copiée dans le presse-papier vous est proposée (« Joindre »).",
            "Sur « non » : Impr. écran reste au jeu (captures pour documenter) ; « Joindre capture du jeu » prend la",
            "dernière image du dossier Screenshots de WoW, sans le reste du bureau.",
            "Nécessite la bibliothèque Pillow (pip install pillow). Le modèle de l'assistant doit accepter les images.",
        ):
            self.text(line, "small", "gray", (x, y))
            y += 24
        y += 20
        y = self._toggle_row(
            x, y, "Proposer à Hermes les images copiées (Impr. écran, Win + Maj + S)", "vision.watch_clipboard", 560
        )
        y = self._pill_choice(
            x,
            y,
            "Masquage avant capture",
            "vision.hide_ms",
            ((50, "50 ms"), (80, "80 ms"), (150, "150 ms"), (300, "300 ms")),
            pw=110,
        )
        y = self._pill_choice(
            x,
            y,
            "Taille maximale de l'image",
            "vision.max_edge",
            ((1024, "1024 px"), (1600, "1600 px"), (2048, "2048 px")),
            pw=120,
        )
        y = self._hotkey_field(x, y, "Raccourci de capture", "set_hk_capture", "F7")
        self.pill(
            (x, y + 6, 240, 34),
            "Tester la capture",
            False,
            lambda: self.actions["capture"]() if "capture" in self.actions else None,
        )
        import widgets_builtin

        self.pill(
            (x + 256, y + 6, 240, 34),
            "Joindre capture du jeu",
            False,
            lambda: widgets_builtin.attach_game_screenshot(self),
        )
        if self.vision and self.vision.attachments:
            self.draw_attachments(x, y + 56, 600)

    def _settings_focus(self, m, x, y, rect):
        self.text("Mode Focus : se faire discret pendant les combats", "medium", "gold", (x, y), shadow=True)
        y += 38
        y = self._toggle_row(x, y, "Détection automatique du combat", "focus.auto")
        self.text("Silence avant de réafficher", "small", "label", (x, y + 6))
        px = x + 230
        current = int(self.settings.get("focus.quiet_seconds", 5))
        for value in (3, 5, 8, 12):
            self.pill(
                (px, y, 90, 30),
                f"{value} s",
                current == value,
                lambda v=value: self._set_setting("focus.quiet_seconds", v),
            )
            px += 98
        y += 52
        status = self.actions["focus_status"]() if "focus_status" in self.actions else "inconnu"
        self.text("État actuel : " + status, "medium", "text", (x, y))
        y += 40
        for line in (
            "WoW n'envoie rien en temps réel à une application externe : le combat est déduit du journal de combat "
            "officiel",
            "du jeu (dossier Logs de WoW). Activez-le une fois en jeu avec :  /ha combatlog on",
            "Tant que ce journal grossit, vous êtes en combat ; après quelques secondes de silence, tout revient.",
            "",
            "Raccourci manuel (Interface > Mode Focus) : automatique -> forcé actif -> forcé inactif.",
            "Le comportement de chaque widget (Garder / Réduire / Masquer) se règle dans la page Widgets.",
        ):
            self.text(line, "small", "light_gray" if line else "gray", (x, y))
            y += 24

    @staticmethod
    def _open_url(url):
        try:
            webbrowser.open(url)
        except Exception as e:
            print(f"Impossible d'ouvrir {url} : {e}")

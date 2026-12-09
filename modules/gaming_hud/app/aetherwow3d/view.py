"""
AetherWow3D dans l'appli : la description d'un modèle (même format que model3d : créature / monture / mascotte par
« display id », ou personnage avec race, sexe, personnalisation et objets) est construite en arrière-plan à partir des
fichiers du jeu installé, puis dessinée par OpenGL hors écran et affichée dans la fenêtre pygame.

Aucune page web, aucun serveur : seules les définitions de tables (WoWDBDefs) et la liste des fichiers
(wow-listfile) sont téléchargées une fois dans le cache au premier usage.
"""
import json
import os
import threading
import time
import urllib.request
import zipfile

from .listfile import URL as LISTFILE_URL

DBD_URL = "https://github.com/wowdev/WoWDBDefs/archive/refs/heads/master.zip"
USER_AGENT = "AetherTwin-AetherWow3D"


def engine_available():
    try:
        import moderngl  # noqa: F401
        return True
    except ImportError:
        return False


def _download(url, path):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as resp, open(path + ".part", "wb") as f:
        while True:
            block = resp.read(1 << 20)
            if not block:
                break
            f.write(block)
    os.replace(path + ".part", path)


def community_data_ready(cache_dir):
    dbd = os.path.join(cache_dir, "dbd")
    return (os.path.isfile(os.path.join(cache_dir, "listfile", "community-listfile.csv"))
            and os.path.isdir(dbd) and any(name.endswith(".dbd") for name in os.listdir(dbd)))


def fetch_community_data(cache_dir):
    """Télécharge (une fois) les définitions des tables et la liste des fichiers."""
    dbd = os.path.join(cache_dir, "dbd")
    os.makedirs(dbd, exist_ok=True)
    if not any(name.endswith(".dbd") for name in os.listdir(dbd)):
        zdir = os.path.join(cache_dir, "dbd_zip")
        os.makedirs(zdir, exist_ok=True)
        zpath = os.path.join(zdir, "WoWDBDefs.zip")
        if not os.path.isfile(zpath):
            _download(DBD_URL, zpath)
        with zipfile.ZipFile(zpath) as z:
            for name in z.namelist():
                base = os.path.basename(name)
                if "/definitions/" in name and base.endswith(".dbd") and os.sep not in base and "/" not in base:
                    with z.open(name) as src, open(os.path.join(dbd, base), "wb") as dst:
                        dst.write(src.read())
    lf = os.path.join(cache_dir, "listfile")
    os.makedirs(lf, exist_ok=True)
    path = os.path.join(lf, "community-listfile.csv")
    if not os.path.isfile(path):
        _download(LISTFILE_URL, path)


class EngineView:
    """Vue 3D locale. `show(description, dossier de version)` puis `draw(surface, rect)` à chaque image."""

    def __init__(self, wow_root, cache_dir):
        self.wow_root, self.cache_dir = wow_root, cache_dir
        self.renderer = None
        self.error = ""
        self.status = ""
        self._assets = {}
        self._lock = threading.Lock()
        self._wanted = None                     # clé de la description demandée
        self._built = None                      # (clé, scène, squelette) prêt à envoyer à la carte graphique
        self._gpu = None
        self._skeleton = None
        self._shown_key = None
        self._thread = None
        self._data_thread = None
        self.yaw, self.pitch, self.zoom, self.pan = 0.5, 0.12, 1.0, [0.0, 0.0]
        self._drag = None
        self.animations = []                    # [(index, nom)]
        self.animation = 0                      # position dans self.animations
        self._t0 = time.time()

    # ------------------------------------------------------------------------------------------ données
    def _ensure_data(self):
        if community_data_ready(self.cache_dir):
            return True
        if self._data_thread is None:
            self.status = "Premier usage : téléchargement des définitions et de la liste des fichiers…"

            def run():
                try:
                    fetch_community_data(self.cache_dir)
                    self.status = ""
                except Exception as exc:
                    self.error = f"téléchargement impossible ({exc})"
            self._data_thread = threading.Thread(target=run, daemon=True)
            self._data_thread.start()
        return False

    def assets(self, folder):
        from .assets import Assets
        folder = folder or "_retail_"
        if folder not in self._assets:
            self._assets[folder] = Assets(self.wow_root, folder, self.cache_dir)
        return self._assets[folder]

    # ------------------------------------------------------------------------------------------ construction
    def show(self, description, folder):
        """Demande l'affichage d'une description (dict de model3d). Construite en arrière-plan si elle change."""
        if not description or description.get("kind") == "none":
            self.status = (description or {}).get("message", "")
            return
        key = json.dumps([description, folder], sort_keys=True, default=str)
        if key == self._wanted:
            return
        self._wanted = key
        self.error = ""
        if not self._ensure_data():
            self._wanted = None                 # redemandé à l'image suivante, une fois les données là
            return
        self.status = "Construction du modèle…"
        self._thread = threading.Thread(target=self._build, args=(key, description, folder), daemon=True)
        self._thread.start()

    def _build(self, key, description, folder):
        try:
            assets = self.assets(folder)
            from .anim import Skeleton
            if description.get("kind") == "character":
                from .character import Characters
                from .items import Equipment
                ch = Characters(assets)
                race, gender = int(description.get("race", 1)), int(description.get("gender", 0))
                look = ch.look(race, gender, description.get("options") or [], description.get("caption", ""))
                Equipment(ch).apply(look, description.get("items") or [], race, gender)
                scene = ch.scene(look)
            else:
                from .creature import display_scene
                scene = display_scene(assets, int(description["id"]), description.get("caption", ""))
            skeleton = scene.skeleton or Skeleton(assets, scene.model)
            with self._lock:
                if key == self._wanted:
                    self._built = (key, scene, skeleton)
        except Exception as exc:
            if key == self._wanted:
                self.error = str(exc) or exc.__class__.__name__
                self.status = ""

    # ------------------------------------------------------------------------------------------ souris
    def handle_event(self, event, rect, pos=None):
        """Glisser : tourner ; Ctrl+glisser : déplacer ; molette : zoom. True si l'événement est pris."""
        import pygame
        if rect is None:
            self._drag = None
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and rect.collidepoint(event.pos):
            self._drag = (event.pos, bool(pygame.key.get_mods() & pygame.KMOD_CTRL))
            return True
        if event.type == pygame.MOUSEMOTION and self._drag:
            (x0, y0), panning = self._drag
            dx, dy = event.pos[0] - x0, event.pos[1] - y0
            if panning:
                self.pan[0] += dx / max(1, rect.w) * 2.0 / self.zoom
                self.pan[1] -= dy / max(1, rect.h) * 2.0 / self.zoom
            else:
                self.yaw += dx * 0.012
                self.pitch = max(-1.2, min(1.2, self.pitch + dy * 0.008))
            self._drag = (event.pos, panning)
            return True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1 and self._drag:
            self._drag = None
            return True
        if event.type == pygame.MOUSEWHEEL and pos is not None and rect.collidepoint(pos):
            self.zoom = max(0.4, min(6.0, self.zoom * (1.12 ** event.y)))
            return True
        return False

    def reset_view(self):
        self.yaw, self.pitch, self.zoom, self.pan = 0.5, 0.12, 1.0, [0.0, 0.0]

    def next_animation(self, step=1):
        if self.animations:
            self.animation = (self.animation + step) % len(self.animations)
            self._t0 = time.time()

    def previous_animation(self):
        self.next_animation(-1)

    def animation_name(self):
        return self.animations[self.animation][1] if self.animations else ""

    # ------------------------------------------------------------------------------------------ dessin
    def draw(self, surface, rect):
        """Dessine le modèle courant dans `rect` (pygame.Rect). Rend un texte d'état à afficher, ou ""."""
        import pygame
        with self._lock:
            built, self._built = self._built, None
        if self.renderer is None:
            try:
                from .render import Renderer
                self.renderer = Renderer()
            except Exception as exc:
                self.error = f"OpenGL indisponible ({exc})"
                return self.error
        if built:
            key, scene, skeleton = built
            if self._gpu is not None:
                self.renderer.release(self._gpu)
                self._gpu = None
            try:
                self._gpu = self.renderer.upload(scene)
            except Exception as exc:                # un modèle illisible ne doit jamais fermer l'appli
                self._shown_key = None
                self.error = str(exc) or exc.__class__.__name__
                return self.error
            self._skeleton, self._shown_key = skeleton, key
            self.animations = skeleton.available() if skeleton else []
            stand = next((i for i, (index, _n) in enumerate(self.animations)
                          if skeleton.sequences[index].id == 0), 0)
            self.animation, self._t0 = stand, time.time()
            self.status = ""
            self.reset_view()
        if self._gpu is None or rect.w < 8 or rect.h < 8 or self._wanted != self._shown_key:
            return self.error or self.status or "Construction du modèle…"
        bones = None
        if self._skeleton is not None and self.animations:
            index = self.animations[self.animation][0]
            bones = self._skeleton.pose(index, (time.time() - self._t0) * 1000.0)
        size = (int(rect.w), int(rect.h))
        pixels = self.renderer.draw(self._gpu, size, self.yaw, self.pitch, self.zoom, bones, tuple(self.pan))
        surface.blit(pygame.image.frombuffer(pixels, size, "RGBA"), rect.topleft)
        return self.error

    def close(self):
        if self.renderer is not None and self._gpu is not None:
            self.renderer.release(self._gpu)
        self._gpu = None


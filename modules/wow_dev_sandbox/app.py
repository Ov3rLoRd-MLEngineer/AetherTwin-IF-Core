"""
WowDevSandbox : fenêtre de test des addons (`python -m modules.wow_dev_sandbox.app [profil]`, lancée par le Hub).

    ┌ barre : profil, /reload, combat, journal de combat, enregistrer, WoW Assistant ──────────────┐
    │ écran du jeu simulé (addons, minicarte et ses icônes)       │ profils : toutes les classes   │
    │                                                            │ de chaque version installée    │
    ├ discussion (défilement à la molette) + saisie : /ha, /aq, /ori, /reload… ─────────────────────┤

Tout est SIMULÉ : un essai en jeu reste nécessaire avant de publier.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

import pygame

if __package__ in (None, ""):
    sys.path[0] = str(Path(__file__).resolve().parents[2])

from modules.wow_dev_sandbox import profiles, world  # noqa: E402
from modules.wow_dev_sandbox.render import Painter, hit_test, segments, to_game  # noqa: E402
from modules.wow_dev_sandbox.runtime import default_measure, plain  # noqa: E402
from modules.wow_dev_sandbox.session import GAME_SIZE, Session  # noqa: E402

WINDOW = (1700, 1010)
GAME = pygame.Rect(10, 54, 1280, 720)
SIDE = pygame.Rect(1300, 54, 390, 720)
CHAT = pygame.Rect(10, 784, 1680, 186)
INPUT = pygame.Rect(10, 976, 1680, 28)
BG, PANEL, GOLD, TEXT, DIM = (12, 14, 20), (24, 28, 38), (232, 196, 104), (225, 225, 230), (140, 140, 150)
DEFAULT_PROFILE = "retail-warrior"


def screenshot(session: Session, path: str, painter: Painter | None = None) -> str:
    """Image PNG de l'écran du jeu simulé (sans fenêtre : utilisée par le serveur MCP)."""
    if not pygame.display.get_init():
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        pygame.display.init()
    if pygame.display.get_surface() is None:
        pygame.display.set_mode((1, 1))
    pygame.font.init()
    painter = painter or make_painter(session)
    surf = pygame.Surface(GAME_SIZE)
    area = pygame.Rect(0, 0, *GAME_SIZE)
    painter.draw(surf, session.rt.draw_list(), area, GAME_SIZE[1], minimap_item(session))
    pygame.image.save(surf, path)
    return path


def make_painter(session: Session) -> Painter:
    assets = None
    try:
        root = profiles.game_root()
        assets = profiles._engine(root).assets(session.version) if root else None
    except Exception:  # noqa: BLE001 — sans fichiers du jeu : aplats de couleur
        assets = None
    font = world.version_dir(session.version) / "Fonts" / "FRIZQT__.TTF"
    return Painter(world.addons_dir(session.version), assets, str(font))


def minimap_item(session: Session):
    g = session.rt.lua.globals()
    try:
        left, bottom, w, h = g.WDS_Rect(g.Minimap)
    except Exception:  # noqa: BLE001
        return None
    if left is None:
        return None
    return {"x": left, "y": bottom, "w": w, "h": h, "zone": session.profile["zone"].get("name", "")}


class Button:
    def __init__(self, label, action, width=150):
        self.label, self.action, self.width = label, action, width
        self.rect = pygame.Rect(0, 0, width, 32)


class App:
    def __init__(self, profile_id: str):
        pygame.init()
        pygame.key.set_repeat(400, 40)
        self.screen = pygame.display.set_mode(WINDOW)
        pygame.display.set_caption("WowDevSandbox — bac à sable des addons (simulé)")
        self.ui_font = pygame.font.SysFont("segoeui", 15)
        self.small = pygame.font.SysFont("segoeui", 13)
        self.chat_font = pygame.font.SysFont("consolas", 15)
        self.profiles: list[dict] = []
        self.status = "Construction des profils (première fois : jusqu'à une minute par version)…"
        self.wanted = profile_id
        self.session: Session | None = None
        self.painter: Painter | None = None
        self.chat_scroll = 0
        self.side_scroll = 0
        self.input = ""
        self.items: list = []
        self.drag = None
        self.assistant = None
        self.buttons = [
            Button("/reload", self.reload, 90),
            Button("Combat simulé", self.combat, 140),
            Button("Journal de combat", self.toggle_log, 170),
            Button("Enregistrer", self.save, 110),
            Button("Lancer WoW Assistant", self.launch_assistant, 190),
            Button("Rapport", self.report, 100),
            Button("Reconstruire profils", self.rebuild, 180),
            Button("Analyse complète", self.audit, 170),
        ]
        self.auditing = False
        threading.Thread(target=self._load_profiles, daemon=True).start()

    # ------------------------------------------------------------------ profils et session
    def _load_profiles(self, rebuild=False):
        try:
            self.profiles = profiles.all_profiles(rebuild, log=lambda m: setattr(self, "status", m))
            self.status = f"{len(self.profiles)} profils prêts."
        except Exception as exc:  # noqa: BLE001
            self.status = f"Profils impossibles : {exc}"

    def open(self, profile_id: str):
        if self.session:
            self.session.close()
        self.status = f"Connexion de {profile_id}…"
        self.draw()
        measure = default_measure(
            lambda size: self.painter.font(size) if self.painter else pygame.font.SysFont("arial", size)
        )
        self.session = Session(profile_id, GAME_SIZE, measure=measure)
        self.painter = make_painter(self.session)
        self.chat_scroll = 0
        self.status = f"Connecté : {self.session.profile['label']} — {len(self.session.rt.loaded)} addon(s)."

    def rebuild(self):
        self.profiles = []
        threading.Thread(target=self._load_profiles, args=(True,), daemon=True).start()

    def audit(self):
        """Analyse complète des 51 profils dans un fil à part (plusieurs minutes) ; rapport dans data/."""
        if self.auditing:
            self.status = "Analyse déjà en cours…"
            return
        self.auditing = True

        def work():
            from modules.wow_dev_sandbox import audit

            try:
                report = audit.audit_all(log=lambda m: setattr(self, "status", f"Analyse : {m}"))
                _js, md = audit.write_report(report)
                res = report["resume"]
                self.status = (
                    f"Analyse finie : {res['erreurs']} erreur(s), {res['avertissements']} "
                    f"avertissement(s) sur {res['profils']} profils — {md}"
                )
            except Exception as exc:  # noqa: BLE001
                self.status = f"Analyse impossible : {exc}"
            finally:
                self.auditing = False

        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------------ actions
    def reload(self):
        if self.session:
            self.session.reload()
            self.status = "Interface rechargée (addons recopiés depuis le dépôt)."

    def combat(self):
        if self.session:
            r = self.session.combat()
            self.status = (
                f"Combat : {r['cible']} {'vaincu' if r['vaincu'] else 'debout'}, {r['evenements']} événements, "
                f"{r['lignes_journal']} lignes de journal."
            )

    def toggle_log(self):
        if self.session:
            on = not self.session.rt.lua.globals().LoggingCombat()
            self.session.set_combat_logging(on)
            self.status = "Journal de combat " + ("activé (Logs/WoWCombatLog.txt)." if on else "désactivé.")

    def save(self):
        if self.session:
            written = self.session.save()
            self.status = f"{len(written)} fichier(s) SavedVariables écrits."

    def launch_assistant(self):
        if self.session:
            self.session.save()
            if self.assistant and self.assistant.poll() is None:
                self.status = "WoW Assistant tourne déjà (il relit les sauvegardes tout seul)."
                return
            self.assistant = world.launch_assistant(self.session.version)
            self.status = "WoW Assistant lancé sur le faux dossier du jeu (titre « bac à sable »)."

    def report(self):
        if self.session:
            r = self.session.report()
            self.session._chat(
                {
                    "t": 0,
                    "text": f"Rapport : addons {', '.join(r['addons_charges'])} ; "
                    f"{r['nb_erreurs']} erreur(s) Lua ; API manquantes : "
                    f"{', '.join(list(r['api_manquantes'])[:8]) or 'aucune'}",
                    "color": (0.6, 1, 0.6),
                    "frame": "system",
                }
            )

    # ------------------------------------------------------------------ dessin
    def _side_rows(self):
        rows, last = [], None
        for p in self.profiles:
            if p["version"] != last:
                last = p["version"]
                rows.append(("head", profiles.VERSIONS[last]["label"], None))
            rows.append(
                ("item", f"{p['player']['className']} · {p['player']['raceName']} {p['player']['level']}", p["id"])
            )
        return rows

    def draw(self):
        s = self.screen
        s.fill(BG)
        x = 10
        for b in self.buttons:
            b.rect.topleft = (x, 10)
            x += b.width + 8
            hot = b.rect.collidepoint(pygame.mouse.get_pos())
            pygame.draw.rect(s, (52, 60, 80) if hot else PANEL, b.rect, border_radius=6)
            label = b.label
            if b.action == self.toggle_log and self.session:
                label += " : " + ("oui" if self.session.rt.lua.globals().LoggingCombat() else "non")
            img = self.ui_font.render(label, True, TEXT)
            s.blit(img, img.get_rect(center=b.rect.center))
        info = self.small.render(self.status, True, GOLD)
        s.blit(info, (x + 6, 18))
        # écran du jeu
        if self.session and self.painter:
            self.items = self.session.rt.draw_list()
            self.painter.draw(s, self.items, GAME, GAME_SIZE[1], minimap_item(self.session))
        else:
            pygame.draw.rect(s, PANEL, GAME)
            msg = self.ui_font.render("Choisis un profil à droite.", True, DIM)
            s.blit(msg, msg.get_rect(center=GAME.center))
        pygame.draw.rect(s, (70, 70, 90), GAME, 1)
        # profils
        pygame.draw.rect(s, PANEL, SIDE)
        s.set_clip(SIDE)
        y = SIDE.y + 8 - self.side_scroll
        self._side_hits = []
        for kind, text, pid in self._side_rows():
            if kind == "head":
                y += 6
                s.blit(self.ui_font.render(text, True, GOLD), (SIDE.x + 10, y))
                y += 26
            else:
                r = pygame.Rect(SIDE.x + 6, y, SIDE.w - 12, 24)
                current = self.session and self.session.profile["id"] == pid
                if current or r.collidepoint(pygame.mouse.get_pos()):
                    pygame.draw.rect(s, (60, 52, 30) if current else (40, 46, 60), r, border_radius=4)
                s.blit(self.small.render(text, True, TEXT), (r.x + 14, r.y + 4))
                self._side_hits.append((r, pid))
                y += 26
        self._side_total = y + self.side_scroll - SIDE.y
        s.set_clip(None)
        # discussion
        pygame.draw.rect(s, (8, 9, 13), CHAT)
        pygame.draw.rect(s, (70, 70, 90), CHAT, 1)
        lines = []
        for entry in self.session.chat_history if self.session else []:
            col = tuple(int(c * 255) for c in entry.get("color", (1, 1, 1)))
            for part in str(entry["text"]).split("\n"):
                lines.append((part, col))
        lh = self.chat_font.get_linesize()
        visible = (CHAT.h - 8) // lh
        self.chat_scroll = max(0, min(self.chat_scroll, max(0, len(lines) - visible)))
        start = max(0, len(lines) - visible - self.chat_scroll)
        y = CHAT.y + 4
        s.set_clip(CHAT)
        for text, col in lines[start : start + visible]:
            x = CHAT.x + 8
            for t, c in segments(text, col):
                img = self.chat_font.render(t.replace("\t", "  "), True, c)
                s.blit(img, (x, y))
                x += img.get_width()
            y += lh
        s.set_clip(None)
        if self.chat_scroll:
            tag = self.small.render(f"↑ {self.chat_scroll} ligne(s) plus haut — molette pour revenir", True, DIM)
            s.blit(tag, (CHAT.right - tag.get_width() - 10, CHAT.y + 4))
        pygame.draw.rect(s, (30, 34, 46), INPUT)
        focus_game = self.session and self.session.rt.lua.globals().WDS_Focus is not None
        prompt = self.chat_font.render("> " + self.input + ("" if focus_game else "_"), True, TEXT)
        s.blit(prompt, (INPUT.x + 8, INPUT.y + 5))
        pygame.display.flip()

    # ------------------------------------------------------------------ boucle
    def handle(self, ev):
        rt = self.session.rt if self.session else None
        if ev.type == pygame.MOUSEBUTTONDOWN and ev.button in (1, 3):
            for b in self.buttons:
                if b.rect.collidepoint(ev.pos):
                    b.action()
                    return
            for r, pid in getattr(self, "_side_hits", []):
                if r.collidepoint(ev.pos) and SIDE.collidepoint(ev.pos):
                    self.open(pid)
                    return
            if rt and GAME.collidepoint(ev.pos):
                rt.cursor = to_game(GAME, GAME_SIZE[1], ev.pos)
                fid = hit_test(self.items, GAME, GAME_SIZE[1], ev.pos)
                if fid is not None:
                    rt.lua.globals().WDS_Focus = None
                    button = "LeftButton" if ev.button == 1 else "RightButton"
                    rt.click(fid, button)
                    if ev.button == 1:
                        self.drag = {"id": fid, "from": ev.pos, "started": False}
                else:
                    rt.lua.globals().WDS_Focus = None
            elif rt and INPUT.collidepoint(ev.pos):
                rt.lua.globals().WDS_Focus = None
        elif ev.type == pygame.MOUSEMOTION and rt:
            if GAME.collidepoint(ev.pos):
                rt.cursor = to_game(GAME, GAME_SIZE[1], ev.pos)
                rt.hover(hit_test(self.items, GAME, GAME_SIZE[1], ev.pos))
            if self.drag:
                if (
                    not self.drag["started"]
                    and (abs(ev.pos[0] - self.drag["from"][0]) + abs(ev.pos[1] - self.drag["from"][1])) > 4
                ):
                    self.drag["started"] = True
                    rt.drag_start(self.drag["id"])
                if self.drag["started"]:
                    rt.drag_to(*to_game(GAME, GAME_SIZE[1], ev.pos))
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1 and self.drag:
            if self.drag["started"] and rt:
                rt.drag_stop(self.drag["id"])
            self.drag = None
        elif ev.type == pygame.MOUSEWHEEL:
            pos = pygame.mouse.get_pos()
            if CHAT.collidepoint(pos):
                self.chat_scroll = max(0, self.chat_scroll + ev.y * 3)
            elif SIDE.collidepoint(pos):
                self.side_scroll = max(
                    0, min(self.side_scroll - ev.y * 40, max(0, getattr(self, "_side_total", 0) - SIDE.h))
                )
            elif rt and GAME.collidepoint(pos):
                fid = hit_test(self.items, GAME, GAME_SIZE[1], pos)
                if fid is not None:
                    rt.wheel(fid, ev.y)
        elif ev.type == pygame.TEXTINPUT:
            if rt and rt.lua.globals().WDS_Focus is not None:
                rt.type_text(ev.text)
            else:
                self.input += ev.text
        elif ev.type == pygame.KEYDOWN:
            game_focus = rt and rt.lua.globals().WDS_Focus is not None
            names = {
                pygame.K_RETURN: "ENTER",
                pygame.K_KP_ENTER: "ENTER",
                pygame.K_ESCAPE: "ESCAPE",
                pygame.K_BACKSPACE: "BACKSPACE",
                pygame.K_TAB: "TAB",
            }
            if game_focus and ev.key in names:
                rt.key(names[ev.key])
            elif ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER) and self.input.strip() and self.session:
                text, self.input = self.input, ""
                self.chat_scroll = 0
                self.session.command(text)
            elif ev.key == pygame.K_BACKSPACE:
                self.input = self.input[:-1]
            elif ev.key == pygame.K_ESCAPE:
                self.input = ""
            if rt:
                for key, mod in (("shift", pygame.KMOD_SHIFT), ("ctrl", pygame.KMOD_CTRL), ("alt", pygame.KMOD_ALT)):
                    rt.mods[key] = bool(pygame.key.get_mods() & mod)

    def run(self):
        clock = pygame.time.Clock()
        opened = False
        while True:
            dt = clock.tick(30) / 1000.0
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    if self.session:
                        self.session.close()
                    pygame.quit()
                    return 0
                self.handle(ev)
            if not opened and self.profiles:
                opened = True
                wanted = self.wanted if any(p["id"] == self.wanted for p in self.profiles) else self.profiles[0]["id"]
                self.open(wanted)
            if self.session:
                try:
                    self.session.tick(dt)
                except Exception as exc:  # noqa: BLE001 — une erreur Lua ne ferme pas la fenêtre
                    self.status = f"Erreur : {plain(str(exc))[:160]}"
            self.draw()
            time.sleep(0)


def main() -> int:
    profile = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_PROFILE
    return App(profile).run()


if __name__ == "__main__":
    sys.exit(main())

"""
WowDevSandbox : exécution des addons dans une API du jeu simulée (Lua 5.1, la version du client du jeu).

- les addons sont chargés par leur fichier .toc (ordre des fichiers, dépendances, SavedVariables) ;
- les SavedVariables sont lues et écrites au format du jeu, dans un faux dossier d'installation (voir world.py),
  là où WoW Assistant les cherche ;
- séquence de connexion fidèle : ADDON_LOADED par addon, PLAYER_LOGIN, PLAYER_ENTERING_WORLD ; /reload écrit
  les SavedVariables (PLAYER_LOGOUT) puis relance tout ;
- rien ne plante : une erreur Lua est notée (errors) et une API absente est notée (missing).

Tout est SIMULÉ : ce bac à sable sert à tester vite, il ne remplace pas un essai en jeu.
"""

from __future__ import annotations

import locale
import re
import time
from pathlib import Path

LUA_DIR = Path(__file__).resolve().parent / "lua"
# Textes UTF-8 abîmés dans une sauvegarde (coupés au milieu d'un caractère) : le jeu les écrirait tels quels ; ici
# on les signale (erreur Lua) et on enregistre une copie réparée, pour que la suite (WoW Assistant) reste lisible.
UTF8_LUA = r"""
local function badUtf8(s)
    local i, n = 1, #s
    while i <= n do
        local c = s:byte(i)
        local len = c < 0x80 and 1 or (c >= 0xF0 and c <= 0xF4 and 4) or (c >= 0xE0 and 3) or (c >= 0xC2 and 2) or 0
        if len == 0 then return true end
        for j = 1, len - 1 do
            local d = s:byte(i + j)
            if not d or d < 0x80 or d > 0xBF then return true end
        end
        i = i + len
    end
    return false
end
local function fix(s) return badUtf8(s) and (s:gsub("[\128-\255]", "?")) or s end
function WDS_Utf8Copy(t, path, bad, seen)
    seen = seen or {}
    if seen[t] then return nil end
    seen[t] = true
    local out = {}
    for k, v in pairs(t) do
        local key, val = k, v
        if type(k) == "string" and badUtf8(k) then key = fix(k) bad[#bad + 1] = path .. "." .. key .. " (clé)" end
        if type(v) == "string" and badUtf8(v) then val = fix(v) bad[#bad + 1] = path .. "." .. fix(tostring(k)) end
        if type(v) == "table" and rawget(v, "_kind") == nil then
            val = WDS_Utf8Copy(v, path .. "." .. fix(tostring(k)), bad, seen)
        end
        if val ~= nil then out[key] = val end
    end
    return out
end
"""
COLOR_CODES = re.compile(r"\|c[0-9a-fA-F]{8}|\|r|\|T[^|]*\|t|\|A[^|]*\|a|\|H[^|]*\|h|\|h")


def plain(text: str) -> str:
    """Texte sans les codes de couleur, d'icône et de lien du jeu."""
    return COLOR_CODES.sub("", str(text or ""))


def parse_toc(path: Path) -> dict:
    """Champs « ## Clé: valeur » et liste des fichiers d'un .toc."""
    meta, files = {}, []
    for raw in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("##"):
            key, _, value = line[2:].partition(":")
            meta[key.strip()] = value.strip()
        elif not line.startswith("#"):
            files.append(line.replace("\\", "/"))
    return {"meta": meta, "files": files}


def find_addons(roots) -> dict:
    """{nom: dossier} pour chaque dossier d'addon (contenant <nom>.toc) trouvé dans les racines données."""
    found = {}
    for root in roots:
        root = Path(root)
        if not root.is_dir():
            continue
        for d in sorted(root.iterdir()):
            if (d / f"{d.name}.toc").is_file() and d.name not in found:
                found[d.name] = d
    return found


def load_order(addons: dict, wanted) -> list:
    """Ordre de chargement : dépendances d'abord (Dependencies / RequiredDeps), puis l'ordre demandé."""
    order, seen = [], set()

    def visit(name, stack=()):
        if name in seen or name not in addons or name in stack:
            return
        toc = parse_toc(addons[name] / f"{name}.toc")
        deps = toc["meta"].get("Dependencies", "") + "," + toc["meta"].get("RequiredDeps", "")
        for dep in [d.strip() for d in deps.split(",") if d.strip()]:
            visit(dep, stack + (name,))
        seen.add(name)
        order.append(name)

    for name in wanted:
        visit(name)
    return order


# ---------------------------------------------------------------------------------------------- SavedVariables
def _lua_key(key) -> str:
    if isinstance(key, bool):
        return "[true]" if key else "[false]"
    if isinstance(key, (int, float)):
        return f"[{int(key) if float(key).is_integer() else key}]"
    return "[" + _lua_string(str(key)) + "]"


def _lua_string(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r") + '"'


def _lua_value(v, indent: int, seen) -> str:
    if v is None:
        return "nil"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        if isinstance(v, float) and v.is_integer() and abs(v) < 2**53:
            return str(int(v))
        return repr(v)
    if isinstance(v, str):
        return _lua_string(v)
    if isinstance(v, dict):
        if id(v) in seen:
            return "nil"
        seen = seen | {id(v)}
        pad = "\t" * (indent + 1)
        lines = ["{"]
        for key in sorted(v, key=lambda k: (isinstance(k, str), str(k) if isinstance(k, str) else float(k))):
            lines.append(f"{pad}{_lua_key(key)} = {_lua_value(v[key], indent + 1, seen)},")
        lines.append("\t" * indent + "}")
        return "\n".join(lines)
    return "nil"


def serialize_saved(variables: dict) -> str:
    """Fichier SavedVariables au format du jeu (une affectation par variable)."""
    out = []
    for name, value in variables.items():
        out.append(f"\n{name} = {_lua_value(value, 0, frozenset())}")
    return "".join(out).lstrip("\n") + "\n"


# ---------------------------------------------------------------------------------------------- exécution
class Runtime:
    """Une session de jeu simulée : un personnage, des addons, une API, une horloge."""

    def __init__(
        self,
        profile: dict,
        addon_roots,
        wtf_dir: Path,
        account: str = "SANDBOX",
        size=(1600, 900),
        wanted=None,
        measure=None,
        on_chat=None,
    ):
        self.profile = profile
        self.addon_roots = [Path(r) for r in addon_roots]
        self.wtf_dir = Path(wtf_dir)
        self.account = account
        self.size = size
        self.wanted = wanted
        self.measure_fn = measure or self._measure_default
        self.on_chat = on_chat
        self.chat_log: list[dict] = []
        self.errors: list[dict] = []
        self.missing: dict[str, int] = {}
        self.events_seen: dict[str, int] = {}
        self.loaded: list[str] = []
        self.addons: dict = {}
        self.reload_requested = False
        self.mods = {"ctrl": False, "shift": False, "alt": False}
        self.cursor = (0, 0)
        self.hover_id = None
        self.moving: dict | None = None
        self.clock = 0.0  # horloge du jeu simulé (secondes), avancée par tick()
        self.lua = None
        self.saved_names: dict[str, tuple[list, list]] = {}

    # ---------------------------------------------------------------- chemins des SavedVariables
    @property
    def account_sv(self) -> Path:
        return self.wtf_dir / "Account" / self.account / "SavedVariables"

    @property
    def char_sv(self) -> Path:
        p = self.profile["player"]
        return self.wtf_dir / "Account" / self.account / p["realm"] / p["name"] / "SavedVariables"

    # ---------------------------------------------------------------- rappels appelés par le Lua
    def _measure_default(self, text, size, width, lines=None):
        text = plain(text)
        w = len(text) * float(size) * 0.5
        if not lines:
            return w
        width = float(width or 0)
        rows = max(1, text.count("\n") + 1 + (int(w // width) if width > 0 else 0))
        return rows * float(size) * 1.15

    def _chat(self, text, r=1, g=1, b=1, frame=""):
        entry = {
            "t": round(self.now(), 2),
            "text": str(text),
            "color": (float(r), float(g), float(b)),
            "frame": str(frame),
        }
        self.chat_log.append(entry)
        del self.chat_log[:-2000]
        if self.on_chat:
            self.on_chat(entry)

    def _error(self, where, message):
        self.errors.append({"t": round(self.now(), 2), "where": str(where), "message": str(message)})
        del self.errors[:-500]
        self._chat(f"Erreur Lua ({where}) : {message}", 1, 0.25, 0.25, "error")

    def _missing(self, kind, name):
        key = f"{kind} {name}"
        self.missing[key] = self.missing.get(key, 0) + 1

    def _event(self, name):
        self.events_seen[str(name)] = self.events_seen.get(str(name), 0) + 1

    def now(self) -> float:
        return self.clock

    # ---------------------------------------------------------------- conversion Python -> Lua
    def to_lua(self, value):
        if isinstance(value, dict):
            t = self.lua.table()
            for k, v in value.items():
                key = int(k) if isinstance(k, str) and k.lstrip("-").isdigit() else k
                t[key] = self.to_lua(v)
            return t
        if isinstance(value, (list, tuple)):
            t = self.lua.table()
            for i, v in enumerate(value, start=1):
                t[i] = self.to_lua(v)
            return t
        return value

    def from_lua(self, value, depth=0):
        """Table Lua -> dict Python (clés entières gardées), sans fonctions ni fenêtres."""
        lupa = self._lupa
        rawget = self._rawget
        if lupa.lua_type(value) == "table":
            if depth > 40:
                return None
            out = {}
            for k, v in value.items():
                if lupa.lua_type(v) in ("function", "userdata", "thread"):
                    continue
                if lupa.lua_type(v) == "table" and lupa.lua_type(rawget(v, "_kind")) is not None:
                    continue  # une fenêtre gardée dans une variable : jamais enregistrée
                conv = self.from_lua(v, depth + 1)
                if conv is not None:
                    out[k] = conv
            return out
        if isinstance(value, (bool, int, float, str)):
            return value
        if isinstance(value, bytes):
            return value.decode("utf-8", "replace")
        return None

    # ---------------------------------------------------------------- démarrage
    def start(self):
        import lupa.lua51 as lupa  # Lua 5.1 « officiel » : mêmes limites que le jeu

        self._lupa = lupa
        # Le client du jeu tourne avec la locale C : %s, %a… ne connaissent que l'ASCII. Sans cela, la locale
        # Windows (cp1252) fait de l'octet 0xA0 une espace et coupe « à » (C3 A0) en deux dans les gsub.
        locale.setlocale(locale.LC_CTYPE, "C")
        self.lua = lupa.LuaRuntime(unpack_returned_tuples=True, register_eval=False)
        self.lua.execute(UTF8_LUA)
        g = self.lua.globals()
        g.WDS_W, g.WDS_H = self.size
        wds = self.lua.table()
        wds.missing = self._missing
        wds.measure = lambda text, size, width, lines=None: float(self.measure_fn(text, size, width, lines))
        wds.chat = self._chat
        wds.error = self._error
        wds.event = self._event
        wds.reload = lambda: setattr(self, "reload_requested", True)
        wds.mouseOver = lambda fid: fid == self.hover_id
        wds.startMoving = self._start_moving
        wds.stopMoving = lambda fid: setattr(self, "moving", None)
        wds.clock = lambda: int(time.time())
        wds.mods = lambda key: bool(self.mods.get(key))
        wds.cursor = lambda: (float(self.cursor[0]), float(self.cursor[1]))
        wds.openChat = lambda text: self._chat(f"(saisie proposée) {text}", 0.7, 0.7, 0.7, "system")
        wds.loadAddon = lambda name: self.load_addon(str(name))
        g.WDS = wds
        self._rawget = self.lua.eval("rawget")
        self.addons = find_addons(self.addon_roots)
        order = load_order(self.addons, self.wanted or sorted(self.addons))
        infos = []
        for name in order:
            toc = parse_toc(self.addons[name] / f"{name}.toc")
            infos.append(
                {
                    "name": name,
                    "title": plain(toc["meta"].get("Title", name)),
                    "notes": toc["meta"].get("Notes", ""),
                    "loaded": False,
                    "meta": toc["meta"],
                }
            )
        g.WDS_AddOns = self.to_lua(infos)
        g.WDS_P = self.to_lua(self.profile)
        for part in ("widgets.lua", "gameapi.lua"):
            self.lua.execute((LUA_DIR / part).read_text(encoding="utf-8"))
        g.WDS_Tick(0.0, 0.0)
        for name in order:
            self.load_addon(name)
        g.WDS_LoggedIn = True
        for event, args in (
            ("PLAYER_LOGIN", ()),
            ("PLAYER_ENTERING_WORLD", (True, False)),
            ("SPELLS_CHANGED", ()),
            ("BAG_UPDATE_DELAYED", ()),
            ("QUEST_LOG_UPDATE", ()),
            ("PLAYER_EQUIPMENT_CHANGED", (16, False)),
            ("UPDATE_FACTION", ()),
            ("PLAYER_MONEY", ()),
            ("ZONE_CHANGED_NEW_AREA", ()),
            ("PLAYER_TALENT_UPDATE", ()),
            ("SKILL_LINES_CHANGED", ()),
        ):
            self.fire(event, *args)
        self._chat(
            f"Connecté : {self.profile['player']['name']} ({self.profile.get('label', '')}), "
            f"{len(self.loaded)} addon(s) chargé(s).",
            1,
            1,
            0,
            "system",
        )

    def load_addon(self, name: str) -> bool:
        if name in self.loaded or name not in self.addons:
            return name in self.loaded
        folder = self.addons[name]
        toc = parse_toc(folder / f"{name}.toc")
        account_vars = [v.strip() for v in toc["meta"].get("SavedVariables", "").split(",") if v.strip()]
        char_vars = [v.strip() for v in toc["meta"].get("SavedVariablesPerCharacter", "").split(",") if v.strip()]
        self.saved_names[name] = (account_vars, char_vars)
        for base in (self.account_sv, self.char_sv):
            path = base / f"{name}.lua"
            if path.is_file():
                try:
                    self.lua.execute(path.read_text(encoding="utf-8", errors="replace"))
                except Exception as e:  # noqa: BLE001 - fichier abîmé : noté, jamais bloquant
                    self._error(f"SavedVariables {name}", str(e))
        ns = self.lua.table()
        loader = self.lua.eval(
            "function(src, chunk, name, ns) local f, err = loadstring(src, chunk) "
            "if not f then return false, err end local ok, e = pcall(f, name, ns) return ok, e end"
        )
        for rel in toc["files"]:
            path = folder / rel
            if rel.lower().endswith(".xml"):
                self._missing("fichier XML (non lu)", f"{name}/{rel}")
                continue
            if not path.is_file():
                self._error(name, f"fichier introuvable : {rel}")
                continue
            src = path.read_text(encoding="utf-8-sig", errors="replace")
            ok, err = loader(src, f"@Interface/AddOns/{name}/{rel}", name, ns)
            if not ok:
                self._error(f"{name}/{rel}", str(err))
        self.loaded.append(name)
        addons = self.lua.globals().WDS_AddOns
        for i in range(1, len(addons) + 1):
            if addons[i].name == name:
                addons[i].loaded = True
        self.fire("ADDON_LOADED", name)
        return True

    # ---------------------------------------------------------------- vie de la session
    def fire(self, event, *args):
        return self.lua.globals().WDS_FireEvent(event, *args)

    def tick(self, elapsed: float = 0.016):
        """Avance l'horloge du jeu : minuteries (C_Timer) puis OnUpdate des fenêtres visibles."""
        self.clock += max(0.0, float(elapsed))
        self.lua.globals().WDS_Tick(self.clock, float(elapsed))

    def run_for(self, seconds: float, step: float = 0.1):
        """Avance l'horloge du jeu sans attendre (tests, MCP) : 10 s de jeu prennent quelques millisecondes."""
        steps = max(1, int(round(seconds / step)))
        for _ in range(steps):
            self.tick(step)

    def command(self, text: str) -> None:
        """Ligne tapée dans la discussion : commande (/ha, /reload…) ou message."""
        text = str(text or "").strip()
        if not text:
            return
        self._chat(f"> {text}", 0.6, 0.8, 1, "input")
        if text.startswith("/"):
            self.lua.globals().WDS_SlashCommand(text)
        else:
            self.lua.globals().SendChatMessage(text, "SAY")

    def save_variables(self) -> list[str]:
        """PLAYER_LOGOUT puis écriture des SavedVariables (compte et personnage), comme à la déconnexion du jeu."""
        self.fire("PLAYER_LOGOUT")
        written = []
        g = self.lua.globals()
        for name, (account_vars, char_vars) in self.saved_names.items():
            for base, names in ((self.account_sv, account_vars), (self.char_sv, char_vars)):
                if not names:
                    continue
                values = {}
                for var in names:
                    value = g[var]
                    try:
                        values[var] = self.from_lua(value) if value is not None else None
                    except UnicodeDecodeError:
                        bad = self.lua.table()
                        fixed = g.WDS_Utf8Copy(value, var, bad)
                        where = ", ".join(str(b) for b in list(bad.values())[:5])
                        self._error(f"SavedVariables {name}", f"texte UTF-8 invalide (caractère coupé) : {where}")
                        values[var] = self.from_lua(fixed)
                base.mkdir(parents=True, exist_ok=True)
                path = base / f"{name}.lua"
                path.write_text(serialize_saved(values), encoding="utf-8", newline="\n")
                written.append(str(path))
        return written

    def stop(self):
        if self.lua is not None:
            self.save_variables()

    # ---------------------------------------------------------------- souris, clavier
    def _start_moving(self, fid):
        f = self.lua.globals().WDS_ById(fid)
        if f is None:
            return
        left, bottom, _w, _h = self.lua.globals().WDS_Rect(f)
        self.moving = {"id": fid, "grab": (self.cursor[0] - (left or 0), self.cursor[1] - (bottom or 0))}

    def drag_to(self, x, y):
        """Fenêtre en cours de déplacement (StartMoving) : suit la souris, ancrée en bas à gauche."""
        self.cursor = (x, y)
        if not self.moving:
            return
        g = self.lua.globals()
        f = g.WDS_ById(self.moving["id"])
        if f is None:
            return
        f.ClearAllPoints(f)
        gx, gy = self.moving["grab"]
        f.SetPoint(f, "BOTTOMLEFT", g.UIParent, "BOTTOMLEFT", x - gx, y - gy)

    def frame(self, fid):
        return self.lua.globals().WDS_ById(fid)

    def script(self, fid, name, *args):
        f = self.frame(fid)
        if f is not None:
            self.lua.globals().WDS_RunScript(f, name, *args)

    def click(self, fid, button="LeftButton"):
        f = self.frame(fid)
        if f is None:
            return
        g = self.lua.globals()
        if f._kind == "EditBox":
            g.WDS_Focus = f
            g.WDS_RunScript(f, "OnEditFocusGained")
            return
        g.WDS_RunScript(f, "OnMouseDown", button)
        if f._kind in ("Button", "CheckButton"):
            g.WDS_Click(f, button)
        g.WDS_RunScript(f, "OnMouseUp", button)

    def type_text(self, text: str):
        g = self.lua.globals()
        f = g.WDS_Focus
        if f is None:
            return False
        for ch in text:
            g.WDS_RunScript(f, "OnChar", ch)
        f.SetText(f, (f.GetText(f) or "") + text)
        return True

    def key(self, name: str):
        """Touche spéciale dans le champ actif : ENTER, ESCAPE, BACKSPACE, TAB."""
        g = self.lua.globals()
        f = g.WDS_Focus
        if f is None:
            return False
        if name == "BACKSPACE":
            f.SetText(f, (f.GetText(f) or "")[:-1])
        elif name == "ENTER":
            g.WDS_RunScript(f, "OnEnterPressed")
        elif name == "ESCAPE":
            g.WDS_RunScript(f, "OnEscapePressed")
            g.WDS_Focus = None
        elif name == "TAB":
            g.WDS_RunScript(f, "OnTabPressed")
        return True

    def hover(self, fid):
        """Survol : OnLeave de l'ancienne fenêtre, OnEnter de la nouvelle."""
        if fid == self.hover_id:
            return
        if self.hover_id is not None:
            self.script(self.hover_id, "OnLeave")
        self.hover_id = fid
        if fid is not None:
            self.script(fid, "OnEnter")

    def wheel(self, fid, delta):
        self.script(fid, "OnMouseWheel", delta)

    def drag_start(self, fid, button="LeftButton"):
        self.script(fid, "OnDragStart", button)

    def drag_stop(self, fid):
        self.script(fid, "OnDragStop")
        self.moving = None

    def draw_list(self) -> list:
        return [self.from_lua(item) for item in self.lua.globals().WDS_DrawList(self.hover_id).values()]

    # ---------------------------------------------------------------- inspection (MCP, tests)
    def frames(self, visible_only=True, named_only=False) -> list[dict]:
        g = self.lua.globals()
        out = []
        for f in g.WDS_Frames.values():
            if named_only and not f._name:
                continue
            visible = bool(g.WDS_IsVisible(f))
            if visible_only and not visible:
                continue
            rect = g.WDS_Rect(f)
            if f._kind in ("Texture", "Line", "MaskTexture"):
                continue
            entry = {
                "id": int(f._id),
                "kind": str(f._kind),
                "name": f._name,
                "visible": visible,
                "rect": [round(float(v), 1) for v in rect] if rect and rect[0] is not None else None,
            }
            if f._kind == "FontString":
                if not f._text:
                    continue
                entry["text"] = plain(f._text)
            elif f._kind in ("Button", "CheckButton") and f._fs is not None and f._fs._text:
                entry["text"] = plain(f._fs._text)
            out.append(entry)
        return out

    def find_frame(self, text_or_name: str):
        """Fenêtre visible par nom global ou par texte affiché (bouton, libellé) ; renvoie son id ou None."""
        needle = str(text_or_name).lower()
        g = self.lua.globals()
        named = g[text_or_name]
        if self._lupa.lua_type(named) == "table" and named._id is not None:
            return int(named._id)
        for f in self.frames():
            if needle in str(f.get("text", "")).lower() or needle == str(f.get("name") or "").lower():
                if f["kind"] == "FontString":
                    parent = self.frame(f["id"])._parent
                    return int(parent._id) if parent is not None else f["id"]
                return f["id"]
        return None


def default_measure(font_for_size):
    """Mesure par pygame (largeur d'une ligne, ou hauteur une fois le texte replié dans une largeur)."""

    def measure(text, size, width, lines=None):
        font = font_for_size(int(size or 12))
        text = plain(text)
        if not lines:
            return max((font.size(part)[0] for part in text.split("\n")), default=0)
        width = float(width or 0)
        rows = 0
        for para in text.split("\n"):
            if width <= 0:
                rows += 1
                continue
            line = ""
            count = 1
            for word in para.split(" "):
                trial = (line + " " + word).strip()
                if font.size(trial)[0] > width and line:
                    count += 1
                    line = word
                else:
                    line = trial
            rows += count
        return rows * font.get_linesize()

    return measure


def wtf_path(install_dir: Path, folder: str) -> Path:
    return Path(install_dir) / folder / "WTF"


__all__ = [
    "Runtime",
    "parse_toc",
    "find_addons",
    "load_order",
    "serialize_saved",
    "plain",
    "default_measure",
    "wtf_path",
]

"""
WowDevSandbox : combat simulé contre une créature.

Chaque action passe par COMBAT_LOG_EVENT_UNFILTERED (les addons la voient comme en jeu) et, si la journalisation
du combat est active (/combatlog, /ha combatlog on, ou force_log), s'écrit aussi dans Logs/WoWCombatLog.txt au
format du jeu (journalisation avancée) : WoW Assistant (bestiaire, rapports) le lit comme un vrai journal.

Créature par défaut : le Geôlier de l'Ethereum (PNJ 23008), un clin d'œil. Tout est SIMULÉ (dégâts arbitraires).
"""

from __future__ import annotations

import random
import time
from pathlib import Path

MINE = 0x511  # joueur, à moi, amical
HOSTILE_NPC = 0xA48  # PNJ hostile, extérieur
DEFAULT_TARGET = {
    "npcId": 23008,
    "name": "Geôlier de l'Ethereum",
    "level": 70,
    "health": 18000,
    "mapId": 1953,
    "spellId": 32736,
    "spellName": "Frappe mortelle",
}


def _stamp(clock: float) -> str:
    t = time.localtime()
    ms = int((clock % 1) * 1000)
    return f"{t.tm_mon}/{t.tm_mday}/{t.tm_year} {time.strftime('%H:%M:%S', t)}.{ms:03d}-0"


def _q(text: str) -> str:
    return '"' + str(text).replace('"', "'") + '"'


class Fight:
    """Un combat : le joueur du profil contre une créature, jusqu'à la mort de la créature."""

    def __init__(
        self,
        runtime,
        target: dict | None = None,
        log_path: Path | None = None,
        force_log: bool = False,
        seed: int | None = None,
    ):
        self.rt = runtime
        self.t = dict(DEFAULT_TARGET, **(target or {}))
        self.log_path = Path(log_path) if log_path else None
        self.force_log = force_log
        self.rng = random.Random(seed)  # noqa: S311 — combat simulé, pas de cryptographie
        p = runtime.profile["player"]
        self.me = {
            "guid": p["guid"],
            "name": f"{p['name']}-{p['realm'].replace(' ', '')}",
            "level": p["level"],
            "hp": p.get("healthMax", 1),
        }
        spawn = self.rng.randint(0x100000, 0xFFFFFF)
        self.t["guid"] = f"Creature-0-9999-0-1-{self.t['npcId']}-0000{spawn:06X}"
        self.hp = int(self.t["health"])
        spells = [s for s in runtime.profile.get("spells", []) if s.get("id") != 6603] or [
            {"id": 6603, "name": "Attaque"}
        ]
        self.spells = spells
        self.lines: list[str] = []
        self.events = 0

    # ------------------------------------------------------------------ écriture
    def _logging(self) -> bool:
        if self.force_log:
            return True
        try:
            return bool(self.rt.lua.globals().LoggingCombat())
        except Exception:  # noqa: BLE001
            return False

    def _advanced(self, who: str) -> list:
        if who == "me":
            return [
                self.me["guid"],
                "0000000000000000",
                self.me["hp"],
                self.me["hp"],
                1000,
                1000,
                5000,
                0,
                0,
                100,
                100,
                0,
                "-8833.0",
                "622.0",
                self.rt.profile["zone"]["mapId"],
                "1.0",
                self.me["level"],
            ]
        return [
            self.t["guid"],
            "0000000000000000",
            max(0, self.hp),
            self.t["health"],
            500,
            0,
            3000,
            0,
            0,
            0,
            0,
            0,
            "-8830.0",
            "620.0",
            self.t["mapId"],
            "3.1",
            self.t["level"],
        ]

    def _emit(self, event: str, src: str, dst: str, spell=None, adv: str | None = None, tail=()):
        units = {"me": (self.me["guid"], self.me["name"], MINE), "mob": (self.t["guid"], self.t["name"], HOSTILE_NPC)}
        sg, sn, sf = units[src] if src else ("0000000000000000", "nil", 0)
        dg, dn, df = units[dst] if dst else ("0000000000000000", "nil", 0)
        spell_args = [spell["id"], spell["name"], 1] if spell else []
        # événement vu par les addons (sans la partie « avancée »)
        lua_tail = [None if v == "nil" else v for v in tail]
        self.rt.lua.globals().WDS_CombatEvent(
            self.rt.now(),
            event,
            False,
            sg,
            sn if sn != "nil" else None,
            sf,
            0,
            dg,
            dn if dn != "nil" else None,
            df,
            0,
            *spell_args,
            *lua_tail,
        )
        self.events += 1
        if self._logging() and self.log_path:
            fields = [
                event,
                sg,
                _q(sn) if sn != "nil" else "nil",
                hex(sf),
                "0x0",
                dg,
                _q(dn) if dn != "nil" else "nil",
                hex(df),
                "0x0",
            ]
            if spell:
                fields += [str(spell["id"]), _q(spell["name"]), "0x1"]
            if adv:
                fields += [str(v) for v in self._advanced(adv)]
            fields += [str(v) for v in tail]
            self.lines.append(f"{_stamp(self.rt.now())}  " + ",".join(fields))

    # ------------------------------------------------------------------ déroulé
    def run(self, max_seconds: float = 60.0, step: float = 1.5) -> dict:
        rt = self.rt
        rt.lua.globals().WDS_SetTarget(
            rt.to_lua(
                {
                    "name": self.t["name"],
                    "guid": self.t["guid"],
                    "level": self.t["level"],
                    "health": self.hp,
                    "healthMax": self.t["health"],
                    "hostile": True,
                    "isPlayer": False,
                    "classification": "normal",
                    "creatureType": "Humanoïde",
                }
            )
        )
        rt.fire("PLAYER_TARGET_CHANGED")
        rt.lua.globals().WDS_InCombat = True
        rt.fire("PLAYER_REGEN_DISABLED")
        if self._logging() and self.log_path:
            self.lines.append(
                f"{_stamp(rt.now())}  COMBAT_LOG_VERSION,22,ADVANCED_LOG_ENABLED,1,BUILD_VERSION,"
                f"{rt.profile.get('build', '0')},PROJECT_ID,{rt.profile.get('projectId', 1)}"
            )
        elapsed, n, dealt, taken = 0.0, 0, 0, 0
        while self.hp > 0 and elapsed < max_seconds:
            spell = self.spells[n % len(self.spells)]
            self._emit("SPELL_CAST_SUCCESS", "me", "mob", spell, "me")
            amount = self.rng.randint(900, 2200) * max(1, self.me["level"] // 10)
            crit = self.rng.random() < 0.25
            if crit:
                amount = int(amount * 2)
            over = max(0, amount - self.hp)
            self.hp -= amount
            dealt += amount
            self._emit(
                "SPELL_DAMAGE",
                "me",
                "mob",
                spell,
                "mob",
                (amount, amount, over, 1, 0, 0, 0, 0, 1 if crit else "nil", "nil", "nil"),
            )
            if self.hp > 0:
                if n % 3 == 2:
                    mob_spell = {"id": self.t["spellId"], "name": self.t["spellName"]}
                    self._emit("SPELL_CAST_SUCCESS", "mob", "me", mob_spell, "mob")
                    hit = self.rng.randint(300, 900)
                    self._emit(
                        "SPELL_DAMAGE", "mob", "me", mob_spell, "me", (hit, hit, -1, 1, 0, 0, 0, 0, "nil", "nil", "nil")
                    )
                else:
                    hit = self.rng.randint(150, 500)
                    self._emit(
                        "SWING_DAMAGE", "mob", "me", None, "mob", (hit, hit, -1, 1, 0, 0, 0, 0, "nil", "nil", "nil")
                    )
                taken += hit
            rt.run_for(step, step / 3)
            elapsed += step
            n += 1
        killed = self.hp <= 0
        if killed:
            self._emit("PARTY_KILL", "me", "mob")
            self._emit("UNIT_DIED", None, "mob", tail=(0,))
        rt.lua.globals().WDS_InCombat = False
        rt.fire("PLAYER_REGEN_ENABLED")
        rt.lua.globals().WDS_SetTarget(None)
        rt.fire("PLAYER_TARGET_CHANGED")
        written = 0
        if self.lines and self.log_path:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.log_path, "a", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(self.lines) + "\n")
            written = len(self.lines)
        rt._chat(
            f"Combat simulé : {self.t['name']} {'vaincu' if killed else 'toujours debout'} en {elapsed:.0f} s "
            f"({dealt} dégâts infligés, {taken} subis, {self.events} événements, {written} lignes de journal).",
            1,
            0.82,
            0,
            "system",
        )
        return {
            "cible": self.t["name"],
            "vaincu": killed,
            "secondes": round(elapsed, 1),
            "degats_infliges": dealt,
            "degats_subis": taken,
            "evenements": self.events,
            "lignes_journal": written,
            "journal": str(self.log_path) if written else "",
        }


__all__ = ["Fight", "DEFAULT_TARGET"]

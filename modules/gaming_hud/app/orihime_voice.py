"""
Packs de voix d'Orihime : un petit addon « Orihime_Voix_<nom> » avec une ou plusieurs répliques par événement.

Trois sources, qu'on peut mélanger et compléter au fil du temps (un nouveau son demande de relancer le jeu) :
- **synthèse** : Piper en local (par défaut la voix féminine `fr_FR-siwis-medium`, la même que celle d'Hermes
  quand « Utiliser la voix d'Orihime pour Hermes » est choisi), ou un profil de la voix du Hub ;
- **voix convertie** : un profil du Hub qui convertit (kNN-VC) vers une voix enregistrée **avec consentement** — la
  vérification du consentement reste celle du Hub, ce module ne fait qu'appeler le profil ;
- **vos répliques** : des fichiers audio (wav, mp3, ogg…) que Whisper écoute pour les ranger dans le bon événement.

Les sons sont écrits en MP3 (encodeur LAME de PyAV) : `PlaySoundFile` du jeu lit le MP3 et l'Ogg Vorbis, et la
bibliothèque PyAV fournie n'a que l'encodeur Vorbis expérimental. Chaque pack garde ses crédits (voix et licence).
"""

import io
import json
import os
import re
import shutil
import unicodedata

PACK_PREFIX = "Orihime_Voix_"
DEFAULT_VOICE = "fr_FR-siwis-medium"
VOICE_CREDITS = {
    "fr_FR-siwis-medium": "Piper (MIT) — voix siwis, corpus SIWIS (CC-BY 4.0), rhasspy/piper-voices",
    "fr_FR-upmc-medium": "Piper (MIT) — voix upmc (CC-BY-SA 4.0), rhasspy/piper-voices",
    "fr_FR-gilles-low": "Piper (MIT) — voix gilles (CC0), rhasspy/piper-voices",
    "fr_FR-mls-medium": "Piper (MIT) — voix mls (CC-BY 4.0), rhasspy/piper-voices",
}

# Répliques par défaut (écrites pour AetherTwin) ; plusieurs par événement, l'addon en tire une au hasard
LINES = {
    "interruption": ["Interromps !", "Coupe son sort !", "Interruption, maintenant !"],
    "pv_bas": ["Attention, ta vie est basse !", "Tes points de vie chutent !"],
    "ressource_basse": ["Mana basse.", "Il te reste peu de mana."],
    "proc": ["Proc !", "C'est le moment !"],
    "aggro": ["Tu as l'aggro !", "Il te cible, recule !"],
    "dissipation": ["Dissipe !", "Un allié a besoin d'une dissipation."],
    "allie_mort": ["Un allié est tombé.", "On a perdu quelqu'un."],
    "regle": ["Attention !"],
    "timer": ["Prépare-toi.", "Ça arrive dans cinq secondes."],
    "avertissement": ["Attention au boss !", "Le boss prépare quelque chose."],
    "fin_combat": ["Combat terminé.", "C'est fini, bien joué."],
}
# Mots qui aident Whisper à ranger une réplique enregistrée
KEYWORDS = {
    "interruption": ["interromp", "coupe", "interruption", "kick"],
    "pv_bas": ["vie", "points de vie", "soigne", "pv"],
    "ressource_basse": ["mana", "ressource", "energie", "rage"],
    "proc": ["proc", "moment", "maintenant"],
    "aggro": ["aggro", "menace", "cible", "recule"],
    "dissipation": ["dissip", "purifi", "malediction", "poison"],
    "allie_mort": ["mort", "tombe", "perdu"],
    "timer": ["prepare", "arrive", "secondes"],
    "avertissement": ["boss", "attention", "prepare quelque"],
    "fin_combat": ["fini", "termine", "bien joue", "victoire"],
}


def _plain(text):
    text = unicodedata.normalize("NFD", (text or "").lower())
    return re.sub(r"[^a-z0-9 ]", " ", "".join(c for c in text if unicodedata.category(c) != "Mn"))


def pack_name(name):
    name = re.sub(r"[^A-Za-z0-9_]", "_", _plain(name).strip().replace(" ", "_"))[:30].strip("_")
    return name or "voix"


def match_event(transcript):
    """L'événement le plus proche d'une réplique entendue (mots-clés puis répliques par défaut), ou None."""
    heard = _plain(transcript)
    if not heard.strip():
        return None
    best, score = None, 0.0
    words = set(heard.split())
    for event, keys in KEYWORDS.items():
        s = sum(2.0 for k in keys if k in heard)
        for line in LINES.get(event, []):
            ref = set(_plain(line).split())
            if ref:
                s += len(ref & words) / len(ref)
        if s > score:
            best, score = event, s
    return best if score >= 1.0 else None


# --------------------------------------------------------------------------- audio
def decode_pcm(audio, rate):
    """N'importe quel son (octets wav, mp3, ogg…) -> échantillons int16 mono à `rate` Hz (PyAV)."""
    import av
    import numpy as np

    src = av.open(io.BytesIO(audio))
    resampler = av.AudioResampler(format="s16", layout="mono", rate=rate)
    chunks = []
    for frame in src.decode(audio=0):
        for out in resampler.resample(frame):
            chunks.append(out.to_ndarray().reshape(-1))
    for out in resampler.resample(None):
        chunks.append(out.to_ndarray().reshape(-1))
    src.close()
    return np.concatenate(chunks) if chunks else np.zeros(rate // 100, dtype=np.int16)


def to_wav(audio, rate=16000):
    """N'importe quel son -> WAV mono 16 bits (ce que Whisper attend)."""
    import wave

    pcm = decode_pcm(audio, rate)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


def to_mp3(audio):
    """N'importe quel son (octets wav, mp3, ogg…) -> MP3 mono 44,1 kHz (PyAV + LAME)."""
    import av
    import numpy as np

    pcm = decode_pcm(audio, 44100)
    buf = io.BytesIO()
    dst = av.open(buf, "w", format="mp3")
    stream = dst.add_stream("libmp3lame", rate=44100)
    stream.layout = "mono"
    stream.bit_rate = 96000
    frame = av.AudioFrame.from_ndarray(pcm.reshape(1, -1).astype(np.int16), format="s16", layout="mono")
    frame.rate = 44100
    for packet in stream.encode(frame):
        dst.mux(packet)
    for packet in stream.encode(None):
        dst.mux(packet)
    dst.close()
    return buf.getvalue()


# --------------------------------------------------------------------------- sources de voix
def piper_synth(folder, voice=DEFAULT_VOICE, speaker=0, speed=1.05):
    """Fonction texte -> wav, avec Piper installé par le Hub (data/voice/piper)."""
    from modules.voice.engines import PiperEngine

    engine = PiperEngine(os.path.abspath(folder))  # Piper tourne dans son dossier : chemin absolu
    return lambda text: engine.synthesize(text, voice, speed=speed, speaker=speaker)


def hub_synth(base_url, profile=""):
    """Fonction texte -> wav par la voix du Hub (profil choisi ; une voix convertie garde ses règles d'accord)."""
    import urllib.request

    base = (base_url or "http://127.0.0.1:5750").rstrip("/")
    if base.endswith("/v1"):
        base = base[:-3]

    def synth(text):
        body = {"input": text}
        if profile:
            body["voice"] = profile
        req = urllib.request.Request(  # noqa: S310 - adresse locale choisie par l'utilisateur
            base + "/v1/audio/speech",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=120) as r:  # noqa: S310 - adresse locale choisie par l'utilisateur
            return r.read(30_000_000)

    return synth


def find_piper(*candidates):
    """Dossier Piper du Hub (contenant piper/piper.exe et voices/) parmi les candidats, ou None."""
    for c in candidates:
        if c and os.path.isfile(os.path.join(c, "piper", "piper.exe")) and os.path.isdir(os.path.join(c, "voices")):
            return c
    return None


# --------------------------------------------------------------------------- pack
class VoicePack:
    """Un pack sur disque (hors du jeu) : pack.json + sons/*.mp3 ; `install` le copie dans AddOns."""

    def __init__(self, root, name, label="", credit=""):
        self.name = pack_name(name)
        self.dir = os.path.join(root, PACK_PREFIX + self.name)
        self.manifest = {"name": self.name, "label": label or name, "credit": credit, "events": {}}
        path = os.path.join(self.dir, "pack.json")
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                self.manifest.update(json.load(f))
            if credit and credit not in self.manifest.get("credit", ""):
                self.manifest["credit"] = "; ".join(x for x in (self.manifest.get("credit"), credit) if x)

    @property
    def events(self):
        return self.manifest["events"]

    def add(self, event, audio, text="", source=""):
        """Ajoute une réplique (octets audio) à l'événement ; rend le nom du fichier."""
        os.makedirs(os.path.join(self.dir, "sons"), exist_ok=True)
        lines = self.events.setdefault(event, [])
        index = 1 + max([int(m.group(1)) for x in lines if (m := re.search(r"_(\d+)\.mp3$", x["file"]))] or [0])
        name = f"{event}_{index}.mp3"
        with open(os.path.join(self.dir, "sons", name), "wb") as f:
            f.write(to_mp3(audio))
        lines.append({"file": name, "text": text, "source": source})
        return name

    def remove(self, event, file):
        lines = self.events.get(event, [])
        self.events[event] = [x for x in lines if x["file"] != file]
        try:
            os.remove(os.path.join(self.dir, "sons", file))
        except OSError:
            pass

    def synthesize(self, synth, lines=None, source="synthèse", replace=False):
        """Fabrique les répliques par défaut (ou `lines`) avec `synth(texte) -> wav`. Rend le nombre de sons écrits."""
        n = 0
        for event, texts in (lines or LINES).items():
            if replace:
                for x in list(self.events.get(event, [])):
                    if x.get("source") == source:
                        self.remove(event, x["file"])
            have = {x.get("text") for x in self.events.get(event, [])}
            for text in texts:
                if text in have:
                    continue
                self.add(event, synth(text), text, source)
                n += 1
        return n

    def import_files(self, paths, transcribe, event=None):
        """Range vos répliques (Whisper écoute chaque fichier, sauf `event` imposé) ; rend [(fichier, événement)]."""
        out = []
        for path in paths:
            with open(path, "rb") as f:
                audio = f.read()
            text = ""
            target = event
            if target is None:
                text = (transcribe(to_wav(audio)) or {}).get("text", "") if transcribe else ""
                target = match_event(text)
            if target:
                self.add(target, audio, text, "enregistrement")
            out.append((os.path.basename(path), target))
        return out

    def lua(self):
        events = {e: [x["file"] for x in lines] for e, lines in self.events.items() if lines}
        from orihime import lua_value

        return (
            "-- Pack de voix d'Orihime, fabriqué par WoW Assistant.\n"
            f"-- Crédits : {self.manifest.get('credit') or 'vos enregistrements'}\n"
            "if not OrihimeNS then return end\n"
            f'OrihimeNS.RegisterVoice("{self.name}", '
            + lua_value(
                {
                    "label": self.manifest.get("label") or self.name,
                    "credit": self.manifest.get("credit") or "",
                    "base": f"Interface\\AddOns\\{PACK_PREFIX}{self.name}\\sons\\",
                    "events": events,
                }
            )
            + ")\n"
        )

    def save(self):
        os.makedirs(self.dir, exist_ok=True)
        with open(os.path.join(self.dir, "pack.json"), "w", encoding="utf-8") as f:
            json.dump(self.manifest, f, ensure_ascii=False, indent=1)
        with open(os.path.join(self.dir, "pack.lua"), "w", encoding="utf-8", newline="\n") as f:
            f.write(self.lua())
        toc = (
            "## Interface: 11509, 20506, 50504, 120107, 120105, 120100, 120007, 16001\n"
            f"## Title: Orihime - voix {self.manifest.get('label') or self.name}\n"
            f"## Notes: Pack de voix d'Orihime. {self.manifest.get('credit') or ''}\n"
            "## Dependencies: Orihime\n"
            "## IconTexture: Interface\\AddOns\\Orihime\\Media\\icon_voix\n\npack.lua\n"
        )
        with open(os.path.join(self.dir, f"{PACK_PREFIX}{self.name}.toc"), "w", encoding="utf-8", newline="\n") as f:
            f.write(toc)

    def count(self):
        return sum(len(v) for v in self.events.values())

    def install(self, roots):
        """Copie le pack dans chaque dossier AddOns (les sons nouveaux demandent de relancer le jeu)."""
        self.save()
        done = []
        for root in roots:
            target = os.path.join(root, PACK_PREFIX + self.name)
            try:
                if os.path.isdir(target):
                    shutil.rmtree(target)
                shutil.copytree(self.dir, target, ignore=shutil.ignore_patterns("pack.json"))
                done.append(target)
            except OSError:
                continue
        return done


def list_packs(root):
    out = []
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return out
    for d in names:
        if d.startswith(PACK_PREFIX) and os.path.isfile(os.path.join(root, d, "pack.json")):
            out.append(VoicePack(root, d[len(PACK_PREFIX) :]))
    return out

"""Bouton Son du dictionnaire : prononcer un mot avec une voix installée sur ce PC.

Ordre de choix, tout en local (rien n'est envoyé en ligne) :

1. **Voix de Windows « OneCore »** (celles de Paramètres › Heure et langue › Voix), lues par l'API
   Windows.Media.SpeechSynthesis depuis PowerShell. Ce sont les voix que les navigateurs voient, mais ici le Hub
   les utilise lui-même : le son marche aussi dans une fenêtre sans synthèse vocale (navigateur intégré, WebView).
2. **Voix Piper** du module voice (`data/voice/piper/voices`), si l'une parle la langue demandée.

Sans voix pour la langue, on le dit et on explique où l'ajouter ; jamais de voix d'une autre langue à la place.
Le texte passe par l'entrée standard de PowerShell, jamais par la ligne de commande.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
PIPER_DIR = REPO_ROOT / "data" / "voice" / "piper"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MAX_CHARS = 200
LANGS = {"ja": "japonais", "zh": "chinois", "ko": "coréen", "vi": "vietnamien", "th": "thaï"}
INSTALL_HINT = ("Windows : Paramètres › Heure et langue › Voix › Ajouter des voix (ou Langue › ajouter la langue "
                "avec « Synthèse vocale ») ; il faut les droits d'administrateur. Rouvre ensuite le dictionnaire.")

_WINRT = (
    "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
    "[Console]::InputEncoding = [System.Text.Encoding]::UTF8; "
    "Add-Type -AssemblyName System.Runtime.WindowsRuntime; "
    "$null = [Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, "
    "ContentType = WindowsRuntime]; "
    "$all = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices; "
)
_LIST = _WINRT + "$all | ForEach-Object { $_.DisplayName + '|' + $_.Language + '|' + $_.Id }"
_SPEAK = _WINRT + (
    "$p = [Console]::In.ReadToEnd() | ConvertFrom-Json; "
    "$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and "
    "$_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | "
    "Select-Object -First 1; "
    "$s = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer; "
    "$s.Voice = $all | Where-Object Id -eq $p.voice | Select-Object -First 1; "
    "if (-not $s.Voice) { throw 'voix introuvable' }; "
    "$s.Options.SpeakingRate = [double]$p.rate; "
    "$t = $asTask.MakeGenericMethod([Windows.Media.SpeechSynthesis.SpeechSynthesisStream]).Invoke($null, "
    "@($s.SynthesizeTextToStreamAsync($p.text))); $t.Wait() | Out-Null; "
    "$in = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($t.Result); "
    "$out = [System.IO.File]::Create($p.out); $in.CopyTo($out); $out.Close(); $in.Close()"
)


def _ps(script: str, stdin: bytes = b"", timeout: float = 30) -> subprocess.CompletedProcess:
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],  # noqa: S607
                          input=stdin, capture_output=True, timeout=timeout, creationflags=NO_WINDOW, check=False)


def parse_onecore(lines: str) -> list[dict[str, str]]:
    out = []
    for line in lines.splitlines():
        parts = line.strip().split("|", 2)
        if len(parts) == 3 and parts[0] and parts[1]:
            out.append({"moteur": "windows", "nom": parts[0].replace("Microsoft ", ""), "langue": parts[1],
                        "id": parts[2]})
    return out


def onecore_voices() -> list[dict[str, str]]:
    if sys.platform != "win32":
        return []
    try:
        proc = _ps(_LIST)
    except (OSError, subprocess.TimeoutExpired):
        return []
    return parse_onecore(proc.stdout.decode("utf-8", "replace"))


def piper_voices(folder: Path = PIPER_DIR) -> list[dict[str, str]]:
    exe = folder / "piper" / "piper.exe"
    if not exe.is_file():
        return []
    out = []
    for model in sorted((folder / "voices").glob("*.onnx")):
        try:
            meta = json.loads(model.with_suffix(".onnx.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        code = str(meta.get("language", {}).get("code", "")).replace("_", "-")
        if code:
            out.append({"moteur": "piper", "nom": model.stem, "langue": code, "id": model.stem})
    return out


def all_voices() -> list[dict[str, str]]:
    return onecore_voices() + piper_voices()


def pick(voices: list[dict[str, str]], lang: str) -> dict[str, str] | None:
    """Première voix dont la langue commence par le code demandé (ja → ja-JP) ; Windows avant Piper."""
    lang = lang.lower()
    for engine in ("windows", "piper"):
        for v in voices:
            if v["moteur"] == engine and v["langue"].lower().split("-")[0] == lang:
                return v
    return None


def by_language(voices: list[dict[str, str]]) -> dict[str, dict[str, str] | None]:
    return {lang: pick(voices, lang) for lang in LANGS}


def _synth_onecore(text: str, voice_id: str, rate: float) -> bytes:
    fd, out = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    payload = json.dumps({"text": text, "voice": voice_id, "rate": rate, "out": out}).encode("utf-8")
    try:
        proc = _ps(_SPEAK, payload, timeout=60)
        data = Path(out).read_bytes() if Path(out).is_file() else b""
        if len(data) <= 44:
            raise RuntimeError("voix de Windows : " + (proc.stderr.decode("utf-8", "replace").strip()[:200]
                                                     or "sortie vide"))
        return data
    finally:
        try:
            os.remove(out)
        except OSError:
            pass


def _synth_piper(text: str, voice: str, rate: float) -> bytes:
    from modules.voice.engines import PiperEngine

    return PiperEngine(PIPER_DIR).synthesize(text, voice, rate)


def speak(text: str, lang: str, rate: float = 0.9, voices: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """Renvoie {audio: WAV en base64, voix, moteur} ou {absent: True, message} si aucune voix ne parle la langue."""
    text = " ".join(str(text).split())[:MAX_CHARS]
    if not text:
        raise ValueError("rien à prononcer")
    if lang not in LANGS:
        raise ValueError(f"langue inconnue : {lang!r}")
    voice = pick(all_voices() if voices is None else voices, lang)
    if voice is None:
        return {"absent": True, "langue": lang,
                "message": f"Aucune voix {LANGS[lang]} installée sur ce PC. {INSTALL_HINT}"}
    rate = max(0.5, min(2.0, float(rate)))
    synth = _synth_onecore if voice["moteur"] == "windows" else _synth_piper
    wav = synth(text, voice["id"], rate)
    return {"audio": base64.b64encode(wav).decode("ascii"), "format": "wav", "voix": voice["nom"],
            "moteur": voice["moteur"], "langue": voice["langue"]}

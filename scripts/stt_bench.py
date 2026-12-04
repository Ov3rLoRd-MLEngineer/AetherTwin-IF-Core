"""Banc de la dictée de WoW Assistant : taux d'erreur par mot (WER) de plusieurs réglages de Whisper.

    .venv\\Scripts\\python.exe scripts\\stt_bench.py --synth                 # phrases lues par les voix Piper locales
    .venv\\Scripts\\python.exe scripts\\stt_bench.py --dir <dossier>          # vos enregistrements : nom.wav + nom.txt
    .venv\\Scripts\\python.exe scripts\\stt_bench.py --record <dossier>       # enregistre les phrases types au micro

Réglages comparés : l'ancien (small sur le processeur, sans amorce) et le nouveau (large-v3-turbo sur la carte
graphique, amorce avec le vocabulaire du jeu), plus la correction par le modèle local avec --correct.
Les voix de synthèse sont plus nettes qu'une vraie voix : le chiffre qui compte vient de --dir.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
import time
import unicodedata
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "modules" / "gaming_hud" / "app"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(APP))

import voice  # noqa: E402

PHRASES = [
    "D'accord, tu peux me donner les cinq prochaines quêtes que je vais avoir à faire s'il te plaît ?",
    "Liste-les et donne-moi le total d'XP qu'elles vont me rapporter.",
    "Qu'est-ce que tu me conseilles de faire pour l'XP de mon druide ?",
    "Où se trouve le PNJ pour rendre la quête Agitation élémentaire ?",
    "Pose un point de route vers la reine mouche-cirrus.",
    "Est-ce que mon équipement est correct pour mon niveau ?",
    "Quels talents je devrais prendre en équilibre au prochain niveau ?",
    "Combien d'or j'ai sur ce personnage et dans la banque de bataillon ?",
    "Regarde mes sacs et dis-moi ce que je peux vendre à l'hôtel des ventes.",
    "C'est quoi le meilleur métier pour un druide qui débute ?",
    "J'ai fait un scan, tu peux analyser mes hauts faits et mes montures ?",
    "Résume mon dernier combat contre le boss et dis-moi pourquoi je suis mort.",
    "Je suis sur l'Île Vagabonde, quelle est la prochaine étape d'Aether Quest ?",
    "Est-ce qu'Orihime a vu des alliés morts pendant le donjon ?",
    "Donne-moi une rotation simple pour faire plus de dégâts en forme de félin.",
    "Je fais juste un test de détection de voix, pas la peine de répondre.",
    "Combien de temps il me reste avant la remise à zéro hebdomadaire ?",
    "Quelle réputation je dois monter pour débloquer la monture de la faction ?",
    "Hermes, explique-moi comment fonctionne la grande chambre forte.",
    "Merci Hermes, on reprend la quête de maître Shang Xi tout à l'heure.",
]
CONTEXT = {"words": ["Inoue", "Druide", "Pandaren", "Île de Zéphras", "Île Vagabonde", "Agitation élémentaire",
                     "La reine mouche-cirrus", "Le don de vue céleste", "maître Shang Xi", "Thendal"]}
VOICES = ["fr_FR-siwis-medium", "fr_FR-upmc-medium", "fr_FR-mls-medium", "fr_FR-gilles-low"]


def normalize(text: str) -> list[str]:
    text = unicodedata.normalize("NFC", text.lower()).replace("’", "'").replace("œ", "oe")
    text = re.sub(r"[^\w'+]+", " ", text)            # « donne-moi » = « donne moi » : le trait d'union ne compte pas
    text = re.sub(r"(?<=\w)'", "' ", text)          # « d'xp » -> « d' xp » : l'élision compte pour un mot
    return text.split()


def wer(reference: str, hypothesis: str) -> tuple[int, int]:
    """(erreurs, mots de référence) : distance d'édition sur les mots."""
    ref, hyp = normalize(reference), normalize(hypothesis)
    row = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        prev, row[0] = row[0], i
        for j, h in enumerate(hyp, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (r != h))
    return row[-1], len(ref)


def synth_set(folder: Path) -> list[tuple[Path, str]]:
    from modules.voice.engines import PiperEngine

    engine = PiperEngine(ROOT / "data" / "voice" / "piper")
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for i, text in enumerate(PHRASES):
        path = folder / f"phrase_{i:02d}.wav"
        if not path.exists():
            path.write_bytes(engine.synthesize(text, VOICES[i % len(VOICES)], speed=1.0))
        out.append((path, text))
    return out


def dir_set(folder: Path) -> list[tuple[Path, str]]:
    return [(wav, wav.with_suffix(".txt").read_text(encoding="utf-8").strip())
            for wav in sorted(folder.glob("*.wav")) if wav.with_suffix(".txt").exists()]


def record_set(folder: Path) -> None:
    import sounddevice as sd

    folder.mkdir(parents=True, exist_ok=True)
    for i, text in enumerate(PHRASES):
        input(f"\n[{i + 1}/{len(PHRASES)}] Entrée puis lisez : {text}\n")
        pcm = sd.rec(int(8 * voice.RATE), samplerate=voice.RATE, channels=1, dtype="int16")
        input("... Entrée quand vous avez fini.")
        sd.stop()
        data = pcm.tobytes().rstrip(b"\x00")
        with wave.open(str(folder / f"voix_{i:02d}.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(voice.RATE)
            w.writeframes(data)
        (folder / f"voix_{i:02d}.txt").write_text(text, encoding="utf-8")
    print(f"Enregistré dans {folder}")


class FakeSettings(dict):
    def get(self, key, default=None):
        return super().get(key, default)


def run(samples, model, device, prompt, correct=False):
    from faster_whisper import WhisperModel

    if device == "cuda":
        voice.register_nvidia_dlls()
    m = WhisperModel(model, device=device, compute_type="float16" if device == "cuda" else "int8")
    errors = words = 0
    started = time.time()
    worst = []
    settings = FakeSettings()
    for path, ref in samples:
        kwargs = dict(language="fr", vad_filter=True, beam_size=5, condition_on_previous_text=False)
        if prompt:
            kwargs.update(initial_prompt=voice.build_prompt(CONTEXT),
                          vad_parameters={"min_silence_duration_ms": 700, "speech_pad_ms": 400})
        segments, _ = m.transcribe(str(path), **kwargs)
        hyp = " ".join(s.text.strip() for s in segments).strip()
        if correct:
            hyp = voice.correct_transcript(hyp, [*voice.GAME_WORDS, *CONTEXT["words"]], settings)
        e, n = wer(ref, hyp)
        errors, words = errors + e, words + n
        if e:
            worst.append((e, ref, hyp))
    elapsed = (time.time() - started) / max(1, len(samples))
    del m
    return errors, words, elapsed, sorted(worst, reverse=True)[:5]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--synth", action="store_true")
    parser.add_argument("--dir", type=Path)
    parser.add_argument("--record", type=Path)
    parser.add_argument("--correct", action="store_true", help="ajoute la correction par le modèle local (Ollama)")
    parser.add_argument("--quick", action="store_true", help="seulement le nouveau réglage")
    args = parser.parse_args(argv)
    if args.record:
        record_set(args.record)
        return 0
    samples = dir_set(args.dir) if args.dir else synth_set(Path(tempfile.gettempdir()) / "aethertwin_stt_bench")
    if not samples:
        print("Aucun échantillon (nom.wav + nom.txt).")
        return 1
    gpu = "cuda" if voice.cuda_usable() else "cpu"
    configs = [] if args.quick else [("ancien : small, processeur, sans amorce", "small", "cpu", False, False)]
    configs.append((f"nouveau : large-v3-turbo, {gpu}, amorce du jeu", "large-v3-turbo", gpu, True, False))
    if args.correct:
        configs.append((f"nouveau + correction locale ({gpu})", "large-v3-turbo", gpu, True, True))
    print(f"{len(samples)} phrases, {sum(len(normalize(t)) for _, t in samples)} mots")
    for label, model, device, prompt, correct in configs:
        errors, words, per, worst = run(samples, model, device, prompt, correct)
        print(f"\n{label} : WER {100 * errors / words:.1f} % ({errors} erreurs / {words} mots), "
              f"{per:.2f} s par phrase")
        for e, ref, hyp in worst:
            print(f"  [{e}] attendu : {ref}\n      entendu : {hyp}")
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    sys.exit(main())

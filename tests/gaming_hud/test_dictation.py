"""Dictée de WoW Assistant (04/12) : vocabulaire du jeu donné à Whisper, marge d'écoute, correction facultative par le
modèle local (bornée), et banc de mesure (taux d'erreur par mot)."""
from __future__ import annotations

import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_game_vocabulary_comes_from_the_addon_snapshot() -> None:
    import voice

    snapshot = {"character": {"name": "Inoue", "class": "Druide", "zone": "Île de Zéphras", "subzone": ""},
                "quests": {"list": [{"title": "Agitation élémentaire", "zone": "Île de Zéphras"},
                                    {"title": "La reine mouche-cirrus"}]}}
    words = voice.game_vocabulary(snapshot)
    assert words[:3] == ["Inoue", "Druide", "Île de Zéphras"] and "La reine mouche-cirrus" in words
    assert voice.game_vocabulary(None) == [] and voice.game_vocabulary({"quests": "abîmé"}) == []
    prompt = voice.build_prompt({"words": words}, "Shang Xi, quête")
    assert prompt.startswith("Conversation en français avec Hermes")
    assert "Agitation élémentaire" in prompt and "Shang Xi" in prompt
    assert prompt.count("quête,") == 1                                       # pas de doublon
    long = voice.build_prompt({"words": [f"Quête numéro {i}" for i in range(200)]})
    assert len(long) <= voice.PROMPT_MAX_CHARS and long.endswith(".")


def test_whisper_gets_the_prompt_the_language_and_a_wider_beam(monkeypatch) -> None:
    import settings as settings_mod
    import voice

    seen = {}

    class FakeModel:
        def __init__(self, name, device="auto", compute_type="default"):
            seen.update(name=name, device=device, compute=compute_type)

        def transcribe(self, path, **kwargs):
            seen.update(kwargs)
            return [types.SimpleNamespace(text=" Liste-les. ")], None

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=FakeModel))
    monkeypatch.setattr(voice, "cuda_usable", lambda: True)
    s = settings_mod.Settings(path="inexistant.json")
    s.set("voice.stt.backend", "faster-whisper")
    s.set("voice.stt.fw_model", "large-v3-turbo")
    s.set("voice.stt.vocabulary", "Shang Xi")
    t = voice.Transcriber(s)
    t.context = lambda: {"words": ["Inoue"]}
    assert t.transcribe(b"RIFF") == "Liste-les."
    assert seen["name"] == "large-v3-turbo" and seen["device"] == "cuda" and seen["compute"] == "float16"
    assert seen["language"] == "fr" and seen["beam_size"] == 5 and seen["condition_on_previous_text"] is False
    assert "Inoue" in seen["initial_prompt"] and "Shang Xi" in seen["initial_prompt"]
    assert t.last_device == "carte graphique"
    t.context = lambda: 1 / 0                                                # contexte cassé : la dictée continue
    assert t.transcribe(b"RIFF") == "Liste-les." and "Inoue" not in seen["initial_prompt"]


def test_push_to_talk_keeps_the_end_of_the_last_word() -> None:
    import settings as settings_mod
    import voice

    s = settings_mod.Settings(path="inexistant.json")
    s.set("voice.enabled", True)
    s.set("voice.mode", "ptt")
    pressed = [True]
    vm = voice.VoiceManager(s, key_state=lambda vk: pressed[0],
                            transcriber=types.SimpleNamespace(transcribe=lambda wav: "ok", vocabulary=lambda: []),
                            speaker=types.SimpleNamespace(busy=False))
    finished = []
    vm._finish = lambda: finished.append(len(vm._buf))
    loud = (b"\x00\x40" * voice.BLOCK)
    for _ in range(20):                                                      # 1 s de parole touche enfoncée
        vm.process_block(loud)
    pressed[0] = False
    for _ in range(voice.PTT_TAIL_BLOCKS):                                    # touche relâchée : on écoute encore
        vm.process_block(loud)
        assert not finished
    vm.process_block(loud)
    assert finished == [20 + voice.PTT_TAIL_BLOCKS + 1]


def test_local_correction_only_fixes_words_and_never_answers() -> None:
    import voice

    settings = {"voice.stt.correct_model": "modele-local"}

    class S:
        def get(self, key, default=None):
            return settings.get(key, default)

    sent = []

    def post(reply):
        def fn(body):
            sent.append(body)
            return {"message": {"content": reply}}
        return fn

    words = ["quête", "Île Vagabonde"]
    heard = "sur l'île vagabonde tu n'as qu'une socket en cours"
    fixed = voice.correct_transcript(heard, words, S(), post=post("sur l'Île Vagabonde tu n'as qu'une quête en cours"))
    assert fixed == "sur l'Île Vagabonde tu n'as qu'une quête en cours"
    assert sent[0]["model"] == "modele-local" and "Île Vagabonde" in sent[0]["messages"][1]["content"]
    # le modèle répond à la question au lieu de corriger : refusé, la phrase d'origine part
    answer = "Bien sûr ! Voici les cinq prochaines quêtes de l'île avec leur XP détaillée pour toi"
    assert voice.correct_transcript("donne-moi les cinq prochaines quêtes", words, S(), post=post(answer)) \
        == "donne-moi les cinq prochaines quêtes"
    assert voice.correct_transcript("bonjour Hermes", words, S(), post=post("")) == "bonjour Hermes"

    def down(body):
        raise OSError("Ollama arrêté")
    assert voice.correct_transcript("bonjour Hermes", words, S(), post=down) == "bonjour Hermes"


def test_bench_counts_word_errors_like_a_human_would() -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    import stt_bench

    # majuscules, ponctuation et traits d'union ne sont pas des erreurs ; l'élision « d' » compte pour un mot
    assert stt_bench.wer("Liste-les et donne-moi le total d'XP.", "liste-les et donne moi le total d'XP") == (0, 9)
    assert stt_bench.wer("me les lister", "me la lister") == (1, 3)
    assert stt_bench.wer("une quête en cours", "une socket en cours") == (1, 4)
    assert stt_bench.wer("bonjour", "") == (1, 1)
    assert len(stt_bench.PHRASES) == 20

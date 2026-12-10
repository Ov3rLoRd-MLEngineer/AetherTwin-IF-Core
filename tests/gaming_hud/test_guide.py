"""Guide de démarrage : conseil de modèle selon la machine, pages, ouverture au premier lancement."""
import os

import pygame


def _guide():
    import guide
    return guide


def test_recommend_follows_the_hardware() -> None:
    g = _guide()
    big = g.recommend({"ram": 32, "nvidia": [("RTX", 24.0)]})
    assert big["models"][0] == "qwen3:30b"
    two = g.recommend({"ram": 32, "nvidia": [("A", 16.0), ("B", 16.0)]})
    assert two["models"][0] == "qwen3:30b" and "2 cartes" in two["title"]
    assert g.recommend({"ram": 32, "nvidia": [("RTX", 16.0)]})["models"][0] == "gpt-oss:20b"
    assert g.recommend({"ram": 16, "nvidia": [("GTX", 8.0)]})["models"][0] == "qwen3:8b"
    assert g.recommend({"ram": 32, "nvidia": []})["models"][0] == "qwen3:30b"          # processeur seul, MoE
    assert g.recommend({"ram": 16, "nvidia": []})["models"][0] == "qwen3:4b"
    assert g.recommend({"ram": 8, "nvidia": []})["models"] == ["qwen3:1.7b"]
    unified = g.recommend({"ram": 128, "nvidia": [], "unified": True})
    assert "gpt-oss:120b" in unified["models"] and "unifiée" in unified["title"]
    for rec in (big, two, unified):
        assert all(name in g.MODELS for name in rec["models"])


def test_unified_memory_is_detected_from_the_gpu_name(monkeypatch) -> None:
    g = _guide()
    monkeypatch.setattr(g, "_nvidia", lambda: [])
    monkeypatch.setattr(g, "_other_gpus", lambda: ["AMD Radeon(TM) 8060S Graphics"])
    monkeypatch.setattr(g, "_ram_gb", lambda: 128.0)
    hw = g.detect()
    assert hw["unified"] and hw["ram"] == 128.0


def test_pages_name_the_first_model_in_the_install_command() -> None:
    g = _guide()
    pages = g.pages({"ram": 16, "nvidia": [], "others": [], "threads": 8})
    assert len(pages) == 6
    install = dict(pages)["3. Installer le modèle (Ollama)"]
    assert "$ ollama pull qwen3:4b" in install
    assert any("2,5 Go" in line for line in dict(pages)["2. L'assistant IA : quel modèle pour votre PC ?"])
    assert g.pages(None)[2][1][0].startswith("Détection")


def test_guide_draws_and_closing_marks_it_seen(monkeypatch) -> None:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    g = _guide()
    monkeypatch.setattr(g, "detect", lambda: {"ram": 32, "nvidia": [("RTX", 24.0)], "others": [], "threads": 12})
    from llm import LLMClient
    from settings import Settings
    from ui import UI

    class Mem(Settings):
        def save(self):
            return True
    settings = Mem()
    ui = UI(settings=settings, llm=LLMClient(settings))
    m = g.open_guide(ui)
    m["hw"] = g.detect()
    for page in range(6):
        m["page"] = page
        g.draw(ui, m)
    assert ui.modal is m
    g._close(ui)
    assert ui.modal is None and settings.get("guide.seen") is True
    pygame.display.quit()

"""
Pont natif entre WoW Assistant et **Hermes Agent** (l'agent installé sur le PC : application Hermes, passerelle,
CLI `hermes`). WoW Assistant s'en sert comme coach : une conversation dédiée, la mémoire et les skills de Hermes,
et les données du jeu en direct grâce au serveur MCP `hermes_mcp.py`.

Deux façons de parler à Hermes, choisies automatiquement :
  - **API de la passerelle** (recommandé) : `http://127.0.0.1:<port>/api/sessions/{id}/chat/stream`. Une vraie
    session Hermes (visible dans l'application Hermes), réponse au fil de l'eau, outils utilisés affichés, et les
    demandes d'autorisation de Hermes (commande sensible) remontées dans WoW Assistant : rien n'est accordé sans
    un clic du joueur. Demande `API_SERVER_KEY` dans le `.env` de Hermes (bouton « Activer l'API »).
  - **CLI** (`hermes -z`, sans réglage) : une question = un lancement (≈ 20 s). Ce mode saute les autorisations de
    Hermes : on le limite donc à des outils sans danger (web, skills, mémoire, vision...) — pas de terminal, de
    fichiers ni de navigateur — plus les outils de jeu de WoW Assistant.

Les réglages de Hermes ne sont modifiés que par les boutons de l'onglet Hermes (le joueur clique), avec une copie
de sauvegarde du fichier touché. La clé de l'API n'est jamais affichée ni écrite ailleurs que dans le `.env` de
Hermes.
"""

import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

APP_DIR = os.path.dirname(os.path.abspath(__file__))
MCP_NAME = "wow_assistant"
MCP_SCRIPT = os.path.join(APP_DIR, "hermes_mcp.py")
SKILL_NAME = "wow-coach"
SKILL_SOURCE = os.path.join(APP_DIR, "hermes_skill", SKILL_NAME)
SKILL_CATEGORY = "gaming"
# outils autorisés en mode CLI (approbations sautées par Hermes) : rien qui exécute, écrive ou pilote le PC
SAFE_TOOLSETS = ("web", "skills", "memory", "session_search", "vision", "todo")
SESSION_TITLE = "WoW Assistant"
REASONING = (("low", "Rapide"), ("medium", "Équilibrée"), ("xhigh", "Poussée"), ("hermes", "Hermes"))
# Modèles dont le modèle de conversation refuse certains niveaux de réflexion (erreur 500 sinon) :
# Qwen4 n'accepte que xhigh, high, low et off, alors que Hermes envoie « medium » par défaut.
STRICT_EFFORTS = (("qwen4", ("xhigh", "high", "low", "off")),)


def effort_for(model, level):
    """Niveau de réflexion accepté par ce modèle ("" = laisser Hermes choisir, s'il n'y a pas de piège)."""
    name = (model or "").lower()
    for prefix, allowed in STRICT_EFFORTS:
        if name.startswith(prefix) and level not in allowed:
            return "high" if level in ("", "medium") else "low"
    return level


FAILED_MARKERS = ("couldn't finish this reply", "Your request was not processed", "Something went wrong")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def hermes_home():
    env = os.environ.get("HERMES_HOME")
    if env:
        return env
    local = os.path.join(os.environ.get("LOCALAPPDATA") or "", "hermes")
    if os.environ.get("LOCALAPPDATA") and os.path.isdir(local):
        return local
    return os.path.join(os.path.expanduser("~"), ".hermes")


def read_env(path):
    """Variables d'un fichier .env (KEY=VALUE, guillemets retirés). Valeurs gardées en mémoire seulement."""
    out = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                if key.startswith("export "):
                    key = key[7:].strip()
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                out[key] = value
    except OSError:
        pass
    return out


def _pid_alive(pid):
    if not pid:
        return False
    if sys.platform == "win32":
        import ctypes

        handle = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(handle)
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(int(pid), 0)
        return True
    except OSError:
        return False


def _port_open(port, host="127.0.0.1", timeout=0.3):
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True
    except (OSError, ValueError):
        return False


def mcp_registered(config_text, name=MCP_NAME):
    """Le serveur MCP figure-t-il dans config.yaml (section mcp_servers) ? Lecture texte, sans dépendance YAML."""
    inside = False
    for line in config_text.splitlines():
        if re.match(r"^mcp_servers\s*:", line):
            inside = True
            continue
        if inside and line and not line[0].isspace() and not line.lstrip().startswith("#"):
            inside = False
        if inside and re.match(rf"^\s+{re.escape(name)}\s*:", line):
            return True
    return False


MIN_CONTEXT = 64000  # Hermes refuse les modèles servis avec moins de contexte


def model_context(config_text, model):
    """Contexte réglé dans Hermes pour ce modèle (section providers), 0 si non précisé."""
    if not model:
        return 0
    lines = config_text.splitlines()
    for i, line in enumerate(lines):
        if re.match(rf"^(\s+)['\"]?{re.escape(model)}['\"]?\s*:\s*$", line):
            indent = len(line) - len(line.lstrip())
            for nxt in lines[i + 1 :]:
                if not nxt.strip():
                    continue
                if len(nxt) - len(nxt.lstrip()) <= indent:
                    break
                found = re.match(r"^\s+context_length\s*:\s*(\d+)", nxt)
                if found:
                    return int(found.group(1))
    return 0


def last_error(home, since):
    """Dernière erreur notée par Hermes (logs/errors.log) depuis l'heure `since` : « Type : message »."""
    path = os.path.join(home, "logs", "errors.log")
    try:
        with open(path, "rb") as f:
            f.seek(max(0, os.path.getsize(path) - 65536))
            tail = f.read().decode("utf-8", "replace")
    except OSError:
        return ""
    stamp, found = "", ""
    limit = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(since - 2))
    for line in tail.splitlines():
        head = re.match(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)", line)
        if head:
            stamp = head.group(1)
        err = re.match(r"^([A-Za-z_.]*(?:Error|Exception)): (.+)", line)
        if err and stamp >= limit:
            found = f"{err.group(1)}: {err.group(2)}"
    return found


def explain_error(text):
    """Erreurs connues de Hermes expliquées en français, avec quoi faire."""
    small = re.search(r"context window of ([\d,. ]+) tokens.*?minimum ([\d,. ]+)", text or "")
    if small:
        return (
            f"Le modèle de Hermes n'a que {small.group(1).strip()} jetons de contexte ; Hermes en demande au moins "
            f"{small.group(2).strip()}. Dans Hermes : Paramètres > Fournisseurs > Points de terminaison > "
            "Contexte : 64000 ou plus (assez de mémoire vidéo nécessaire)."
        )
    if "reasoning effort" in (text or "").lower():
        return (
            "Le modèle refuse le niveau de réflexion demandé par Hermes (souvent « high » avec Qwen 3.5). Onglet "
            "Hermes > Réflexion : Rapide ou Équilibrée ; dans Hermes, choisir Medium à côté du modèle."
        )
    if "Connection refused" in (text or "") or "ConnectError" in (text or ""):
        return "Hermes n'arrive pas à joindre son serveur de modèles (Ollama lancé ?). Détail : " + text[:200]
    tool = re.search(r'invalid tool call arguments for "([^"]+)"', text or "")
    if tool:
        return (
            f"Le modèle a écrit un appel de l'outil « {tool.group(1)} » mal formé (JSON coupé) et son serveur l'a "
            "refusé : ce n'est pas une panne de Hermes. Reposez la question ; si ça revient, Onglet Hermes > "
            "Réflexion : Équilibrée, ou une question plus courte."
        )
    if "No LLM provider configured for task=vision" in (text or ""):
        return (
            "Hermes n'a pas de modèle pour lire les images (vision). Envoyez sans capture, ou configurez la "
            "vision dans Hermes (hermes setup)."
        )
    return text


LOG_LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)")


def last_logged_error(since, home=None, max_bytes=200_000):
    """Dernière erreur notée par Hermes dans logs/errors.log depuis `since` (secondes epoch), ou "".
    Hermes signale parfois l'échec d'une réponse sans message : le détail n'est que dans son journal."""
    path = os.path.join(home or hermes_home(), "logs", "errors.log")
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - max_bytes))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return ""
    found = ""
    for line in lines:
        stamp = LOG_LINE.match(line)
        if not stamp or " ERROR " not in line:
            continue
        try:
            when = time.mktime(time.strptime(stamp.group(1), "%Y-%m-%d %H:%M:%S"))
        except ValueError:
            continue
        if when >= since - 1:
            found = line[len(stamp.group(0)) :].split(" ERROR ", 1)[-1].strip()
    return found


class HermesInfo:
    """État de Hermes sur ce PC (relu au plus toutes les 5 s)."""

    def __init__(self, home=None):
        self.home = home or hermes_home()
        self._at = 0.0
        self.state = {}
        self._key = ""

    def refresh(self, force=False):
        if not force and time.monotonic() - self._at < 5:
            return self.state
        self._at = time.monotonic()
        home = self.home
        exe = os.path.join(home, "bin", "hermes.exe" if sys.platform == "win32" else "hermes")
        if not os.path.isfile(exe):
            exe = shutil.which("hermes") or ""
        gateway = {}
        try:
            with open(os.path.join(home, "gateway_state.json"), encoding="utf-8") as f:
                gateway = json.load(f)
        except (OSError, ValueError):
            pass
        env = read_env(os.path.join(home, ".env"))
        self._key = env.get("API_SERVER_KEY", "")
        port = env.get("API_SERVER_PORT", "8642") or "8642"
        try:
            with open(os.path.join(home, "config.yaml"), encoding="utf-8", errors="replace") as f:
                config = f.read()
        except OSError:
            config = ""
        model = re.search(r"^model:\s*\n(?:\s+.*\n)*?\s+default:\s*['\"]?([^'\"\n]+)", config, re.M)
        base = re.search(r"^model:\s*\n(?:\s+.*\n)*?\s+base_url:\s*['\"]?([^'\"\s#]+)", config, re.M)
        enabled = env.get("API_SERVER_ENABLED", "").lower() in ("1", "true", "yes", "on")
        self.state = {
            "found": os.path.isdir(home) and (bool(exe) or bool(gateway)),
            "home": home,
            "exe": exe,
            "version": gateway.get("code_version", ""),
            "gateway": gateway.get("gateway_state") == "running" and _pid_alive(gateway.get("pid")),
            "model": model.group(1).strip() if model else "",
            "base_url": base.group(1).strip().rstrip("/") if base else "",
            "api_enabled": enabled,
            "api_key": bool(self._key),
            "api_port": int(port) if port.isdigit() else 8642,
            "api_up": enabled and bool(self._key) and _port_open(port),
            "skill": os.path.isfile(self.skill_path()) and (sync_skill(self) or True),
            "mcp": mcp_registered(config),
            "context": model_context(config, model.group(1).strip() if model else ""),
            "config": config,  # texte, pour le contexte d'un autre modèle
        }
        return self.state

    def key(self):
        return self._key

    def desktop_app(self):
        """Application de bureau Hermes (Hermes.exe), pour la relancer après l'activation de l'API."""
        base = os.path.join(self.home, "hermes-agent", "apps", "desktop", "release")
        for sub in ("win-unpacked", ""):
            path = os.path.join(base, sub, "Hermes.exe")
            if os.path.isfile(path):
                return path
        return ""

    def skill_path(self):
        return os.path.join(self.home, "skills", SKILL_CATEGORY, SKILL_NAME, "SKILL.md")


# ---------------------------------------------------------------------------------------------- réponses
class HermesJob:
    """Une question en cours. Compatible avec llm.Job (done, text, error) ; en plus : texte partiel au fil de
    l'eau, outils utilisés, demande d'autorisation en attente, session, mode utilisé."""

    def __init__(self, transport):
        self.transport = transport
        self.done = False
        self.text = ""
        self.error = ""
        self.events = []  # [(heure, genre, texte)] : outils, réflexion, autorisations
        self.approval = None  # {"run_id", "command", "description", "choices"} en attente du joueur
        self.clarify = None  # question de Hermes au joueur {"run_id", "question", "choices", ...} (Hermes 1.0)
        self.session_id = ""
        self.run_id = ""
        self.started = time.time()
        self.stopped = False
        self._proc = None

    def note(self, kind, text):
        self.events.append((time.time(), kind, text))
        del self.events[:-40]

    def status(self):
        if self.approval:
            return "En attente de votre autorisation"
        if self.clarify:
            return "Hermes vous pose une question"
        if self.events and self.events[-1][1] in ("tool", "start"):
            return self.events[-1][2]
        return "Hermes réfléchit…" if not self.text else "Hermes répond…"


class HermesClient:
    TIMEOUT = 600

    def __init__(self, settings, info=None, opener=None, runner=None):
        self.settings = settings
        self.info = info or HermesInfo()
        self._open = opener or urllib.request.urlopen
        self._run = runner or subprocess.Popen

    # ------------------------------------------------------------------ choix du mode
    def transport(self):
        st = self.info.refresh()
        wanted = self.settings.get("hermes.transport", "auto") if self.settings is not None else "auto"
        if wanted in ("auto", "api") and st.get("api_up"):
            return "api"
        if wanted in ("auto", "cli") and st.get("exe"):
            return "cli"
        return ""

    def describe(self):
        st = self.info.refresh()
        mode = self.transport()
        if not st.get("found"):
            return "Hermes Agent introuvable sur ce PC"
        label = {"api": "API de la passerelle", "cli": "CLI (hermes -z)"}.get(mode, "indisponible")
        model = self.model() or st.get("model")
        return f"Hermes {st.get('version') or ''} · {label}" + (f" · {model}" if model else "")

    def is_configured(self):
        return bool(self.transport())

    # ------------------------------------------------------------------ question
    def ask(self, prompt, images=None, history=None):
        prompt = search_guidance(self.settings) + prompt
        mode = self.transport()
        job = HermesJob(mode)
        if not mode:
            job.error = (
                "Hermes Agent introuvable ou arrêté : installez / lancez Hermes, ou choisissez un autre "
                "assistant dans les Paramètres généraux."
            )
            job.done = True
            return job
        target = self._ask_api if mode == "api" else self._ask_cli
        threading.Thread(
            target=self._guard, args=(target, job, prompt, list(images or []), list(history or [])), daemon=True
        ).start()
        return job

    def _guard(self, target, job, prompt, images, history):
        try:
            target(job, prompt, images, history)
        except Exception as e:
            if not job.stopped:
                job.error = str(e) or e.__class__.__name__
        finally:
            if job.stopped and not job.text:
                job.error = job.error or "Arrêté."
            job.approval = None
            job.done = True

    # ------------------------------------------------------------------ API de la passerelle
    def _url(self, path):
        return f"http://127.0.0.1:{self.info.refresh().get('api_port', 8642)}{path}"

    def _request(self, method, path, body=None, stream=False, timeout=30):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {
            "Authorization": "Bearer " + self.info.key(),
            "Content-Type": "application/json",
            "User-Agent": "WoWAssistant/2.0",
        }
        if stream:
            headers["Accept"] = "text/event-stream"
        req = urllib.request.Request(self._url(path), data=data, headers=headers, method=method)
        return self._open(req, timeout=timeout)

    def reasoning(self):
        """Niveau de réflexion demandé à chaque question ("" = celui de Hermes)."""
        level = self.settings.get("hermes.reasoning", "medium") if self.settings is not None else "medium"
        level = level if level in {k for k, _ in REASONING} - {"hermes"} else ""
        return effort_for(self.model() or self.info.state.get("model", ""), level)

    def model(self):
        """Modèle choisi dans WoW Assistant pour chaque question ("" = celui du config.yaml de Hermes)."""
        return str(self.settings.get("hermes.model", "") or "").strip() if self.settings is not None else ""

    def _session(self, fresh=False):
        sid = "" if fresh else (self.settings.get("hermes.session_id", "") if self.settings is not None else "")
        if sid:
            return sid
        body = {"title": f"{SESSION_TITLE} {time.strftime('%d/%m %H:%M')}"}
        try:
            with self._request("POST", "/api/sessions", body) as r:
                sid = json.loads(r.read().decode("utf-8"))["session"]["id"]
        except urllib.error.HTTPError as e:
            if e.code != 400:
                raise
            with self._request("POST", "/api/sessions", {}) as r:  # titre refusé (doublon) : sans titre
                sid = json.loads(r.read().decode("utf-8"))["session"]["id"]
        if self.settings is not None:
            self.settings.set("hermes.session_id", sid)
            self.settings.save()
        return sid

    def _ask_api(self, job, prompt, images, history):
        message = prompt
        if images:
            message = [{"type": "text", "text": prompt}] + [
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{data}"}} for mime, data in images
            ]
        sid = self._session()
        body = {"message": message}
        if self.model():
            body["model"] = self.model()  # pour cette question seulement : config.yaml reste intact
        if self.reasoning():
            body["model_options"] = {"reasoning_effort": self.reasoning()}
        try:
            response = self._request(
                "POST", f"/api/sessions/{sid}/chat/stream", body, stream=True, timeout=self.TIMEOUT
            )
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise RuntimeError(_http_error(e)) from e
            sid = self._session(fresh=True)  # session supprimée dans Hermes
            response = self._request(
                "POST", f"/api/sessions/{sid}/chat/stream", body, stream=True, timeout=self.TIMEOUT
            )
        job.session_id = sid
        with response:
            job._proc = response
            for name, payload in parse_sse(response):
                self._on_event(job, name, payload)
                if name == "done" or job.stopped:
                    break

    def _on_event(self, job, name, p):
        if p.get("run_id"):
            job.run_id = p["run_id"]
        if name == "assistant.delta":
            job.text += p.get("delta", "")
        elif name == "assistant.completed":
            job.text = p.get("content") or job.text
        elif name == "tool.started":
            job.note("tool", _tool_label(p.get("tool_name"), p.get("preview")))
        elif name == "tool.failed":
            job.note("fail", "Échec : " + _tool_label(p.get("tool_name"), p.get("preview")))
        elif name == "tool.progress" and p.get("tool_name") == "_thinking":
            job.note("think", "Réflexion…")
        elif name == "assistant.commentary":
            job.note("comment", p.get("text", "")[:200])
        elif name == "approval.request" or (name.startswith("control.") and p.get("kind") == "approval"):
            # Hermes 1.0 (passerelle « authority ») nomme la demande prompt_id et la date d'une execution_generation
            job.approval = {
                "run_id": p.get("run_id") or job.run_id,
                "request_id": p.get("request_id") or p.get("prompt_id"),
                "generation": p.get("execution_generation"),
                "command": p.get("command") or "",
                "description": p.get("description") or "",
                "choices": p.get("choices") or ["once", "deny"],
            }
            job.note("approval", "Autorisation demandée : " + (p.get("description") or p.get("command") or "")[:160])
        elif name == "clarify.request":
            job.clarify = {
                "run_id": p.get("run_id") or job.run_id,
                "request_id": p.get("prompt_id"),
                "generation": p.get("execution_generation"),
                "question": p.get("question") or "",
                "choices": [str(c) for c in p.get("choices") or []][:6],
            }
            job.note("clarify", "Question de Hermes : " + (p.get("question") or "")[:160])
        elif name in ("run.failed", "error"):
            detail = str(p.get("message") or p.get("error") or "")
            if not detail:  # Hermes n'a rien dit : son journal d'erreurs, lui, sait
                logged = last_logged_error(job.started)
                detail = ("Échec de Hermes : " + logged[:300]) if logged else "Échec de Hermes (rien dans son journal)"
            job.error = explain_error(detail)
        elif name == "run.cancelled":
            job.error = job.error or "Interrompu."

    def approve(self, job, choice):
        """Réponse du joueur à une demande d'autorisation de Hermes : once, session, always ou deny."""
        pending = job.approval
        if not pending:
            return False
        try:
            self._send_approval(pending, choice)
        except (urllib.error.URLError, OSError) as e:
            job.note("fail", f"Autorisation non transmise : {e}")
            return False
        job.note("approval", {"deny": "Refusé."}.get(choice, "Autorisé (" + choice + ")."))
        job.approval = None
        return True

    def answer(self, job, text):
        """Réponse du joueur à une question de Hermes (outil clarify de Hermes 1.0)."""
        pending = job.clarify
        if not pending or not str(text).strip():
            return False
        try:
            self._send_approval(pending, str(text).strip(), kind="clarify")
        except (urllib.error.URLError, OSError) as e:
            job.note("fail", f"Réponse non transmise : {e}")
            return False
        job.note("clarify", "Répondu : " + str(text).strip()[:120])
        job.clarify = None
        return True

    def steer(self, job, text):
        """Précision ajoutée pendant que Hermes travaille (Hermes 1.0 : /v1/runs/{id}/steer), sans attendre la fin."""
        if job.transport != "api" or not job.run_id or job.done or not str(text).strip():
            return False
        try:
            with self._request("POST", f"/v1/runs/{job.run_id}/steer", {"input": str(text).strip()}) as r:
                r.read()
        except (urllib.error.URLError, OSError):
            return False  # réponse déjà finie ou Hermes trop ancien : la question attendra
        job.note("comment", "Précision envoyée : " + str(text).strip()[:120])
        return True

    def _send_approval(self, pending, choice, kind="approval"):
        """Envoie la réponse ; si Hermes la refuse (400/409 : demande « authority » de Hermes 1.0 sans son numéro
        d'exécution), relit la demande en attente (`pending_controls`) et renvoie exactement son identité."""
        path = f"/v1/runs/{pending['run_id']}/{kind}"
        field = "choice" if kind == "approval" else "answer"

        def body(request_id, generation):
            if isinstance(generation, int) and not isinstance(generation, bool) and request_id:
                return {"request_id": request_id, "execution_generation": generation, field: choice}
            return {field: choice, **({"request_id": request_id} if request_id else {})}

        try:
            with self._request("POST", path, body(pending.get("request_id"), pending.get("generation"))) as r:
                r.read()
            return
        except urllib.error.HTTPError as e:
            if e.code not in (400, 409):
                raise
            first = e
        with self._request("GET", f"/v1/runs/{pending['run_id']}") as r:
            run = json.loads(r.read().decode("utf-8") or "{}")
        asks = [c for c in run.get("pending_controls") or [] if c.get("kind", "approval") == kind]
        if not asks:
            raise first
        ask = next((c for c in asks if c.get("prompt_id") == pending.get("request_id")), asks[0])
        generation = ask.get("execution_generation", run.get("execution_generation"))
        with self._request("POST", path, body(ask.get("prompt_id") or ask.get("request_id"), generation)) as r:
            r.read()

    def stop(self, job):
        job.stopped = True
        if job.transport == "api" and job.run_id:
            try:
                with self._request("POST", f"/v1/runs/{job.run_id}/stop", {}) as r:
                    r.read()
            except (urllib.error.URLError, OSError):
                pass
        proc = job._proc
        if proc is not None:
            try:
                (proc.kill if hasattr(proc, "kill") else proc.close)()
            except Exception:
                pass

    def new_session(self):
        if self.settings is not None:
            self.settings.set("hermes.session_id", "")
            self.settings.save()

    # ------------------------------------------------------------------ CLI (hermes -z)
    def cli_args(self, prompt):
        st = self.info.refresh()
        toolsets = list(SAFE_TOOLSETS) + ([f"mcp-{MCP_NAME}"] if st.get("mcp") else [])
        args = [st["exe"], "-z", prompt, "-t", ",".join(toolsets)]
        if self.model():
            args += ["-m", self.model()]
        if self.reasoning():
            args += ["--reasoning", self.reasoning()]
        if st.get("skill"):
            args += ["-s", SKILL_NAME]
        return args

    def _ask_cli(self, job, prompt, images, history):
        if history:  # pas de session en mode CLI : les derniers échanges sont rappelés dans la question
            recap = "\n".join(
                f"{'Joueur' if role == 'user' else 'Hermes'} : {text[:600]}" for role, text in history[-6:]
            )
            prompt = f"Échanges précédents (rappel) :\n{recap}\n\nNouvelle question :\n{prompt}"
        if images:
            prompt += (
                "\n\n(Le joueur a joint une capture d'écran : non transmise en mode CLI. Activez l'API de "
                "Hermes pour l'analyse d'images.)"
            )
        job.note("start", "Lancement de Hermes (CLI)…")
        proc = self._run(
            self.cli_args(prompt),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=tempfile.gettempdir(),
            creationflags=NO_WINDOW,
        )
        job._proc = proc
        try:
            out, err = proc.communicate(timeout=self.TIMEOUT)
        except subprocess.TimeoutExpired:
            proc.kill()
            raise RuntimeError("Hermes n'a pas répondu à temps.") from None
        text = (out or b"").decode("utf-8", "replace").strip()
        if any(marker in text for marker in FAILED_MARKERS) and len(text) < 600:
            detail = last_error(self.info.home, job.started)
            raise RuntimeError(
                explain_error(detail) if detail else "Hermes n'a pas pu répondre (détails : commande « hermes logs »)."
            )
        if proc.returncode and not text:
            raise RuntimeError((err or b"").decode("utf-8", "replace").strip()[-400:] or f"code {proc.returncode}")
        job.text = text or "(réponse vide)"


NOT_CHAT = ("embed", "rerank", "whisper", "tts")
ENGINE_PORTS = {"11434": "Ollama", "8092": "llama.cpp", "8080": "llama.cpp", "1234": "LM Studio", "20128": "OmniRoute"}


TOOL_LIMITS = (0, 5, 10, 20, 40)  # 0 = pas de consigne : Hermes garde sa limite (agent.max_turns de config.yaml)


def search_guidance(settings):
    """Consigne de recherche placée avant la question : nombre d'outils et web en premier, réglés dans l'onglet.

    L'API de Hermes n'a pas de limite par question ; la limite stricte reste agent.max_turns de sa config."""
    if settings is None:
        return ""
    try:
        limit = int(settings.get("hermes.max_tools", 0) or 0)
    except (TypeError, ValueError):
        limit = 0
    parts = []
    if settings.get("hermes.web_first", False):
        parts.append("commence par une recherche web (forums, articles, guides), puis confirme dans les autres outils")
    if limit > 0:
        parts.append(f"utilise au plus {limit} appels d'outils pour cette question, puis réponds avec ce que tu as")
    return f"[Consigne de recherche : {' ; '.join(parts)}.]\n\n" if parts else ""


def is_v1(version):
    """Hermes 1.0 ou plus : questions au joueur (clarify) et précisions pendant une réponse (steer)."""
    m = re.match(r"\s*v?(\d+)", str(version or ""))
    return bool(m) and 1 <= int(m.group(1)) < 100  # les anciennes versions datées (2026.9.24) : non


def engine_name(base_url):
    """Nom du moteur qui sert les modèles de Hermes, d'après le port de son adresse (Ollama par défaut)."""
    port = re.search(r":(\d+)(?:/|$)", base_url or "")
    return ENGINE_PORTS.get(port.group(1), "serveur local") if port else "Ollama"


def list_models(info, opener=None, timeout=4):
    """(modèles proposés à Hermes, erreur) : ceux du serveur de son fournisseur (`model.base_url` du config.yaml,
    Ollama par défaut), sans les modèles d'embeddings. Lecture seule : rien n'est chargé ni modifié."""
    base = info.refresh().get("base_url") or "http://127.0.0.1:11434/v1"
    root = base[:-3] if base.endswith("/v1") else base
    opener = opener or urllib.request.urlopen
    names, error = [], ""
    for url, pick in (
        (base + "/models", lambda d: [m.get("id", "") for m in d.get("data", [])]),
        (root + "/api/tags", lambda d: [m.get("name", "") for m in d.get("models", [])]),
    ):
        try:
            with opener(urllib.request.Request(url, headers={"Accept": "application/json"}), timeout=timeout) as r:
                names = [n for n in pick(json.loads(r.read().decode("utf-8"))) if n]
        except (OSError, ValueError, AttributeError) as e:
            error = f"{base} : {e}"
        if names:
            break
    names = sorted({n for n in names if not any(k in n.lower() for k in NOT_CHAT)}, key=str.lower)
    return names, ("" if names else error or f"aucun modèle sur {base}")


def _tool_label(name, preview):
    name = str(name or "outil")
    if name.startswith("mcp_"):
        name = (name.split(MCP_NAME + "_", 1)[-1] if MCP_NAME in name else name[4:]).lstrip("_")
    labels = {
        "web_search": "Recherche web",
        "web_extract": "Lecture d'une page",
        "skill_view": "Skill",
        "memory": "Mémoire",
        "session_search": "Anciennes conversations",
        "vision_analyze": "Analyse d'image",
        "wow_character": "Données : personnage",
        "wow_quests": "Données : quêtes",
        "wow_inventory": "Données : objets",
        "wow_professions": "Données : métiers",
        "wow_talents": "Données : talents",
        "wow_progress": "Données : progression",
        "wow_collections": "Données : collections",
        "wow_bestiary": "Données : bestiaire",
        "wow_recent_activity": "Données : activité",
        "wow_status": "Données : fraîcheur",
        "wow_routine": "Données : semaine",
        "wow_combat_reports": "Données : bilans de combat",
        "wow_knowledge_search": "Connaissances : recherche",
        "wow_knowledge_save": "Connaissances : enregistrement",
        "wow_players": "Données : carnet",
        "wow_auction_prices": "Données : hôtel des ventes",
        "wow_waypoints": "Données : points de route",
        "wow_damage_meter": "Données : compteur",
        "wow_orihime": "Données : Orihime",
        "wow_orihime_propose": "Orihime : proposition d'alerte",
        "terminal": "Commande",
        "browser_navigate": "Navigateur",
        "tool_search": "Cherche le bon outil",
        "tool_describe": "Lit le mode d'emploi d'un outil",
    }
    label = labels.get(name, name)
    if name in ("tool_search", "tool_describe"):  # Hermes 1.0 : aperçu en anglais, inutile au joueur
        return label
    preview = re.sub(r"\s+", " ", str(preview or "")).strip()
    return f"{label} : {preview[:90]}" if preview else label


def _http_error(e):
    try:
        detail = json.loads(e.read().decode("utf-8", "ignore")).get("error", {}).get("message", "")
    except (ValueError, AttributeError, OSError):
        detail = ""
    if e.code == 401:
        return "Clé de l'API Hermes refusée (API_SERVER_KEY)."
    return f"Hermes : erreur HTTP {e.code}" + (f" — {detail[:200]}" if detail else "")


def parse_sse(stream):
    """Événements d'un flux SSE : (nom, données JSON)."""
    name, data = "", []
    for raw in stream:
        line = raw.decode("utf-8", "replace").rstrip("\r\n") if isinstance(raw, bytes) else raw.rstrip("\r\n")
        if not line:
            if data:
                try:
                    payload = json.loads("\n".join(data))
                except ValueError:
                    payload = {"text": "\n".join(data)}
                yield name or payload.get("event", "message"), payload if isinstance(payload, dict) else {}
            name, data = "", []
        elif line.startswith(":"):
            continue
        elif line.startswith("event:"):
            name = line[6:].strip()
        elif line.startswith("data:"):
            data.append(line[5:].lstrip())
    if data:
        try:
            yield name or "message", json.loads("\n".join(data))
        except ValueError:
            pass


# ---------------------------------------------------------------------------------------------- installation
def _backup(path):
    if os.path.isfile(path):
        dest = f"{path}.wow-assistant-{time.strftime('%Y%m%d-%H%M%S')}.bak"
        shutil.copy2(path, dest)
        return dest
    return ""


def sync_skill(info):
    """Skill déjà installé mais plus ancien que celui de l'appli (nouveaux outils) : remis à jour tout seul."""
    try:
        with open(info.skill_path(), encoding="utf-8") as f:
            installed = f.read()
        with open(os.path.join(SKILL_SOURCE, "SKILL.md"), encoding="utf-8") as f:
            current = f.read()
    except OSError:
        return False
    if installed == current:
        return False
    dest = os.path.dirname(info.skill_path())
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(SKILL_SOURCE, dest)
    return True


def install_skill(info):
    """Copie le skill « wow-coach » dans les skills de Hermes (remplace seulement notre propre dossier)."""
    dest = os.path.dirname(info.skill_path())
    if not os.path.isfile(os.path.join(SKILL_SOURCE, "SKILL.md")):
        return False, "Skill introuvable dans le dossier de l'appli (hermes_skill)."
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    shutil.copytree(SKILL_SOURCE, dest)
    info.refresh(force=True)
    return True, f"Skill « {SKILL_NAME} » installé dans Hermes."


def register_mcp(info, python=None, runner=subprocess.run):
    """Ajoute les outils de jeu à Hermes avec sa propre commande (`hermes mcp add`), config.yaml sauvegardé avant."""
    st = info.refresh(force=True)
    if not st.get("exe"):
        return False, "Commande hermes introuvable."
    _backup(os.path.join(info.home, "config.yaml"))
    python = python or sys.executable
    if python.lower().endswith("pythonw.exe"):
        python = python[:-5] + ".exe"  # le serveur MCP parle sur la sortie standard
    args = [st["exe"], "mcp", "add", MCP_NAME, "--command", python, "--args", "-I", MCP_SCRIPT]
    result = runner(
        args,
        input="y\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
        creationflags=NO_WINDOW,
    )
    st = info.refresh(force=True)
    if st.get("mcp"):
        return (
            True,
            "Outils de jeu ajoutés à Hermes (14 outils : 12 en lecture seule sur le jeu, 2 pour la base de "
            "connaissances du coach).",
        )
    tail = ((result.stdout or "") + (result.stderr or "")).strip().splitlines()[-3:]
    return False, "Échec de « hermes mcp add » : " + " / ".join(tail)


def restart_gateway(info, runner=subprocess.run, wait=60):
    """Relance la passerelle de Hermes (`hermes gateway restart`) : c'est elle qui lit le .env au démarrage. Fermer
    l'application Hermes ne l'arrête pas (service en arrière-plan)."""
    st = info.refresh(force=True)
    if not st.get("exe"):
        return False, "Commande hermes introuvable."
    result = runner(
        [st["exe"], "gateway", "restart"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
        creationflags=NO_WINDOW,
    )
    end = time.monotonic() + wait
    while time.monotonic() < end:
        st = info.refresh(force=True)
        if st.get("api_up") or not (st.get("api_enabled") and st.get("api_key")):
            break
        time.sleep(1)
    if st.get("api_up"):
        return True, (
            "Passerelle relancée : API en marche. Si l'application Hermes était ouverte, fermez-la et "
            "rouvrez-la (elle a perdu sa connexion)."
        )
    if st.get("gateway"):
        return True, "Passerelle relancée."
    tail = ((result.stdout or "") + (result.stderr or "")).strip().splitlines()[-2:]
    return False, "Relance de la passerelle : " + (" / ".join(tail) or "sans réponse")


def open_desktop(info, runner=subprocess.Popen):
    """Lance l'application Hermes détachée : sans console partagée avec WoW Assistant (sinon le terminal de
    l'appli reste ouvert après sa fermeture et reçoit les messages de Hermes)."""
    path = info.desktop_app()
    if not path:
        return False, "Application Hermes introuvable."
    flags = (
        getattr(subprocess, "DETACHED_PROCESS", 0)
        | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)
    )
    try:
        runner(
            [path],
            cwd=os.path.dirname(path),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            creationflags=flags,
        )
    except OSError:
        try:  # pas le droit de sortir du « job » du lanceur : sans cette option
            runner(
                [path],
                cwd=os.path.dirname(path),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
                creationflags=flags & ~getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0),
            )
        except OSError as e:
            return False, f"Ouverture de Hermes impossible : {e}"
    return True, "Application Hermes ouverte."


def enable_api(info):
    """Active l'API de la passerelle : API_SERVER_ENABLED=true et une clé aléatoire (si absente) dans le .env de
    Hermes, sauvegardé avant. La passerelle doit être relancée (fermer / rouvrir l'application Hermes)."""
    path = os.path.join(info.home, ".env")
    env = read_env(path)
    lines = []
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        pass
    _backup(path)
    wanted = {"API_SERVER_ENABLED": "true"}
    if len(env.get("API_SERVER_KEY", "")) < 32:
        wanted["API_SERVER_KEY"] = secrets.token_hex(32)
    out, done = [], set()
    for line in lines:
        key = line.split("=", 1)[0].strip() if "=" in line and not line.lstrip().startswith("#") else ""
        if key in wanted:
            out.append(f"{key}={wanted[key]}")
            done.add(key)
        else:
            out.append(line)
    out += [f"{k}={v}" for k, v in wanted.items() if k not in done]
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    os.replace(tmp, path)
    info.refresh(force=True)
    return True, "API activée dans Hermes : cliquez « Relancer la passerelle » pour la démarrer."

"use strict";
// Onglet « Outils », section « Navigateur » : ouvre la fenêtre du navigateur d'AetherTwin (adresse, accueil local),
// montre l'historique et les favoris gardés sur ce PC, branche le serveur MCP « aethertwin_navigateur » chez Hermes.
// Dépend de dashboard.js (chargé avant) : $, post, currentSubtab.

(function browserTool() {
  let loaded = false;
  async function command(name, payload = {}) {
    await post("/modules/browser/activate");
    const reply = await post(`/modules/browser/command/${name}`, payload);
    if (!reply.ok) throw new Error(reply.error || "erreur du module");
    return reply.result;
  }
  const say = (text) => { $("nav-line").textContent = text; };
  async function openTarget(target) {
    try { const r = await command("open", { target }); say(`Fenêtre ouverte : ${r.ouvert}`); }
    catch (e) { say(e.message); }
  }
  function linkList(box, items, empty) {
    box.replaceChildren();
    if (!items.length) { const li = document.createElement("li"); li.className = "muted"; li.textContent = empty; box.append(li); return; }
    for (const it of items) {
      const li = document.createElement("li"), a = document.createElement("a");
      a.href = it.url; a.textContent = it.title || it.url; a.title = it.url;
      a.addEventListener("click", (event) => { event.preventDefault(); openTarget(it.url); });
      li.append(a);
      if (it.date) { const s = document.createElement("span"); s.className = "muted"; s.textContent = ` · ${it.date}`; li.append(s); }
      box.append(li);
    }
  }
  function showHermes(state) {
    const label = $("nav-hermes-state"), button = $("nav-hermes");
    if (!state.installe) { label.textContent = "Hermes Agent n'est pas installé."; button.hidden = true; return; }
    label.textContent = state.branche
      ? "Hermes : branché — il lit les pages en texte et peut t'en ouvrir une (serveur MCP « aethertwin_navigateur »)."
      : "Hermes : pas encore branché sur le navigateur.";
    button.hidden = Boolean(state.branche);
  }
  async function refresh() {
    try {
      const s = await command("status");
      say(`${s.tauri ? "Fenêtre à onglets" : "Fenêtre simple (fenêtre à onglets pas compilée)"} · ${s.favoris} favori(s) · `
        + `${s.flux} flux suivi(s) · ${s.visites} visite(s) en mémoire, sur ce PC seulement.`);
    } catch (e) { say(e.message); }
    try { linkList($("nav-history"), await command("history", { query: $("nav-search").value, limit: 30 }), "Aucune visite pour l'instant."); }
    catch (e) { say(e.message); }
    try { linkList($("nav-bookmarks"), (await command("bookmarks")).slice(0, 60), "Aucun favori importé (outil browser_bookmarks_import)."); }
    catch (e) { say(e.message); }
    try { showHermes(await command("hermes")); } catch (e) { $("nav-hermes-state").textContent = `Hermes : ${e.message}`; }
  }
  $("nav-form").addEventListener("submit", (event) => { event.preventDefault(); openTarget($("nav-url").value); });
  $("nav-home").addEventListener("click", () => openTarget("accueil"));
  $("nav-refresh").addEventListener("click", refresh);
  $("nav-search").addEventListener("input", () => {
    clearTimeout(refresh.t);
    refresh.t = setTimeout(async () => {
      try { linkList($("nav-history"), await command("history", { query: $("nav-search").value, limit: 30 }), "Rien ne correspond."); }
      catch (e) { say(e.message); }
    }, 250);
  });
  $("nav-hermes").addEventListener("click", async () => {
    $("nav-hermes").disabled = true;
    try { showHermes(await command("hermes_register")); } catch (e) { $("nav-hermes-state").textContent = `Hermes : ${e.message}`; }
    finally { $("nav-hermes").disabled = false; }
  });
  function open() { if (!loaded) { loaded = true; refresh(); } }
  const LABEL = "Navigateur";
  const visible = () => !document.querySelector('.panel[data-panel="outils"]').hidden && currentSubtab("outils") === LABEL;
  document.addEventListener("subtab", (event) => {
    if (event.detail.panel === "outils" && event.detail.label === LABEL) open();
  });
  document.querySelector('#tabs button[data-tab="outils"]')?.addEventListener("click", () => setTimeout(() => { if (visible()) open(); }, 0));
  if ((location.hash || "").slice(1) === "outils") setTimeout(() => { if (currentSubtab("outils") === LABEL) open(); }, 200);
})();

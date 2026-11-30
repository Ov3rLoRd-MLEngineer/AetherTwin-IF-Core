"use strict";
// Onglet « Outils », sous-onglet « Studio audio » : le studio intégré (même page que sa fenêtre), bouton de fenêtre
// séparée, branchement de son serveur MCP chez Hermes. Dépend de dashboard.js (chargé avant) : $, post, currentSubtab.

(function audioTool() {
  const LABEL = "Studio audio";
  let loaded = false;
  async function voiceCommand(command) {
    await post("/modules/voice/activate");
    const reply = await post(`/modules/voice/command/${command}`, {});
    if (!reply.ok) throw new Error(reply.error || "erreur du module");
    return reply.result;
  }
  function showHermes(state) {
    const label = $("audio-hermes-state"), button = $("audio-hermes");
    if (!state.installe) { label.textContent = "Hermes Agent n'est pas installé : le studio reste disponible ici."; button.hidden = true; return; }
    label.textContent = state.branche
      ? "Hermes : branché — ses modèles parlent avec les voix du studio (serveur MCP « aethertwin_voice »), "
        + "comme le Claude Code local lancé par le Hub."
      : "Hermes : pas encore branché sur le studio.";
    button.hidden = Boolean(state.branche);
  }
  async function open() {
    if (loaded) return;
    loaded = true;
    $("audio-frame").src = "/static/audio_app.html";
    try { showHermes(await voiceCommand("hermes")); } catch (e) { $("audio-hermes-state").textContent = `Hermes : ${e.message}`; }
  }
  $("audio-window").addEventListener("click", async () => {
    try { await post("/modules/voice/app/start"); } catch (e) { alert(e.message); }
  });
  $("audio-hermes").addEventListener("click", async () => {
    $("audio-hermes").disabled = true;
    try { showHermes(await voiceCommand("hermes_register")); } catch (e) { $("audio-hermes-state").textContent = `Hermes : ${e.message}`; }
    finally { $("audio-hermes").disabled = false; }
  });
  const visible = () => !document.querySelector('.panel[data-panel="outils"]').hidden && currentSubtab("outils") === LABEL;
  document.addEventListener("subtab", (event) => {
    if (event.detail.panel === "outils" && event.detail.label === LABEL) open();
  });
  document.querySelector('#tabs button[data-tab="outils"]')?.addEventListener("click", () => setTimeout(() => { if (visible()) open(); }, 0));
  if ((location.hash || "").slice(1) === "outils") setTimeout(() => { if (currentSubtab("outils") === LABEL) open(); }, 200);
})();

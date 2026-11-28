"use strict";
// Onglet « Outils », section « Ubuntu (WSL) » : état de l'Ubuntu locale, journal de ce que les agents y ont lancé
// ou écrit, branchement du serveur MCP « aethertwin_linux » chez Hermes. Le Hub n'y lance rien lui-même.
// Dépend de dashboard.js (chargé avant) : $, post, currentSubtab.

(function linuxTool() {
  let loaded = false;
  async function command(name, payload = {}) {
    await post("/modules/linux_wsl/activate");
    const reply = await post(`/modules/linux_wsl/command/${name}`, payload);
    if (!reply.ok) throw new Error(reply.error || "erreur du module");
    return reply.result;
  }
  function showStatus(s) {
    const box = $("linux-status");
    if (!s.available) { box.textContent = `Indisponible : ${s.reason || "raison inconnue"}`; return; }
    const parts = [s.os || s.distro, `utilisateur ${s.user}`, `${s.cpus} processeurs`,
      `${s.free_mb}/${s.mem_mb} Mo libres`, `disque : ${s.disk_free} libres`, s.python3, s.git];
    box.textContent = parts.filter(Boolean).join(" · ") + ` — dossier de travail des agents : ${s.workdir}`;
  }
  function showJournal(entries) {
    const body = $("linux-journal");
    body.replaceChildren();
    if (!entries.length) {
      const row = body.insertRow(), cell = row.insertCell();
      cell.colSpan = 4; cell.className = "muted"; cell.textContent = "Aucune action pour l'instant.";
      return;
    }
    for (const e of entries) {
      const row = body.insertRow();
      const what = e.action === "run" ? e.command : `${e.action === "append" ? "ajout à" : "écriture de"} ${e.path} (${e.bytes} octets)`;
      const result = e.action === "run" ? `code ${e.exit_code} · ${e.seconds} s` : "ok";
      for (const text of [e.t, e.action === "run" ? "commande" : "fichier", what, result]) {
        const cell = row.insertCell(); cell.textContent = text ?? "";
      }
      row.cells[2].className = "linux-cmd";
    }
  }
  function showHermes(state) {
    const label = $("linux-hermes-state"), button = $("linux-hermes");
    if (!state.installe) { label.textContent = "Hermes Agent n'est pas installé."; button.hidden = true; return; }
    label.textContent = state.branche
      ? "Hermes : branché — ses modèles peuvent se servir d'Ubuntu (serveur MCP « aethertwin_linux »)."
      : "Hermes : pas encore branché sur Ubuntu.";
    button.hidden = Boolean(state.branche);
  }
  async function refresh() {
    $("linux-refresh").disabled = true;
    $("linux-status").textContent = "Lecture de l'état…";
    try { showStatus(await command("status")); } catch (e) { $("linux-status").textContent = e.message; }
    try { showJournal((await command("journal", { limit: 30 })).entries); } catch (e) { $("linux-status").textContent += ` (journal : ${e.message})`; }
    try { showHermes(await command("hermes")); } catch (e) { $("linux-hermes-state").textContent = `Hermes : ${e.message}`; }
    $("linux-refresh").disabled = false;
  }
  function open() {
    if (loaded) return;
    loaded = true;
    refresh();
  }
  $("linux-refresh").addEventListener("click", refresh);
  $("linux-hermes").addEventListener("click", async () => {
    $("linux-hermes").disabled = true;
    try { showHermes(await command("hermes_register")); } catch (e) { $("linux-hermes-state").textContent = `Hermes : ${e.message}`; }
    finally { $("linux-hermes").disabled = false; }
  });
  // chargée au premier affichage seulement : lire l'état réveille WSL (une à deux secondes)
  const LABEL = "Ubuntu (WSL)";
  const visible = () => !document.querySelector('.panel[data-panel="outils"]').hidden && currentSubtab("outils") === LABEL;
  document.addEventListener("subtab", (event) => {
    if (event.detail.panel === "outils" && event.detail.label === LABEL) open();
  });
  document.querySelector('#tabs button[data-tab="outils"]')?.addEventListener("click", () => setTimeout(() => { if (visible()) open(); }, 0));
  if ((location.hash || "").slice(1) === "outils") setTimeout(() => { if (currentSubtab("outils") === LABEL) open(); }, 200);
})();

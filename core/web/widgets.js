"use strict";
// Accueil, « Modules actifs » : l'interface générée à la volée par le Hub à partir du schéma de chaque module
// actif (`widget_schema`, validé côté serveur par core/widget_schema.py). Aucun code d'interface propre au module.
// Un bouton appelle une commande du module lui-même. Dépend de dashboard.js (chargé avant) : $, el, api, post.

(function generatedWidgets() {
  let shown = "";  // dernier contenu affiché : on ne redessine que s'il change (un clic ne tombe pas dans le vide)
  function widget(module, w) {
    if (w.type === "text") return el("p", { class: "gen-text" }, w.text);
    if (w.type === "gauge") {
      const pct = w.max ? Math.round((100 * w.value) / w.max) : 0;
      const fill = el("i");
      fill.style.width = `${Math.max(0, Math.min(100, pct))}%`;  // propriété CSS par le script : la CSP refuse l'attribut style
      const bar = el("div", { class: "bar" }, fill);
      return el("div", { class: "gen-gauge" },
        el("div", { class: "gen-gauge-head" }, el("span", {}, w.label), el("span", { class: "muted" }, `${w.value} ${w.unit || ""}`)), bar);
    }
    if (w.type === "list") {
      const items = w.items.map((item) => el("li", {}, item));
      if (w.more) items.push(el("li", { class: "muted" }, `… et ${w.more} de plus`));
      return el("div", { class: "gen-list" }, w.label ? el("h4", {}, w.label) : "", el("ul", {}, ...items));
    }
    if (w.type === "button") {
      const button = el("button", { type: "button", class: "ghost" }, w.label);
      button.addEventListener("click", async () => {
        button.disabled = true;
        try {
          const kind = w.notify ? "notify" : "command";
          const reply = await post(`/modules/${encodeURIComponent(module)}/${kind}/${encodeURIComponent(w.command)}`, w.payload || {});
          if (reply && reply.ok === false) throw new Error(reply.error || "erreur du module");
          setTimeout(refresh, 600);
        } catch (e) { alert(e.message); } finally { button.disabled = false; }
      });
      return button;
    }
    return el("span");
  }
  function card(item, triggered) {
    const head = el("div", { class: "gen-head" }, el("h3", {}, item.title || item.module));
    if (triggered && triggered.length) head.append(el("span", { class: "muted small" }, `activé par ${triggered.join(", ")}`));
    const box = el("article", { class: "gen-card" }, head);
    for (const section of item.sections) {
      if (!section.widgets.length) continue;
      box.append(el("div", { class: "gen-section" }, section.title ? el("h4", {}, section.title) : "",
        ...section.widgets.map((w) => widget(item.module, w))));
    }
    return box;
  }
  async function refresh() {
    try {
      const items = await api("/widgets");
      const modules = await api("/modules");
      const by = Object.fromEntries(modules.map((m) => [m.name, m.triggered_by || []]));
      const digest = JSON.stringify([items, by]);
      if (digest === shown) return;
      shown = digest;
      $("gen-section").hidden = !items.length;
      $("gen-widgets").replaceChildren(...items.map((item) => card(item, by[item.module])));
    } catch { /* Hub momentanément injoignable : la section garde son dernier état */ }
  }
  refresh();
  setInterval(() => { if (!document.hidden) refresh(); }, 3000);
})();

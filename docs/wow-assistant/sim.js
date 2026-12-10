// Simulateur de navigation : la capture d'accueil devient cliquable. Chaque onglet de la barre du bas ouvre la
// capture de cet onglet (images générées hors écran par l'appli, voir captures/wow_assistant/sim/), pour les
// versions du jeu. Sans script, la capture fixe reste affichée. Aucune donnée, aucun appel hors du site.
(function () {
  var box = document.querySelector(".sim");
  if (!box || !window.fetch) return;
  var base = box.getAttribute("data-base");
  var link = box.querySelector(".shot-hero");
  var img = link.querySelector("img");
  var bar = box.querySelector(".sim-versions");
  var note = box.querySelector(".sim-note");
  var hits = document.createElement("div");
  hits.className = "sim-hits";
  link.appendChild(hits);
  var sets = {}, current = { version: null, tab: 0 };

  function load(version) {
    return fetch(base + version + ".json").then(function (r) {
      if (!r.ok) throw new Error(r.status);
      return r.json();
    }).then(function (m) { sets[version] = m; });
  }

  function show(version, index) {
    var m = sets[version];
    var tab = m.tabs.filter(function (t) { return t.index === index; })[0] || m.tabs[0];
    current = { version: version, tab: tab.index };
    img.src = base + tab.img;
    img.alt = tab.name;
    link.href = base + tab.img;
    var W = m.size[0], H = m.size[1];
    hits.innerHTML = "";
    Object.keys(tab.rects).forEach(function (key) {
      var r = tab.rects[key], target = parseInt(key, 10);
      var info = m.tabs.filter(function (t) { return t.index === target; })[0];
      if (!info) return;
      var b = document.createElement("button");
      b.type = "button";
      b.className = "sim-hit" + (target === tab.index ? " on" : "");
      b.title = info.name;
      b.setAttribute("aria-label", info.name);
      b.style.left = (100 * r[0] / W) + "%";
      b.style.top = (100 * r[1] / H) + "%";
      b.style.width = (100 * r[2] / W) + "%";
      b.style.height = (100 * r[3] / H) + "%";
      b.addEventListener("click", function (e) {
        e.preventDefault();
        e.stopPropagation();
        show(version, target);
      });
      hits.appendChild(b);
    });
    Array.prototype.forEach.call(bar.querySelectorAll("button"), function (b) {
      b.setAttribute("aria-pressed", b.getAttribute("data-v") === version ? "true" : "false");
    });
    // préchargement des autres onglets de cette version, sans bloquer
    m.tabs.forEach(function (t) { var p = new Image(); p.src = base + t.img; });
  }

  // chaque version se charge seule : une version absente cache son bouton, les autres restent
  var buttons = Array.prototype.slice.call(bar.querySelectorAll("button"));
  Promise.all(buttons.map(function (b) {
    return load(b.getAttribute("data-v")).catch(function () { b.hidden = true; });
  })).then(function () {
    var first = buttons.filter(function (b) { return sets[b.getAttribute("data-v")]; });
    if (!first.length) return;                       // images absentes : la capture fixe reste
    bar.hidden = false;
    note.hidden = false;
    box.classList.add("ready");
    buttons.forEach(function (b) {
      b.addEventListener("click", function () {
        var v = b.getAttribute("data-v");
        if (sets[v]) show(v, current.tab);
      });
    });
    show(sets.classic_era ? "classic_era" : first[0].getAttribute("data-v"), 0);
  });
})();

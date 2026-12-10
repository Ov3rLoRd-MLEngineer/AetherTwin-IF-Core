// Fondu des deux fonds selon le défilement : panorama de jour 100 % -> 0 entre 0 et 47,5 % de la page,
// campement du soir 0 -> 100 % entre 52,5 % et 100 %. Aucune donnée, aucun appel réseau.
(function () {
  var body = document.body, root = document.documentElement, waiting = false;
  function clamp(v) { return v < 0 ? 0 : v > 1 ? 1 : v; }
  function update() {
    waiting = false;
    var range = root.scrollHeight - window.innerHeight;
    var p = range > 0 ? window.scrollY / range : 0;
    body.style.setProperty("--fond-haut", clamp(1 - p / 0.475).toFixed(3));
    body.style.setProperty("--fond-bas", clamp((p - 0.525) / 0.475).toFixed(3));
  }
  function ask() { if (!waiting) { waiting = true; window.requestAnimationFrame(update); } }
  window.addEventListener("scroll", ask, { passive: true });
  window.addEventListener("resize", ask);
  update();
})();

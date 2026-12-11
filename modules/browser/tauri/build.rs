fn main() {
    // Commandes de l'application dÃ©clarÃ©es : chacune ne s'ouvre qu'aux webviews qui la reÃ§oivent par une capacitÃ©
    // (capabilities/barre.json : la barre seulement ; les pages web n'en reÃ§oivent aucune).
    let commands = &[
        "etat",
        "nouvel_onglet",
        "rouvrir_onglet",
        "favori",
        "fermer_onglet",
        "activer_onglet",
        "aller",
        "page",
        "ouvrir_page",
        "effacer_historique",
        "ouvrir_dossier",
    ];
    tauri_build::try_build(
        tauri_build::Attributes::new().app_manifest(tauri_build::AppManifest::new().commands(commands)),
    )
    .expect("tauri-build");
}

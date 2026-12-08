fn main() {
    // Commandes de l'application déclarées : chacune ne s'ouvre qu'aux webviews qui la reçoivent par une capacité
    // (capabilities/barre.json : la barre seulement ; les pages web n'en reçoivent aucune).
    let commands = &["etat", "nouvel_onglet", "fermer_onglet", "activer_onglet", "aller", "page"];
    tauri_build::try_build(
        tauri_build::Attributes::new().app_manifest(tauri_build::AppManifest::new().commands(commands)),
    )
    .expect("tauri-build");
}

// Fenêtre du navigateur d'AetherTwin : WebView2 de Windows par Tauri.
//
//     aethertwin-navigateur.exe <adresse> [--profil <dossier>]
//
// L'adresse (http, https ou fichier local) est calculée par modules/browser/app.py, qui écrit aussi la page
// d'accueil. Aucune commande de l'application n'est exposée aux pages : elles ne peuvent rien appeler ici.
// La navigation reste limitée à http, https et fichier ; le reste (javascript:, protocoles d'applications) est refusé.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::path::PathBuf;

use tauri::{Url, WebviewUrl, WebviewWindowBuilder};

const TITLE: &str = "Navigateur d'AetherTwin";

fn allowed(url: &Url) -> bool {
    matches!(url.scheme(), "http" | "https" | "file" | "tauri" | "about")
}

struct Args {
    url: Option<Url>,
    profile: Option<PathBuf>,
}

fn parse_args(mut args: impl Iterator<Item = String>) -> Result<Args, String> {
    let mut out = Args { url: None, profile: None };
    while let Some(arg) = args.next() {
        if arg == "--profil" {
            out.profile = Some(PathBuf::from(args.next().ok_or("--profil sans dossier")?));
        } else if out.url.is_none() {
            let url = Url::parse(&arg).map_err(|e| format!("adresse illisible : {e}"))?;
            if !matches!(url.scheme(), "http" | "https" | "file") {
                return Err(format!("protocole refusé : {}", url.scheme()));
            }
            out.url = Some(url);
        } else {
            return Err(format!("argument en trop : {arg}"));
        }
    }
    Ok(out)
}

fn main() {
    let args = match parse_args(std::env::args().skip(1)) {
        Ok(args) => args,
        Err(err) => {
            eprintln!("{err}");
            std::process::exit(2);
        }
    };
    tauri::Builder::default()
        .setup(move |app| {
            let target = match &args.url {
                Some(url) => WebviewUrl::External(url.clone()),
                None => WebviewUrl::App("index.html".into()),
            };
            let mut window = WebviewWindowBuilder::new(app, "principale", target)
                .title(TITLE)
                .inner_size(1280.0, 860.0)
                // fenêtre et pages en sombre : WebView2 annonce « prefers-color-scheme: dark » aux sites
                .theme(Some(tauri::Theme::Dark))
                .on_navigation(allowed)
                .on_document_title_changed(|window, title| {
                    let shown = if title.trim().is_empty() { TITLE.to_string() } else { format!("{title} — {TITLE}") };
                    let _ = window.set_title(&shown);
                });
            if let Some(dir) = &args.profile {
                window = window.data_directory(dir.clone());
            }
            window.build()?;
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("la fenêtre du navigateur n'a pas pu s'ouvrir");
}

#[cfg(test)]
mod tests {
    use super::*;

    fn parse(list: &[&str]) -> Result<Args, String> {
        parse_args(list.iter().map(|s| s.to_string()))
    }

    #[test]
    fn accepte_http_https_et_fichier() {
        assert!(parse(&["https://example.com/"]).unwrap().url.is_some());
        assert!(parse(&["http://example.com/"]).is_ok());
        assert!(parse(&["file:///C:/data/accueil.html"]).is_ok());
        assert!(parse(&[]).unwrap().url.is_none());
    }

    #[test]
    fn refuse_les_autres_protocoles() {
        assert!(parse(&["javascript:alert(1)"]).is_err());
        assert!(parse(&["ms-settings:privacy"]).is_err());
        assert!(parse(&["pas une adresse"]).is_err());
        assert!(parse(&["https://a.example", "https://b.example"]).is_err());
    }

    #[test]
    fn profil() {
        let a = parse(&["https://example.com", "--profil", "D:/x"]).unwrap();
        assert_eq!(a.profile, Some(PathBuf::from("D:/x")));
        assert!(parse(&["--profil"]).is_err());
    }

    #[test]
    fn navigation() {
        assert!(allowed(&Url::parse("https://example.com").unwrap()));
        assert!(!allowed(&Url::parse("javascript:void(0)").unwrap()));
        assert!(!allowed(&Url::parse("steam://run/1").unwrap()));
    }
}

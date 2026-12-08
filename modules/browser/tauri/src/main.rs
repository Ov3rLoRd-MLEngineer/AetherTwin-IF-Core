// Fenêtre du navigateur d'AetherTwin : WebView2 de Windows par Tauri, avec onglets.
//
//     aethertwin-navigateur.exe [<adresse>] [--profil <dossier>] [--accueil <adresse>]
//
// L'adresse (http, https ou fichier local) et la page d'accueil sont calculées par modules/browser/app.py.
// Une fenêtre, deux sortes de webviews :
//   - « barre » : page locale de l'application (dist/barre.html), onglets, précédent/suivant, barre d'adresse.
//     Elle seule peut appeler les commandes ci-dessous (capacité `capabilities/barre.json`, plus une
//     vérification de l'étiquette dans chaque commande).
//   - « onglet-N » : les pages web. Aucune commande ne leur est ouverte : elles ne peuvent rien appeler ici.
// La navigation reste limitée à http, https et fichier ; le reste (javascript:, protocoles d'applications) est refusé.
// Une page qui ouvre une nouvelle fenêtre (lien « target=_blank », window.open) s'ouvre dans un nouvel onglet.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::path::PathBuf;
use std::sync::Mutex;

use serde::Serialize;
use tauri::webview::{NewWindowResponse, PageLoadEvent, WebviewBuilder};
use tauri::window::WindowBuilder;
use tauri::{AppHandle, LogicalPosition, LogicalSize, Manager, Rect, Url, Webview, WebviewUrl, WindowEvent};

const TITLE: &str = "Navigateur d'AetherTwin";
const WINDOW: &str = "principale";
const BARRE: &str = "barre";
const TAB_PREFIX: &str = "onglet-";
/// Hauteur de la barre (onglets + boutons et adresse), en pixels logiques ; égale à `--hauteur` de barre.html.
const BAR: f64 = 80.0;
const DEFAULT_URL: &str = "https://www.google.com/";
const SEARCH: &str = "https://www.google.com/search";

fn allowed(url: &Url) -> bool {
    matches!(url.scheme(), "http" | "https" | "file" | "about")
}

/// La barre ne quitte jamais sa page locale (servie par l'application en tauri:// ou http://tauri.localhost).
fn barre_allowed(url: &Url) -> bool {
    url.scheme() == "tauri" || url.host_str() == Some("tauri.localhost")
}

struct Args {
    url: Option<Url>,
    profile: Option<PathBuf>,
    home: Option<Url>,
}

fn web_url(text: &str) -> Result<Url, String> {
    let url = Url::parse(text).map_err(|e| format!("adresse illisible : {e}"))?;
    if !matches!(url.scheme(), "http" | "https" | "file") {
        return Err(format!("protocole refusé : {}", url.scheme()));
    }
    Ok(url)
}

fn parse_args(mut args: impl Iterator<Item = String>) -> Result<Args, String> {
    let mut out = Args { url: None, profile: None, home: None };
    while let Some(arg) = args.next() {
        if arg == "--profil" {
            out.profile = Some(PathBuf::from(args.next().ok_or("--profil sans dossier")?));
        } else if arg == "--accueil" {
            out.home = Some(web_url(&args.next().ok_or("--accueil sans adresse")?)?);
        } else if out.url.is_none() {
            out.url = Some(web_url(&arg)?);
        } else {
            return Err(format!("argument en trop : {arg}"));
        }
    }
    Ok(out)
}

/// Texte tapé dans la barre d'adresse → adresse : une adresse complète, un nom de site (« exemple.fr/page »),
/// sinon une recherche. Rien d'autre que http, https et fichier n'est ouvert.
fn resolve(text: &str, home: &Url) -> Url {
    let t = text.trim();
    if t.is_empty() {
        return home.clone();
    }
    if let Ok(url) = Url::parse(t) {
        if matches!(url.scheme(), "http" | "https" | "file") {
            return url;
        }
    }
    if !t.contains(char::is_whitespace) {
        let local = t.starts_with("localhost") || t.starts_with("127.0.0.1");
        if local || t.contains('.') {
            let scheme = if local { "http" } else { "https" };
            if let Ok(url) = Url::parse(&format!("{scheme}://{t}")) {
                if url.host_str().is_some_and(|h| local || h.contains('.')) {
                    return url;
                }
            }
        }
    }
    Url::parse_with_params(SEARCH, &[("q", t)]).expect("adresse de recherche valide")
}

#[derive(Clone, Serialize)]
struct Tab {
    id: u32,
    title: String,
    url: String,
    loading: bool,
}

struct Etat {
    tabs: Vec<Tab>,
    active: u32,
    next: u32,
    home: Url,
    profile: Option<PathBuf>,
}

impl Etat {
    fn tab_mut(&mut self, id: u32) -> Option<&mut Tab> {
        self.tabs.iter_mut().find(|t| t.id == id)
    }

    /// Onglet à montrer quand `id` se ferme : celui de droite, sinon celui de gauche.
    fn neighbour(&self, id: u32) -> Option<u32> {
        let i = self.tabs.iter().position(|t| t.id == id)?;
        self.tabs.get(i + 1).or_else(|| i.checked_sub(1).and_then(|j| self.tabs.get(j))).map(|t| t.id)
    }
}

type Shared = Mutex<Etat>;

fn label(id: u32) -> String {
    format!("{TAB_PREFIX}{id}")
}

fn tab_id(webview: &Webview) -> Option<u32> {
    webview.label().strip_prefix(TAB_PREFIX)?.parse().ok()
}

fn window_size(app: &AppHandle) -> LogicalSize<f64> {
    app.get_window(WINDOW)
        .and_then(|w| {
            let scale = w.scale_factor().ok()?;
            Some(w.inner_size().ok()?.to_logical::<f64>(scale))
        })
        .unwrap_or(LogicalSize::new(1280.0, 860.0))
}

fn content_rect(app: &AppHandle) -> Rect {
    let size = window_size(app);
    Rect {
        position: LogicalPosition::new(0.0, BAR).into(),
        size: LogicalSize::new(size.width, (size.height - BAR).max(1.0)).into(),
    }
}

fn layout(app: &AppHandle) {
    let size = window_size(app);
    if let Some(barre) = app.get_webview(BARRE) {
        let _ = barre.set_bounds(Rect {
            position: LogicalPosition::new(0.0, 0.0).into(),
            size: LogicalSize::new(size.width, BAR).into(),
        });
    }
    let rect = content_rect(app);
    for (name, webview) in app.webviews() {
        if name.starts_with(TAB_PREFIX) {
            let _ = webview.set_bounds(rect);
        }
    }
}

fn state_json(app: &AppHandle) -> serde_json::Value {
    let state = app.state::<Shared>();
    let etat = state.lock().unwrap();
    serde_json::json!({ "tabs": etat.tabs, "active": etat.active })
}

/// Envoie l'état à la barre et met le titre de la page active dans celui de la fenêtre.
fn push(app: &AppHandle) {
    let json = state_json(app);
    if let Some(barre) = app.get_webview(BARRE) {
        let _ = barre.eval(format!("window.majOnglets && window.majOnglets({json})"));
    }
    let title = {
        let state = app.state::<Shared>();
        let etat = state.lock().unwrap();
        etat.tabs.iter().find(|t| t.id == etat.active).map(|t| t.title.trim().to_string())
    };
    if let Some(window) = app.get_window(WINDOW) {
        let shown = match title {
            Some(t) if !t.is_empty() => format!("{t} — {TITLE}"),
            _ => TITLE.to_string(),
        };
        let _ = window.set_title(&shown);
    }
}

fn update(app: &AppHandle, webview: &Webview, change: impl FnOnce(&mut Tab)) {
    let Some(id) = tab_id(webview) else { return };
    {
        let state = app.state::<Shared>();
        let mut etat = state.lock().unwrap();
        match etat.tab_mut(id) {
            Some(tab) => change(tab),
            None => return,
        }
    }
    push(app);
}

fn activate(app: &AppHandle, id: u32, focus: bool) {
    app.state::<Shared>().lock().unwrap().active = id;
    for (name, webview) in app.webviews() {
        if name.starts_with(TAB_PREFIX) {
            if name == label(id) {
                let _ = webview.show();
                if focus {
                    let _ = webview.set_focus();
                }
            } else {
                let _ = webview.hide();
            }
        }
    }
    push(app);
}

fn open_tab(app: &AppHandle, url: Url) -> tauri::Result<u32> {
    let window = app.get_window(WINDOW).ok_or(tauri::Error::WindowNotFound)?;
    let (id, profile) = {
        let state = app.state::<Shared>();
        let mut etat = state.lock().unwrap();
        let id = etat.next;
        etat.next += 1;
        etat.tabs.push(Tab { id, title: String::new(), url: url.to_string(), loading: true });
        (id, etat.profile.clone())
    };
    let (on_title, on_load, on_popup) = (app.clone(), app.clone(), app.clone());
    let mut builder = WebviewBuilder::new(label(id), WebviewUrl::External(url))
        .on_navigation(allowed)
        .on_document_title_changed(move |webview, title| update(&on_title, &webview, |t| t.title = title))
        .on_page_load(move |webview, payload| {
            let url = payload.url().to_string();
            let loading = matches!(payload.event(), PageLoadEvent::Started);
            update(&on_load, &webview, |t| {
                t.url = url;
                t.loading = loading;
            });
        })
        .on_new_window(move |url, _features| {
            if allowed(&url) {
                let app = on_popup.clone();
                tauri::async_runtime::spawn(async move {
                    let _ = open_tab(&app, url);
                });
            }
            NewWindowResponse::Deny
        });
    if let Some(dir) = profile {
        builder = builder.data_directory(dir);
    }
    let rect = content_rect(app);
    if let Err(err) = window.add_child(builder, rect.position, rect.size) {
        app.state::<Shared>().lock().unwrap().tabs.retain(|t| t.id != id);
        return Err(err);
    }
    activate(app, id, true);
    Ok(id)
}

fn close_tab(app: &AppHandle, id: u32) {
    let (next, was_active, empty) = {
        let state = app.state::<Shared>();
        let mut etat = state.lock().unwrap();
        let next = etat.neighbour(id);
        etat.tabs.retain(|t| t.id != id);
        (next, etat.active == id, etat.tabs.is_empty())
    };
    if let Some(webview) = app.get_webview(&label(id)) {
        let _ = webview.close();
    }
    if empty {
        if let Some(window) = app.get_window(WINDOW) {
            let _ = window.close();
        }
    } else if was_active {
        activate(app, next.unwrap_or(id), false);
    } else {
        push(app);
    }
}

fn active_tab(app: &AppHandle) -> Option<Webview> {
    let id = app.state::<Shared>().lock().unwrap().active;
    app.get_webview(&label(id))
}

fn home(app: &AppHandle) -> Url {
    app.state::<Shared>().lock().unwrap().home.clone()
}

fn barre_only(webview: &Webview) -> Result<(), String> {
    if webview.label() == BARRE {
        Ok(())
    } else {
        Err("commande réservée à la barre du navigateur".into())
    }
}

// Commandes asynchrones : créer une webview depuis une commande synchrone bloquerait la boucle principale.

#[tauri::command]
async fn etat(app: AppHandle, webview: Webview) -> Result<serde_json::Value, String> {
    barre_only(&webview)?;
    Ok(state_json(&app))
}

#[tauri::command]
async fn nouvel_onglet(app: AppHandle, webview: Webview, texte: Option<String>) -> Result<(), String> {
    barre_only(&webview)?;
    let url = resolve(texte.as_deref().unwrap_or(""), &home(&app));
    open_tab(&app, url).map(|_| ()).map_err(|e| e.to_string())
}

#[tauri::command]
async fn fermer_onglet(app: AppHandle, webview: Webview, id: u32) -> Result<(), String> {
    barre_only(&webview)?;
    close_tab(&app, id);
    Ok(())
}

#[tauri::command]
async fn activer_onglet(app: AppHandle, webview: Webview, id: u32) -> Result<(), String> {
    barre_only(&webview)?;
    if !app.state::<Shared>().lock().unwrap().tabs.iter().any(|t| t.id == id) {
        return Err(format!("onglet inconnu : {id}"));
    }
    activate(&app, id, true);
    Ok(())
}

#[tauri::command]
async fn aller(app: AppHandle, webview: Webview, texte: String) -> Result<(), String> {
    barre_only(&webview)?;
    let url = resolve(&texte, &home(&app));
    match active_tab(&app) {
        Some(tab) => {
            tab.navigate(url).map_err(|e| e.to_string())?;
            let _ = tab.set_focus();
            Ok(())
        }
        None => open_tab(&app, url).map(|_| ()).map_err(|e| e.to_string()),
    }
}

/// precedent, suivant, recharger, arreter, accueil : sur l'onglet affiché.
#[tauri::command]
async fn page(app: AppHandle, webview: Webview, action: String) -> Result<(), String> {
    barre_only(&webview)?;
    let tab = active_tab(&app).ok_or("aucun onglet")?;
    let done = match action.as_str() {
        "precedent" => tab.eval("history.back()"),
        "suivant" => tab.eval("history.forward()"),
        "recharger" => tab.reload(),
        "arreter" => tab.eval("window.stop()"),
        "accueil" => tab.navigate(home(&app)),
        other => return Err(format!("action inconnue : {other}")),
    };
    done.map_err(|e| e.to_string())
}

fn main() {
    let args = match parse_args(std::env::args().skip(1)) {
        Ok(args) => args,
        Err(err) => {
            eprintln!("{err}");
            std::process::exit(2);
        }
    };
    let default = Url::parse(DEFAULT_URL).expect("adresse par défaut valide");
    let start = args.url.clone().unwrap_or_else(|| default.clone());
    let initial = Etat { tabs: Vec::new(), active: 0, next: 1, home: args.home.clone().unwrap_or(default), profile: args.profile.clone() };
    tauri::Builder::default()
        .manage::<Shared>(Mutex::new(initial))
        .invoke_handler(tauri::generate_handler![etat, nouvel_onglet, fermer_onglet, activer_onglet, aller, page])
        .setup(move |app| {
            let window = WindowBuilder::new(app, WINDOW)
                .title(TITLE)
                .inner_size(1280.0, 860.0)
                // fenêtre et pages en sombre : WebView2 annonce « prefers-color-scheme: dark » aux sites
                .theme(Some(tauri::Theme::Dark))
                .build()?;
            let mut barre = WebviewBuilder::new(BARRE, WebviewUrl::App("barre.html".into())).on_navigation(barre_allowed);
            if let Some(dir) = &args.profile {
                barre = barre.data_directory(dir.clone());
            }
            let size = window.inner_size()?.to_logical::<f64>(window.scale_factor()?);
            window.add_child(barre, LogicalPosition::new(0.0, 0.0), LogicalSize::new(size.width, BAR))?;
            let handle = app.handle().clone();
            window.on_window_event(move |event| {
                if matches!(event, WindowEvent::Resized(_) | WindowEvent::ScaleFactorChanged { .. }) {
                    layout(&handle);
                }
            });
            open_tab(app.handle(), start.clone())?;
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
        assert!(parse(&["--accueil", "javascript:alert(1)"]).is_err());
    }

    #[test]
    fn profil_et_accueil() {
        let a = parse(&["https://example.com", "--profil", "D:/x", "--accueil", "file:///D:/a.html"]).unwrap();
        assert_eq!(a.profile, Some(PathBuf::from("D:/x")));
        assert_eq!(a.home.unwrap().as_str(), "file:///D:/a.html");
        assert!(parse(&["--profil"]).is_err());
        assert!(parse(&["--accueil"]).is_err());
    }

    #[test]
    fn navigation() {
        assert!(allowed(&Url::parse("https://example.com").unwrap()));
        assert!(!allowed(&Url::parse("javascript:void(0)").unwrap()));
        assert!(!allowed(&Url::parse("steam://run/1").unwrap()));
        assert!(barre_allowed(&Url::parse("http://tauri.localhost/barre.html").unwrap()));
        assert!(!barre_allowed(&Url::parse("https://example.com/").unwrap()));
    }

    #[test]
    fn barre_d_adresse() {
        let home = Url::parse("file:///D:/accueil.html").unwrap();
        let go = |t: &str| resolve(t, &home).to_string();
        assert_eq!(go(""), "file:///D:/accueil.html");
        assert_eq!(go("https://example.com/a?b=1"), "https://example.com/a?b=1");
        assert_eq!(go("exemple.fr/page"), "https://exemple.fr/page");
        assert_eq!(go("exemple.fr:8080"), "https://exemple.fr:8080/");
        assert_eq!(go("localhost:5760"), "http://localhost:5760/");
        assert_eq!(go("notes de patch 12.2"), "https://www.google.com/search?q=notes+de+patch+12.2");
        assert_eq!(go("javascript:alert(1)"), "https://www.google.com/search?q=javascript%3Aalert%281%29");
        assert_eq!(go("chat"), "https://www.google.com/search?q=chat");
    }

    #[test]
    fn voisin_quand_un_onglet_se_ferme() {
        let tab = |id| Tab { id, title: String::new(), url: String::new(), loading: false };
        let etat = Etat {
            tabs: vec![tab(1), tab(2), tab(3)],
            active: 2,
            next: 4,
            home: Url::parse(DEFAULT_URL).unwrap(),
            profile: None,
        };
        assert_eq!(etat.neighbour(2), Some(3));
        assert_eq!(etat.neighbour(3), Some(2));
        assert_eq!(etat.neighbour(1), Some(2));
        assert_eq!(etat.neighbour(9), None);
    }
}

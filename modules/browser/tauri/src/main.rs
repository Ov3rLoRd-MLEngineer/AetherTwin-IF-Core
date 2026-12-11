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
// Un lien « target=_blank » s'ouvre dans un nouvel onglet ; une fenêtre surgissante à taille fixée (connexion
// « Se connecter avec… ») s'ouvre dans sa propre fenêtre, reliée à la page qui l'a ouverte.
// Historique, téléchargements et favoris : journal.rs (gardés sur le PC, dossier `--donnees`) ; progression des
// téléchargements : progression.rs. Raccourcis dans les pages : clavier.rs. Ctrl+Maj+T rouvre les onglets fermés.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::path::PathBuf;
use std::sync::Mutex;
use std::time::{Duration, Instant};

mod clavier;
mod journal;
mod progression;

use clavier::Raccourci;
use journal::{Journal, Page};
use serde::Serialize;
use tauri::webview::{DownloadEvent, NewWindowResponse, PageLoadEvent, WebviewBuilder};
use tauri::window::WindowBuilder;
use tauri::{
    AppHandle, LogicalPosition, LogicalSize, Manager, Rect, Url, Webview, WebviewUrl, WebviewWindowBuilder, WindowEvent,
};

const TITLE: &str = "Navigateur d'AetherTwin";
const WINDOW: &str = "principale";
const BARRE: &str = "barre";
const TAB_PREFIX: &str = "onglet-";
/// Hauteur de la barre (onglets, boutons et adresse, favoris), en pixels logiques ; égale à `--hauteur` de barre.html.
const BAR: f64 = 108.0;
/// Onglets fermés que Ctrl+Maj+T peut rouvrir, au plus.
const MAX_FERMES: usize = 25;
/// Délai minimal entre deux mises à jour de la progression d'un téléchargement à l'écran.
const PROGRESSION: Duration = Duration::from_millis(1500);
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
    data: Option<PathBuf>,
}

fn web_url(text: &str) -> Result<Url, String> {
    let url = Url::parse(text).map_err(|e| format!("adresse illisible : {e}"))?;
    if !matches!(url.scheme(), "http" | "https" | "file") {
        return Err(format!("protocole refusé : {}", url.scheme()));
    }
    Ok(url)
}

fn parse_args(mut args: impl Iterator<Item = String>) -> Result<Args, String> {
    let mut out = Args { url: None, profile: None, home: None, data: None };
    while let Some(arg) = args.next() {
        if arg == "--profil" {
            out.profile = Some(PathBuf::from(args.next().ok_or("--profil sans dossier")?));
        } else if arg == "--donnees" {
            out.data = Some(PathBuf::from(args.next().ok_or("--donnees sans dossier")?));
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
    journal: Journal,
    popups: u32,
    /// adresses des onglets fermés, la plus récente à la fin
    fermes: Vec<String>,
    /// dernière mise à jour de la progression à l'écran
    progression: Option<Instant>,
}

impl Etat {
    fn new(home: Url, profile: Option<PathBuf>, journal: Journal) -> Etat {
        Etat { tabs: Vec::new(), active: 0, next: 1, home, profile, journal, popups: 0, fermes: Vec::new(), progression: None }
    }

    /// Onglet fermé : son adresse est gardée pour Ctrl+Maj+T (pas les pages du journal ni « about: »).
    fn remember_closed(&mut self, url: &str) {
        if self.special(url).is_some() || !(url.starts_with("http") || url.starts_with("file:")) {
            return;
        }
        self.fermes.push(url.to_string());
        let extra = self.fermes.len().saturating_sub(MAX_FERMES);
        self.fermes.drain(..extra);
    }

    fn tab_mut(&mut self, id: u32) -> Option<&mut Tab> {
        self.tabs.iter_mut().find(|t| t.id == id)
    }

    /// Onglet à montrer quand `id` se ferme : celui de droite, sinon celui de gauche.
    fn neighbour(&self, id: u32) -> Option<u32> {
        let i = self.tabs.iter().position(|t| t.id == id)?;
        self.tabs.get(i + 1).or_else(|| i.checked_sub(1).and_then(|j| self.tabs.get(j))).map(|t| t.id)
    }

    /// Page « Historique » ou « Téléchargements » affichée à cette adresse, s'il y en a une.
    fn special(&self, url: &str) -> Option<Page> {
        [Page::Historique, Page::Telechargements].into_iter().find(|&kind| {
            self.journal.page_path(kind).and_then(|p| Url::from_file_path(p).ok()).is_some_and(|u| u.as_str() == url)
        })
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
    let current = etat.tabs.iter().find(|t| t.id == etat.active);
    let special = current.and_then(|t| etat.special(&t.url)).map(Page::name);
    let favori = current.is_some_and(|t| etat.journal.is_favorite(&t.url));
    serde_json::json!({
        "tabs": etat.tabs,
        "active": etat.active,
        "special": special,
        "downloads": etat.journal.downloads_running(),
        "progression": etat.journal.downloads_percent(),
        "journal": etat.journal.dir.is_some(),
        "favoris": etat.journal.bar_favorites(),
        "favori": favori,
        "fermes": etat.fermes.len(),
    })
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
    let (on_title, on_load, on_popup, on_download, on_bytes) = (app.clone(), app.clone(), app.clone(), app.clone(), app.clone());
    let mut builder = WebviewBuilder::new(label(id), WebviewUrl::External(url))
        .on_navigation(allowed)
        .on_document_title_changed(move |webview, title| {
            update(&on_title, &webview, |t| t.title = title.clone());
            let state = on_title.state::<Shared>();
            let mut etat = state.lock().unwrap();
            if let Some(url) = tab_id(&webview).and_then(|id| etat.tab_mut(id)).map(|t| t.url.clone()) {
                etat.journal.title(&url, &title);
            }
        })
        .on_page_load(move |webview, payload| {
            let url = payload.url().to_string();
            let loading = matches!(payload.event(), PageLoadEvent::Started);
            let mut title = String::new();
            update(&on_load, &webview, |t| {
                t.url = url.clone();
                t.loading = loading;
                title = t.title.clone();
            });
            if !loading {
                on_load.state::<Shared>().lock().unwrap().journal.visit(&url, &title, journal::now());
            }
        })
        .on_new_window(move |url, features| {
            if !allowed(&url) {
                return NewWindowResponse::Deny;
            }
            if features.size().is_some() {
                // fenêtre surgissante (connexion) : sa propre fenêtre, reliée à la page qui l'ouvre
                if let Some(window) = open_popup(&on_popup, features) {
                    return NewWindowResponse::Create { window };
                }
            }
            let app = on_popup.clone();
            tauri::async_runtime::spawn(async move {
                let _ = open_tab(&app, url);
            });
            NewWindowResponse::Deny
        })
        .on_download(move |_webview, event| {
            download_event(&on_download, event);
            true
        });
    if let Some(dir) = profile {
        builder = builder.data_directory(dir);
    }
    let rect = content_rect(app);
    let webview = match window.add_child(builder, rect.position, rect.size) {
        Ok(webview) => webview,
        Err(err) => {
            app.state::<Shared>().lock().unwrap().tabs.retain(|t| t.id != id);
            return Err(err);
        }
    };
    let keys = app.clone();
    clavier::installer(&webview, move |r| shortcut(&keys, r));
    progression::installer(&webview, move |url, recu, total| download_progress(&on_bytes, &url, recu, total));
    activate(app, id, true);
    Ok(id)
}

fn open_popup(app: &AppHandle, features: tauri::webview::NewWindowFeatures) -> Option<tauri::WebviewWindow> {
    let n = {
        let state = app.state::<Shared>();
        let mut etat = state.lock().unwrap();
        etat.popups += 1;
        etat.popups
    };
    WebviewWindowBuilder::new(app, format!("fenetre-{n}"), WebviewUrl::External("about:blank".parse().ok()?))
        .window_features(features)
        .title(TITLE)
        .theme(Some(tauri::Theme::Dark))
        .on_navigation(allowed)
        .on_document_title_changed(|window, title| {
            let shown = if title.trim().is_empty() { TITLE.to_string() } else { format!("{title} — {TITLE}") };
            let _ = window.set_title(&shown);
        })
        .build()
        .ok()
}

/// Nom de fichier tiré d'une adresse (dernier morceau du chemin), sans caractère interdit par Windows.
fn file_name(url: &Url) -> String {
    let raw = url.path_segments().and_then(|mut s| s.next_back()).unwrap_or("");
    let decoded = percent_decode(raw);
    let clean: String = decoded
        .chars()
        .map(|c| if c.is_control() || "<>:\"/\\|?*".contains(c) { '_' } else { c })
        .collect::<String>()
        .trim_matches(|c: char| c == '.' || c.is_whitespace())
        .to_string();
    if clean.is_empty() { "telechargement".into() } else { clean }
}

fn percent_decode(text: &str) -> String {
    let bytes = text.as_bytes();
    let mut out = Vec::with_capacity(bytes.len());
    let mut i = 0;
    while i < bytes.len() {
        if bytes[i] == b'%' && i + 2 < bytes.len() {
            if let Some(b) = std::str::from_utf8(&bytes[i + 1..i + 3]).ok().and_then(|h| u8::from_str_radix(h, 16).ok()) {
                out.push(b);
                i += 3;
                continue;
            }
        }
        out.push(bytes[i]);
        i += 1;
    }
    String::from_utf8_lossy(&out).into_owned()
}

fn download_event(app: &AppHandle, event: DownloadEvent<'_>) {
    {
        let state = app.state::<Shared>();
        let mut etat = state.lock().unwrap();
        match event {
            DownloadEvent::Requested { url, destination } => {
                if destination.as_os_str().is_empty() || destination.is_relative() {
                    if let Ok(dir) = app.path().download_dir() {
                        *destination = dir.join(file_name(&url));
                    }
                }
                etat.journal.download_started(url.as_str(), &destination.to_string_lossy(), journal::now());
            }
            DownloadEvent::Finished { url, path, success } => {
                let path = path.map(|p| p.to_string_lossy().into_owned());
                etat.journal.download_finished(url.as_str(), path.as_deref(), success);
            }
            _ => {}
        }
    }
    refresh_page(app, Page::Telechargements);
    push(app);
}

/// Octets reçus : gardés à chaque événement, montrés (badge, page des téléchargements) au plus toutes les 1,5 s.
fn download_progress(app: &AppHandle, url: &str, recu: u64, total: u64) {
    let show = {
        let state = app.state::<Shared>();
        let mut etat = state.lock().unwrap();
        let known = etat.journal.download_progress(url, recu, total);
        let due = etat.progression.is_none_or(|t| t.elapsed() >= PROGRESSION);
        if known && due {
            etat.progression = Some(Instant::now());
        }
        known && due
    };
    if show {
        let app = app.clone();
        tauri::async_runtime::spawn(async move {
            refresh_page(&app, Page::Telechargements);
            push(&app);
        });
    }
}

/// Réécrit une page « Historique »/« Téléchargements » et recharge les onglets qui l'affichent.
fn refresh_page(app: &AppHandle, kind: Page) {
    let showing: Vec<u32> = {
        let state = app.state::<Shared>();
        let etat = state.lock().unwrap();
        let ids: Vec<u32> = etat.tabs.iter().filter(|t| etat.special(&t.url) == Some(kind)).map(|t| t.id).collect();
        if !ids.is_empty() {
            etat.journal.write_page(kind);
        }
        ids
    };
    for id in showing {
        if let Some(webview) = app.get_webview(&label(id)) {
            let _ = webview.reload();
        }
    }
}

/// Ouvre la page dans un onglet, ou montre (et recharge) celui qui l'affiche déjà.
fn open_special(app: &AppHandle, kind: Page) -> Result<(), String> {
    let (path, existing) = {
        let state = app.state::<Shared>();
        let etat = state.lock().unwrap();
        let path = etat.journal.write_page(kind).ok_or("pas de dossier de données (--donnees)")?;
        let existing = etat.tabs.iter().find(|t| etat.special(&t.url) == Some(kind)).map(|t| t.id);
        (path, existing)
    };
    match existing {
        Some(id) => {
            activate(app, id, true);
            if let Some(webview) = app.get_webview(&label(id)) {
                let _ = webview.reload();
            }
            Ok(())
        }
        None => {
            let url = Url::from_file_path(&path).map_err(|_| "chemin de page illisible".to_string())?;
            open_tab(app, url).map(|_| ()).map_err(|e| e.to_string())
        }
    }
}

fn cycle(app: &AppHandle, step: isize) {
    let next = {
        let state = app.state::<Shared>();
        let etat = state.lock().unwrap();
        let n = etat.tabs.len() as isize;
        let i = etat.tabs.iter().position(|t| t.id == etat.active).unwrap_or(0) as isize;
        (n > 1).then(|| etat.tabs[((i + step).rem_euclid(n)) as usize].id)
    };
    if let Some(id) = next {
        activate(app, id, true);
    }
}

/// Raccourci tapé dans une page : exécuté hors de la boucle principale (créer un onglet l'attendrait).
fn shortcut(app: &AppHandle, r: Raccourci) {
    let app = app.clone();
    tauri::async_runtime::spawn(async move {
        match r {
            Raccourci::NouvelOnglet => {
                let _ = open_tab(&app, home(&app));
            }
            Raccourci::RouvrirOnglet => {
                let _ = reopen(&app);
            }
            Raccourci::Favori => {
                let _ = toggle_favorite(&app);
            }
            Raccourci::FermerOnglet => {
                let id = app.state::<Shared>().lock().unwrap().active;
                close_tab(&app, id);
            }
            Raccourci::Adresse => {
                if let Some(barre) = app.get_webview(BARRE) {
                    let _ = barre.set_focus();
                    let _ = barre.eval("window.focusAdresse && window.focusAdresse()");
                }
            }
            Raccourci::OngletSuivant => cycle(&app, 1),
            Raccourci::OngletPrecedent => cycle(&app, -1),
            Raccourci::Historique => {
                let _ = open_special(&app, Page::Historique);
            }
            Raccourci::Telechargements => {
                let _ = open_special(&app, Page::Telechargements);
            }
        }
    });
}

fn close_tab(app: &AppHandle, id: u32) {
    let (next, was_active, empty) = {
        let state = app.state::<Shared>();
        let mut etat = state.lock().unwrap();
        let next = etat.neighbour(id);
        if let Some(url) = etat.tabs.iter().find(|t| t.id == id).map(|t| t.url.clone()) {
            etat.remember_closed(&url);
        }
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

/// Rouvre le dernier onglet fermé (Ctrl+Maj+T).
fn reopen(app: &AppHandle) -> Result<(), String> {
    let url = app.state::<Shared>().lock().unwrap().fermes.pop().ok_or("aucun onglet fermé à rouvrir")?;
    let url = Url::parse(&url).map_err(|e| e.to_string())?;
    open_tab(app, url).map(|_| ()).map_err(|e| e.to_string())
}

/// Étoile (Ctrl+D) : la page affichée entre dans la barre de favoris, ou en sort si elle y est.
fn toggle_favorite(app: &AppHandle) -> Result<bool, String> {
    let added = {
        let state = app.state::<Shared>();
        let mut etat = state.lock().unwrap();
        let tab = etat.tabs.iter().find(|t| t.id == etat.active).cloned().ok_or("aucun onglet")?;
        etat.journal.toggle_favorite(&tab.url, &tab.title).ok_or("seule une page web peut aller dans les favoris")?
    };
    push(app);
    Ok(added)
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
async fn rouvrir_onglet(app: AppHandle, webview: Webview) -> Result<(), String> {
    barre_only(&webview)?;
    reopen(&app)
}

#[tauri::command]
async fn favori(app: AppHandle, webview: Webview) -> Result<bool, String> {
    barre_only(&webview)?;
    toggle_favorite(&app)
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

/// historique, telechargements : la page dans un onglet.
#[tauri::command]
async fn ouvrir_page(app: AppHandle, webview: Webview, nom: String) -> Result<(), String> {
    barre_only(&webview)?;
    open_special(&app, Page::parse(&nom).ok_or(format!("page inconnue : {nom}"))?)
}

#[tauri::command]
async fn effacer_historique(app: AppHandle, webview: Webview) -> Result<(), String> {
    barre_only(&webview)?;
    app.state::<Shared>().lock().unwrap().journal.clear_history();
    refresh_page(&app, Page::Historique);
    Ok(())
}

/// Ouvre le dossier Téléchargements de Windows dans l'Explorateur.
#[tauri::command]
async fn ouvrir_dossier(app: AppHandle, webview: Webview) -> Result<(), String> {
    barre_only(&webview)?;
    let dir = app.path().download_dir().map_err(|e| e.to_string())?;
    let explorer = std::env::var_os("SystemRoot").map(PathBuf::from).unwrap_or_else(|| "C:\\Windows".into());
    std::process::Command::new(explorer.join("explorer.exe")).arg(dir).spawn().map(|_| ()).map_err(|e| e.to_string())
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
    let initial = Etat::new(args.home.clone().unwrap_or(default), args.profile.clone(), Journal::load(args.data.clone()));
    tauri::Builder::default()
        .manage::<Shared>(Mutex::new(initial))
        .invoke_handler(tauri::generate_handler![
            etat,
            nouvel_onglet,
            rouvrir_onglet,
            favori,
            fermer_onglet,
            activer_onglet,
            aller,
            page,
            ouvrir_page,
            effacer_historique,
            ouvrir_dossier
        ])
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
            window.on_window_event(move |event| match event {
                WindowEvent::Resized(_) | WindowEvent::ScaleFactorChanged { .. } => layout(&handle),
                // fenêtre principale fermée : les fenêtres de connexion encore ouvertes se ferment avec elle
                WindowEvent::Destroyed => handle.exit(0),
                _ => {}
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
        assert_eq!(parse(&["--donnees", "D:/d"]).unwrap().data, Some(PathBuf::from("D:/d")));
    }

    #[test]
    fn nom_de_fichier_telecharge() {
        let name = |u: &str| file_name(&Url::parse(u).unwrap());
        assert_eq!(name("https://e.fr/docs/Notes%20de%20patch.pdf?x=1"), "Notes de patch.pdf");
        assert_eq!(name("https://e.fr/"), "telechargement");
        assert_eq!(name("https://e.fr/a%3Cb%3E%2F..%5Cc.txt"), "a_b__.._c.txt");
        assert_eq!(name("https://e.fr/..."), "telechargement");
    }

    #[test]
    fn page_speciale_reconnue() {
        let dir = std::env::temp_dir().join("aethertwin-special");
        let etat = Etat::new(Url::parse(DEFAULT_URL).unwrap(), None, Journal { dir: Some(dir.clone()), ..Default::default() });
        let url = Url::from_file_path(dir.join("historique.html")).unwrap();
        assert_eq!(etat.special(url.as_str()), Some(Page::Historique));
        assert_eq!(etat.special("https://e.fr/historique.html"), None);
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
        let mut etat = Etat::new(Url::parse(DEFAULT_URL).unwrap(), None, Journal::default());
        etat.tabs = vec![tab(1), tab(2), tab(3)];
        etat.active = 2;
        assert_eq!(etat.neighbour(2), Some(3));
        assert_eq!(etat.neighbour(3), Some(2));
        assert_eq!(etat.neighbour(1), Some(2));
        assert_eq!(etat.neighbour(9), None);
    }

    #[test]
    fn onglets_fermes_a_rouvrir() {
        let mut etat = Etat::new(Url::parse(DEFAULT_URL).unwrap(), None, Journal::default());
        etat.remember_closed("https://a.fr/");
        etat.remember_closed("about:blank");
        etat.remember_closed("file:///D:/accueil.html");
        assert_eq!(etat.fermes, ["https://a.fr/", "file:///D:/accueil.html"]);
        for i in 0..40 {
            etat.remember_closed(&format!("https://e.fr/{i}"));
        }
        assert_eq!(etat.fermes.len(), MAX_FERMES);
        assert_eq!(etat.fermes.last().unwrap(), "https://e.fr/39");
    }
}

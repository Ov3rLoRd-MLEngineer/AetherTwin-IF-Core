// Historique et téléchargements du navigateur : gardés sur le PC seulement, dans le dossier de données passé par
// `--donnees` (data/browser/ pour app.py, non versionné). Rien n'est envoyé nulle part.
//
// Les pages « Historique » et « Téléchargements » sont des fichiers HTML écrits ici puis ouverts dans un onglet
// comme n'importe quel fichier : elles n'ont aucune permission. Les données y sont en JSON (« < » échappé) et
// affichées par textContent : un titre de page piégé reste du texte.

use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

use serde::{Deserialize, Serialize};

/// Visites gardées au plus (les plus anciennes partent en premier).
pub const MAX_VISITS: usize = 3000;
pub const MAX_DOWNLOADS: usize = 300;

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Visite {
    pub url: String,
    pub title: String,
    pub time: u64,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Telechargement {
    pub url: String,
    pub path: String,
    /// "en cours", "terminé" ou "échec"
    pub state: String,
    pub time: u64,
}

#[derive(Default)]
pub struct Journal {
    pub dir: Option<PathBuf>,
    pub visits: Vec<Visite>,
    pub downloads: Vec<Telechargement>,
}

pub fn now() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0)
}

fn read_list<T: for<'de> Deserialize<'de>>(path: &Path) -> Vec<T> {
    std::fs::read_to_string(path).ok().and_then(|s| serde_json::from_str(&s).ok()).unwrap_or_default()
}

/// Écrit d'abord un fichier voisin puis le renomme : un arrêt brutal ne laisse pas un JSON coupé.
fn write_list<T: Serialize>(path: &Path, list: &[T]) {
    let Ok(text) = serde_json::to_string(list) else { return };
    let tmp = path.with_extension("json.tmp");
    if std::fs::write(&tmp, text).is_ok() {
        let _ = std::fs::rename(&tmp, path);
    }
}

impl Journal {
    pub fn load(dir: Option<PathBuf>) -> Journal {
        let mut journal = Journal { dir, ..Default::default() };
        if let Some(dir) = &journal.dir {
            journal.visits = read_list(&dir.join("historique.json"));
            journal.downloads = read_list(&dir.join("telechargements.json"));
            // un téléchargement « en cours » au moment d'un arrêt n'a jamais fini
            for d in journal.downloads.iter_mut().filter(|d| d.state == "en cours") {
                d.state = "interrompu".into();
            }
        }
        journal
    }

    fn save_visits(&self) {
        if let Some(dir) = &self.dir {
            let _ = std::fs::create_dir_all(dir);
            write_list(&dir.join("historique.json"), &self.visits);
        }
    }

    fn save_downloads(&self) {
        if let Some(dir) = &self.dir {
            let _ = std::fs::create_dir_all(dir);
            write_list(&dir.join("telechargements.json"), &self.downloads);
        }
    }

    /// Page web chargée. Les fichiers locaux (accueil, pages de ce journal) ne vont pas dans l'historique ;
    /// recharger la même page ne fait pas de doublon.
    pub fn visit(&mut self, url: &str, title: &str, time: u64) {
        if !(url.starts_with("http://") || url.starts_with("https://")) {
            return;
        }
        match self.visits.last_mut() {
            Some(last) if last.url == url => {
                last.time = time;
                if !title.trim().is_empty() {
                    last.title = title.trim().to_string();
                }
            }
            _ => self.visits.push(Visite { url: url.into(), title: title.trim().into(), time }),
        }
        let extra = self.visits.len().saturating_sub(MAX_VISITS);
        self.visits.drain(..extra);
        self.save_visits();
    }

    /// Le titre arrive souvent après la fin du chargement : il complète la dernière visite de cette adresse.
    pub fn title(&mut self, url: &str, title: &str) {
        let title = title.trim();
        if title.is_empty() {
            return;
        }
        if let Some(v) = self.visits.iter_mut().rev().take(20).find(|v| v.url == url) {
            if v.title != title {
                v.title = title.to_string();
                self.save_visits();
            }
        }
    }

    pub fn clear_history(&mut self) {
        self.visits.clear();
        self.save_visits();
    }

    pub fn download_started(&mut self, url: &str, path: &str, time: u64) {
        self.downloads.push(Telechargement { url: url.into(), path: path.into(), state: "en cours".into(), time });
        let extra = self.downloads.len().saturating_sub(MAX_DOWNLOADS);
        self.downloads.drain(..extra);
        self.save_downloads();
    }

    pub fn download_finished(&mut self, url: &str, path: Option<&str>, success: bool) {
        if let Some(d) = self.downloads.iter_mut().rev().find(|d| d.url == url && d.state == "en cours") {
            d.state = if success { "terminé" } else { "échec" }.into();
            if let Some(p) = path.filter(|p| !p.is_empty()) {
                d.path = p.into();
            }
            self.save_downloads();
        }
    }

    pub fn downloads_running(&self) -> usize {
        self.downloads.iter().filter(|d| d.state == "en cours").count()
    }

    pub fn page_path(&self, kind: Page) -> Option<PathBuf> {
        self.dir.as_ref().map(|d| d.join(kind.file()))
    }

    /// Écrit la page et renvoie son chemin.
    pub fn write_page(&self, kind: Page) -> Option<PathBuf> {
        let path = self.page_path(kind)?;
        let data = match kind {
            Page::Historique => serde_json::to_string(&self.visits),
            Page::Telechargements => serde_json::to_string(&self.downloads),
        }
        .ok()?;
        std::fs::create_dir_all(path.parent()?).ok()?;
        std::fs::write(&path, page_html(kind, &data)).ok()?;
        Some(path)
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Page {
    Historique,
    Telechargements,
}

impl Page {
    pub fn parse(name: &str) -> Option<Page> {
        match name {
            "historique" => Some(Page::Historique),
            "telechargements" => Some(Page::Telechargements),
            _ => None,
        }
    }

    pub fn name(self) -> &'static str {
        match self {
            Page::Historique => "historique",
            Page::Telechargements => "telechargements",
        }
    }

    fn file(self) -> &'static str {
        match self {
            Page::Historique => "historique.html",
            Page::Telechargements => "telechargements.html",
        }
    }
}

/// JSON placé dans un <script> : « < » échappé, la donnée ne peut pas fermer la balise.
fn script_json(json: &str) -> String {
    json.replace('<', "\\u003c").replace('\u{2028}', "\\u2028").replace('\u{2029}', "\\u2029")
}

const PAGE_STYLE: &str = "body{background:#16161c;color:#e8e4d8;font:14px 'Segoe UI',sans-serif;margin:24px 48px}\
h1{font:600 26px Georgia,serif;color:#c9a45c;margin:0 0 14px}h2{font-size:14px;color:#9a968c;margin:22px 0 6px;\
text-transform:capitalize}input{width:100%;max-width:640px;box-sizing:border-box;padding:8px 12px;\
background:#121217;color:#e8e4d8;border:1px solid #33333f;border-radius:6px;font:inherit}\
.l{display:flex;gap:12px;padding:5px 8px;border-radius:6px;align-items:baseline}.l:hover{background:#22222b}\
.h{color:#9a968c;width:48px;flex:none}.t{flex:1;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}\
a{color:#e8e4d8;text-decoration:none}a:hover{text-decoration:underline}\
.u{color:#7d7a72;font-size:12px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis;max-width:40%}\
.s{width:90px;flex:none;color:#c9a45c}.vide{color:#9a968c}";

const PAGE_SCRIPT: &str = r#"
const $ = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x !== undefined) e.textContent = x; return e; };
const jour = (t) => new Date(t * 1000).toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
const heure = (t) => new Date(t * 1000).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
const nom = (p) => p.split(/[\\/]/).pop() || p;
function rendre() {
  const q = document.getElementById("q").value.trim().toLowerCase();
  const liste = document.getElementById("liste");
  liste.textContent = "";
  let dernier = "", vus = 0;
  for (const e of DONNEES.slice().reverse()) {
    const texte = (e.title || "") + " " + e.url + " " + (e.path || "");
    if (q && !texte.toLowerCase().includes(q)) continue;
    const j = jour(e.time);
    if (j !== dernier) { liste.append($("h2", "", j)); dernier = j; }
    const l = $("div", "l");
    l.append($("span", "h", heure(e.time)));
    if (TYPE === "historique") {
      const a = $("a", "t", e.title || e.url); a.href = e.url; a.title = e.url;
      l.append(a, $("span", "u", new URL(e.url).host));
    } else {
      l.append($("span", "s", e.state), $("span", "t", nom(e.path) || e.url));
      const u = $("span", "u", e.path || e.url); u.title = e.url; l.append(u);
    }
    liste.append(l);
    if (++vus >= 1500) break;
  }
  if (!vus) liste.append($("p", "vide", q ? "Rien ne correspond." : VIDE));
}
document.getElementById("q").addEventListener("input", rendre);
rendre();
"#;

pub fn page_html(kind: Page, data_json: &str) -> String {
    let (title, empty, help) = match kind {
        Page::Historique => (
            "Historique",
            "Aucune page visitée pour l'instant.",
            "Pages web visitées, gardées sur ce PC seulement. Bouton « Effacer l'historique » dans la barre.",
        ),
        Page::Telechargements => (
            "Téléchargements",
            "Aucun téléchargement pour l'instant.",
            "Fichiers enregistrés dans le dossier Téléchargements de Windows. Bouton « Ouvrir le dossier » dans la barre.",
        ),
    };
    format!(
        "<!DOCTYPE html><html lang=\"fr\"><head><meta charset=\"utf-8\"><title>{title}</title>\
<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'\">\
<style>{PAGE_STYLE}</style></head><body><h1>{title}</h1><p class=\"vide\">{help}</p>\
<input id=\"q\" placeholder=\"Chercher\" autofocus><div id=\"liste\"></div>\
<script>const TYPE = \"{kind}\"; const VIDE = \"{empty}\"; const DONNEES = {data};{PAGE_SCRIPT}</script></body></html>",
        kind = kind.name(),
        data = script_json(data_json),
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    fn temp(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("aethertwin-journal-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        dir
    }

    #[test]
    fn historique_sans_doublon_ni_fichier_local() {
        let dir = temp("hist");
        let mut j = Journal::load(Some(dir.clone()));
        j.visit("https://exemple.fr/", "", 10);
        j.visit("https://exemple.fr/", "", 11);
        j.title("https://exemple.fr/", "  Exemple  ");
        j.visit("file:///D:/accueil.html", "Accueil", 12);
        j.visit("https://autre.fr/", "Autre", 13);
        assert_eq!(j.visits.len(), 2);
        assert_eq!(j.visits[0], Visite { url: "https://exemple.fr/".into(), title: "Exemple".into(), time: 11 });
        let again = Journal::load(Some(dir.clone()));
        assert_eq!(again.visits, j.visits);
        j.clear_history();
        assert!(Journal::load(Some(dir.clone())).visits.is_empty());
        let _ = std::fs::remove_dir_all(dir);
    }

    #[test]
    fn historique_limite() {
        let mut j = Journal::default();
        for i in 0..(MAX_VISITS + 5) {
            j.visit(&format!("https://e.fr/{i}"), "", i as u64);
        }
        assert_eq!(j.visits.len(), MAX_VISITS);
        assert_eq!(j.visits[0].url, "https://e.fr/5");
    }

    #[test]
    fn telechargements() {
        let dir = temp("dl");
        let mut j = Journal::load(Some(dir.clone()));
        j.download_started("https://e.fr/a.pdf", "C:/Users/x/Downloads/a.pdf", 5);
        j.download_started("https://e.fr/b.zip", "", 6);
        assert_eq!(j.downloads_running(), 2);
        j.download_finished("https://e.fr/a.pdf", Some("C:/Users/x/Downloads/a (1).pdf"), true);
        j.download_finished("https://e.fr/inconnu", None, true);
        assert_eq!(j.downloads[0].state, "terminé");
        assert_eq!(j.downloads[0].path, "C:/Users/x/Downloads/a (1).pdf");
        assert_eq!(j.downloads_running(), 1);
        // arrêt pendant le second : il revient « interrompu »
        let again = Journal::load(Some(dir.clone()));
        assert_eq!(again.downloads[1].state, "interrompu");
        let _ = std::fs::remove_dir_all(dir);
    }

    #[test]
    fn page_sans_injection() {
        let mut j = Journal::default();
        j.visit("https://e.fr/", "</script><script>alert(1)</script>", 1);
        let html = page_html(Page::Historique, &serde_json::to_string(&j.visits).unwrap());
        assert_eq!(html.matches("</script>").count(), 1);
        assert!(html.contains("\\u003c/script>"));
        assert!(html.contains("default-src 'none'"));
        assert_eq!(Page::parse("telechargements"), Some(Page::Telechargements));
        assert_eq!(Page::parse("../x"), None);
    }
}

// Progression des téléchargements : octets reçus et taille totale, lus dans WebView2 (événements DownloadStarting
// puis BytesReceivedChanged de chaque téléchargement). Tauri ne donne que le début et la fin ; ceci s'y ajoute
// sans rien changer à l'enregistrement du fichier.

/// Pourcentage affiché, ou rien si la taille totale n'est pas connue.
pub fn pourcent(recu: u64, total: u64) -> Option<u64> {
    (total > 0).then(|| (recu.min(total) * 100) / total)
}

#[cfg(windows)]
pub fn installer(webview: &tauri::Webview, action: impl Fn(String, u64, u64) + Send + Sync + 'static) {
    use webview2_com::Microsoft::Web::WebView2::Win32::ICoreWebView2_4;
    use webview2_com::{BytesReceivedChangedEventHandler, DownloadStartingEventHandler};
    use windows::core::{Interface, PWSTR};

    let action = std::sync::Arc::new(action);
    let _ = webview.with_webview(move |platform| unsafe {
        let Ok(core) = platform.controller().CoreWebView2() else { return };
        let Ok(core4) = core.cast::<ICoreWebView2_4>() else { return };
        let action = action.clone();
        let starting = DownloadStartingEventHandler::create(Box::new(move |_, args| {
            let Some(args) = args else { return Ok(()) };
            let op = args.DownloadOperation()?;
            let mut uri = PWSTR::null();
            op.Uri(&mut uri)?;
            let url = webview2_com::take_pwstr(uri);
            let action = action.clone();
            let changed = BytesReceivedChangedEventHandler::create(Box::new(move |sender, _| {
                if let Some(op) = sender {
                    let (mut recu, mut total) = (0i64, 0i64);
                    op.BytesReceived(&mut recu)?;
                    op.TotalBytesToReceive(&mut total)?;
                    action(url.clone(), recu.max(0) as u64, total.max(0) as u64);
                }
                Ok(())
            }));
            let mut token = 0i64;
            op.add_BytesReceivedChanged(&changed, &mut token)?;
            Ok(())
        }));
        let mut token = 0i64;
        let _ = core4.add_DownloadStarting(&starting, &mut token);
    });
}

#[cfg(not(windows))]
pub fn installer(_webview: &tauri::Webview, _action: impl Fn(String, u64, u64) + Send + Sync + 'static) {}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pourcentage() {
        assert_eq!(pourcent(50, 200), Some(25));
        assert_eq!(pourcent(10, 0), None);
        assert_eq!(pourcent(300, 200), Some(100));
    }
}

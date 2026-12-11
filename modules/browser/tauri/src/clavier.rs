// Raccourcis du navigateur quand une page web a le focus (Ctrl+T, Ctrl+Maj+T, Ctrl+W, Ctrl+L, Ctrl+Tab, Ctrl+H,
// Ctrl+J, Ctrl+D).
//
// Ils passent par l'événement AcceleratorKeyPressed de WebView2, déclenché par le clavier lui-même avant la page :
// une page ne peut ni les simuler (aucune commande ne lui est ouverte) ni les bloquer.

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Raccourci {
    NouvelOnglet,
    RouvrirOnglet,
    FermerOnglet,
    Adresse,
    OngletSuivant,
    OngletPrecedent,
    Historique,
    Telechargements,
    Favori,
}

/// Touche (code virtuel Windows) + Ctrl/Maj → raccourci du navigateur, ou rien (la touche va à la page).
pub fn raccourci(vk: u32, ctrl: bool, shift: bool) -> Option<Raccourci> {
    if !ctrl {
        return None;
    }
    Some(match (vk, shift) {
        (0x54, false) => Raccourci::NouvelOnglet,    // T
        (0x54, true) => Raccourci::RouvrirOnglet,    // Maj+T
        (0x44, false) => Raccourci::Favori,          // D
        (0x57, false) => Raccourci::FermerOnglet,    // W
        (0x4C, false) => Raccourci::Adresse,         // L
        (0x09, false) => Raccourci::OngletSuivant,   // Tab
        (0x09, true) => Raccourci::OngletPrecedent,  // Maj+Tab
        (0x48, false) => Raccourci::Historique,      // H
        (0x4A, false) => Raccourci::Telechargements, // J
        _ => return None,
    })
}

#[cfg(windows)]
pub fn installer(webview: &tauri::Webview, action: impl Fn(Raccourci) + Send + Sync + 'static) {
    use webview2_com::AcceleratorKeyPressedEventHandler;
    use webview2_com::Microsoft::Web::WebView2::Win32::COREWEBVIEW2_KEY_EVENT_KIND_KEY_DOWN;
    use windows::Win32::UI::Input::KeyboardAndMouse::{GetKeyState, VK_CONTROL, VK_MENU, VK_SHIFT};

    let action = std::sync::Arc::new(action);
    let _ = webview.with_webview(move |platform| unsafe {
        let controller = platform.controller();
        let handler = AcceleratorKeyPressedEventHandler::create(Box::new(move |_, args| {
            let Some(args) = args else { return Ok(()) };
            let mut kind = Default::default();
            args.KeyEventKind(&mut kind)?;
            if kind != COREWEBVIEW2_KEY_EVENT_KIND_KEY_DOWN {
                return Ok(());
            }
            let mut vk = 0u32;
            args.VirtualKey(&mut vk)?;
            let down = |key: u16| GetKeyState(key as i32) < 0;
            if down(VK_MENU.0) {
                return Ok(());
            }
            if let Some(r) = raccourci(vk, down(VK_CONTROL.0), down(VK_SHIFT.0)) {
                // touche maintenue : un seul nouvel onglet, pas une rafale (sauf pour passer d'onglet en onglet)
                let mut lparam = 0i32;
                args.KeyEventLParam(&mut lparam)?;
                let repeat = lparam & (1 << 30) != 0;
                args.SetHandled(true)?;
                if !repeat || matches!(r, Raccourci::OngletSuivant | Raccourci::OngletPrecedent) {
                    action(r);
                }
            }
            Ok(())
        }));
        let mut token = 0i64;
        let _ = controller.add_AcceleratorKeyPressed(&handler, &mut token);
    });
}

#[cfg(not(windows))]
pub fn installer(_webview: &tauri::Webview, _action: impl Fn(Raccourci) + Send + Sync + 'static) {}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn touches() {
        assert_eq!(raccourci(0x54, true, false), Some(Raccourci::NouvelOnglet));
        assert_eq!(raccourci(0x09, true, true), Some(Raccourci::OngletPrecedent));
        assert_eq!(raccourci(0x54, false, false), None);
        assert_eq!(raccourci(0x43, true, false), None); // Ctrl+C reste à la page
        assert_eq!(raccourci(0x54, true, true), Some(Raccourci::RouvrirOnglet));
        assert_eq!(raccourci(0x44, true, false), Some(Raccourci::Favori));
    }
}

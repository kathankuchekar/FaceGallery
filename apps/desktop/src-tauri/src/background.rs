use std::sync::atomic::{AtomicBool, Ordering};
use tauri::{Manager, WindowEvent, menu::Menu, tray::TrayIconBuilder};

pub struct TrayMode(AtomicBool);

#[derive(Default)]
struct ReviewExit {
    saving: bool,
    quit_requested: bool,
}

type ReviewGuard = std::sync::Mutex<ReviewExit>;

fn defer_quit(app: &tauri::AppHandle) -> bool {
    let state = app.state::<ReviewGuard>();
    let mut guard = state.lock().unwrap();
    guard.quit_requested = guard.saving;
    guard.saving
}

// Only hold normal exit while the renderer hands off review decisions.
// Accepted work is also recoverable from SQLite after unexpected exit.
#[tauri::command]
pub fn review_saving(
    window: tauri::WebviewWindow,
    saving: bool,
    failed: bool,
) -> Result<(), String> {
    if window.label() != "main" {
        return Err("Unknown window".into());
    }
    let state = window.state::<ReviewGuard>();
    let mut guard = state.lock().map_err(|_| "Review state unavailable")?;
    guard.saving = saving;
    let quit = !saving && std::mem::take(&mut guard.quit_requested);
    drop(guard);
    if quit && failed {
        let _ = window.show();
        let _ = window.set_focus();
    } else if quit {
        window.app_handle().exit(0);
    }
    Ok(())
}

pub fn install(app: &tauri::App, window: tauri::WebviewWindow) -> tauri::Result<()> {
    app.manage(ReviewGuard::default());
    let menu = Menu::new(app)?;
    for (id, text) in [("open", "Open FaceGallery"), ("quit", "Quit")] {
        menu.append(&tauri::menu::MenuItem::with_id(
            app,
            id,
            text,
            true,
            None::<&str>,
        )?)?;
    }
    let mut tray = TrayIconBuilder::with_id("background")
        .tooltip("FaceGallery")
        .menu(&menu)
        .on_menu_event(|app, event| match event.id.as_ref() {
            "open" => {
                if let Some(w) = app.get_webview_window("main") {
                    let _ = w.show();
                    let _ = w.unminimize();
                    let _ = w.set_focus();
                }
            }
            "quit" if !defer_quit(app) => app.exit(0),
            _ => (),
        });
    if let Some(icon) = app.default_window_icon() {
        tray = tray.icon(icon.clone());
    }
    tray.build(app)?.set_visible(false)?;
    app.manage(TrayMode(AtomicBool::new(false)));
    let handle = app.handle().clone();
    window.on_window_event(move |event| {
        if let WindowEvent::CloseRequested { api, .. } = event {
            if handle.state::<TrayMode>().0.load(Ordering::Acquire) {
                if let Some(w) = handle.get_webview_window("main") {
                    if w.hide().is_ok() {
                        api.prevent_close();
                        return;
                    }
                }
            }
            if defer_quit(&handle) {
                api.prevent_close();
            }
        }
    });
    Ok(())
}

#[tauri::command]
pub fn tray_mode(window: tauri::WebviewWindow, enabled: bool) -> Result<(), String> {
    if window.label() != "main" {
        return Err("Unknown window".into());
    }
    window
        .app_handle()
        .tray_by_id("background")
        .ok_or("Tray unavailable")?
        .set_visible(enabled)
        .map_err(|_| "Tray unavailable")?;
    window
        .state::<TrayMode>()
        .0
        .store(enabled, Ordering::Release);
    Ok(())
}

#[tauri::command]
pub fn login(window: tauri::WebviewWindow, enabled: Option<bool>) -> Result<bool, String> {
    if window.label() != "main" {
        return Err("Unknown window".into());
    }
    #[cfg(windows)]
    {
        use winreg::{RegKey, enums::*};
        const NAME: &str = "FacePhotoManager";
        let command = format!(
            "\"{}\" --login",
            std::env::current_exe()
                .map_err(|_| "Executable unavailable")?
                .display()
        );
        if std::env::var_os("FPM_DEV_HOME").is_some() || cfg!(debug_assertions) {
            return if enabled.is_none() {
                Ok(false)
            } else {
                Err("Startup changes are disabled in test builds.".into())
            };
        }
        let run = RegKey::predef(HKEY_CURRENT_USER)
            .open_subkey_with_flags(
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                if enabled.is_some() {
                    KEY_READ | KEY_SET_VALUE
                } else {
                    KEY_READ
                },
            )
            .map_err(|_| "Cannot access Windows sign-in settings")?;
        let existing = run.get_value::<String, _>(NAME).ok();
        if let Some(on) = enabled {
            if existing.as_ref().is_some_and(|s| s != &command) {
                return Err("A different installation owns this startup entry.".into());
            }
            if on {
                run.set_value(NAME, &command)
                    .map_err(|_| "Cannot enable startup")?;
            } else if existing.is_some() {
                run.delete_value(NAME)
                    .map_err(|_| "Cannot disable startup")?;
            }
            return Ok(on);
        }
        Ok(existing == Some(command))
    }
    #[cfg(not(windows))]
    Err("Requires Windows".into())
}

mod background;
mod catalogue;
#[cfg(windows)]
mod originals;
mod service;

use service::{Health, Layout, Service};
use std::{
    io,
    path::PathBuf,
    sync::{Arc, Mutex},
};
use tauri::{Manager, WebviewWindowBuilder};

struct Backend {
    layout: Layout,
    service: Mutex<Option<Arc<Service>>>,
}

#[tauri::command]
async fn backend_health(
    window: tauri::WebviewWindow,
    state: tauri::State<'_, Arc<Backend>>,
) -> Result<Health, String> {
    if window.label() != "main" {
        return Err("Unknown window".into());
    }
    let backend = Arc::clone(state.inner());
    tauri::async_runtime::spawn_blocking(move || {
        let mut slot = backend
            .service
            .lock()
            .map_err(|_| "Service state unavailable")?;
        if slot.is_none() {
            *slot = Some(Arc::new(Service::start(&backend.layout)?));
        }
        let service = Arc::clone(slot.as_ref().unwrap());
        drop(slot);
        let result = service.health();
        let mut slot = backend
            .service
            .lock()
            .map_err(|_| "Service state unavailable")?;
        if result.is_err()
            && slot
                .as_ref()
                .is_some_and(|s| Arc::ptr_eq(s, &service) && Arc::strong_count(s) == 2)
        {
            slot.take();
        }
        result
    })
    .await
    .map_err(|_| "Service task interrupted")?
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    if std::env::args_os().any(|arg| arg == "--login") {
        std::thread::sleep(std::time::Duration::from_secs(60));
    }
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![backend_health,catalogue::catalogue_action,background::login,background::tray_mode,background::review_saving])
        .setup(|app| {
            // Disposable verification runs can isolate both the pointer and default folders.
            let test_home = std::env::var_os("FPM_DEV_HOME").map(PathBuf::from);
            let config = test_home.as_ref().map(|p| p.join("config")).unwrap_or(app.path().app_config_dir()?);
            let defaults = test_home.map(|p| p.join("storage")).unwrap_or(app.path().app_local_data_dir()?.join("Storage"));
            // Windows can map config and data into the same OS directory.
            let config = config.join("bootstrap");
            // Lock before storage setup, WebView creation and backend startup can race.
            std::fs::create_dir_all(&config)?;
            let guard = std::fs::File::options().read(true).write(true).create(true)
                .truncate(false).open(config.join("window.lock"))?;
            match guard.try_lock() {
                Ok(()) => { app.manage(guard); }
                Err(std::fs::TryLockError::WouldBlock) => {
                    #[cfg(windows)]
                    {
                        use windows_sys::Win32::UI::WindowsAndMessaging::{
                            FindWindowW, SetForegroundWindow, ShowWindow, SW_RESTORE,
                        };
                        let title: Vec<u16> = "FaceGallery\0".encode_utf16().collect();
                        unsafe {
                            let window = FindWindowW(std::ptr::null(), title.as_ptr());
                            if !window.is_null() {
                                ShowWindow(window, SW_RESTORE);
                                SetForegroundWindow(window);
                            }
                        }
                    }
                    app.handle().exit(0);
                    return Ok(());
                }
                Err(std::fs::TryLockError::Error(e)) => return Err(e.into()),
            }
            let exe = std::env::current_exe()?;
            let output = service::python("app.setup").map_err(io::Error::other)?
                .arg(exe.parent().ok_or_else(|| io::Error::other("Missing installation directory"))?)
                .arg(&config).arg(defaults).output()?;
            if !output.status.success() {return Err(io::Error::other("Storage setup failed. Check the selected drive and FaceGallery installation.").into());}
            let Some(mut layout): Option<Layout> = serde_json::from_slice(&output.stdout)? else {
                app.handle().exit(0);
                return Ok(());
            };
            layout.config = Some(config);
            if let Some(profile) = std::env::var_os("WEBVIEW2_USER_DATA_FOLDER") {
                if std::fs::canonicalize(profile).ok() != Some(std::fs::canonicalize(&layout.profile)?) {
                    return Err(io::Error::other("Unset WEBVIEW2_USER_DATA_FOLDER so the selected storage profile can be used.").into());
                }
            }
            let builder = WebviewWindowBuilder::from_config(app, &app.config().app.windows[0])?
                .data_directory(layout.profile.clone());
            app.manage(Arc::new(Backend {layout, service: Mutex::new(None)}));
            let window = builder.build()?;
            background::install(app,window)?;
            Ok(())
        })
        .build(tauri::generate_context!()).expect("failed to initialize FaceGallery")
        .run(|app, event| {
            if matches!(event, tauri::RunEvent::Exit) {
                if let Some(state) = app.try_state::<Arc<Backend>>() {
                    if let Ok(mut child) = state.service.lock() { child.take(); }
                }
            }
        });
}

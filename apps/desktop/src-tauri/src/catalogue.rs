use super::{Backend, service};
use reqwest::Method;
use serde::Deserialize;
use serde_json::{Value, json};
use std::sync::Arc;

#[derive(Deserialize)]
#[serde(tag = "kind", rename_all = "snake_case", deny_unknown_fields)]
pub enum Action {
    Sources,
    Appearance,
    SetAppearance { payload: Value },
    IndexStatus,
    IndexControl { payload: Value },
    AddSource,
    Rescan { id: u64 },
    Remove { id: u64 },
    Photos { page: u32, person: Option<u64> },
    People { page: u32, all: bool, review: bool },
    FacePreview { id: u64 },
    Manage { payload: Value },
    FindPeople,
    Minimum { value: u32 },
    Decide { id: u64, decision: Decision },
    Storage,
    StoragePick,
    StorageChange { payload: Value },
    Backup,
    Relocate,
    Thumbnail { id: u64 },
    EnableDetection,
    Faces { id: u64 },
    Embed { id: u64, run: u64 },
    Alignment { id: u64, face: u64 },
    Inspect { id: u64 },
    Detect { id: u64, force: bool },
    Original { id: u64, operation: Operation },
    CacheLocation,
    CacheLimit { mib: u32 },
    ClearCache,
}

#[derive(Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Decision {
    Same,
    Different,
    Skip,
}

#[derive(Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum Operation {
    Open,
    Copy,
    Reveal,
}

#[tauri::command]
pub async fn catalogue_action(
    window: tauri::WebviewWindow,
    state: tauri::State<'_, Arc<Backend>>,
    action: Action,
) -> Result<Value, String> {
    if window.label() != "main" {
        return Err("Unknown window".into());
    }
    let backend = Arc::clone(state.inner());
    tauri::async_runtime::spawn_blocking(move || {
        let selection = match action {
            Action::StoragePick => {
                Some(("storage", "Choose a parent folder for application storage"))
            }
            Action::AddSource => Some(("source", "Add photo source folder")),
            Action::CacheLocation => Some(("cache", "Choose a parent folder for the image cache")),
            Action::Relocate => Some((
                "relocate",
                "Choose destination for a verified catalogue copy",
            )),
            _ => None,
        };
        let mut choice = None;
        if let Some((purpose, title)) = selection {
            let output = service::python("app.picker")?
                .arg(title)
                .output()
                .map_err(|_| "Folder picker unavailable")?;
            if !output.status.success() {
                return Err("Folder selection failed".into());
            }
            let path: Option<String> =
                serde_json::from_slice(&output.stdout).map_err(|_| "Invalid selection")?;
            let Some(path) = path else {
                return Ok(Value::Null);
            };
            choice = Some(json!({"path":path,"purpose":purpose}));
        }
        let mut slot = backend
            .service
            .lock()
            .map_err(|_| "Service state unavailable")?;
        if slot.is_none() {
            *slot = Some(Arc::new(service::Service::start(&backend.layout)?));
        }
        let api = Arc::clone(slot.as_ref().unwrap());
        drop(slot);
        match action {
            Action::Appearance => api.request(Method::GET, "/appearance", None),
            Action::SetAppearance { payload } => {
                api.request(Method::PUT, "/appearance", Some(payload))
            }
            Action::IndexStatus => api.request(Method::GET, "/indexing/status", None),
            Action::IndexControl { payload } => {
                api.request(Method::POST, "/indexing/control", Some(payload))
            }
            Action::EnableDetection => api.request(Method::POST, "/detection/enable", None),
            Action::Faces { id } => api.request(Method::GET, &format!("/photos/{id}/faces"), None),
            Action::Embed { id, run } => api.request(
                Method::POST,
                &format!("/photos/{id}/runs/{run}/embeddings"),
                None,
            ),
            Action::Alignment { id, face } => api.request(
                Method::GET,
                &format!("/photos/{id}/faces/{face}/alignment"),
                None,
            ),
            Action::Inspect { id } => api.request(
                Method::GET,
                &format!("/photos/{id}/inspection-preview"),
                None,
            ),
            Action::Detect { id, force } => api.request(
                Method::POST,
                &format!("/photos/{id}/detect?force={force}"),
                None,
            ),
            Action::Thumbnail { id } => {
                api.request(Method::GET, &format!("/photos/{id}/thumbnail"), None)
            }
            Action::Original { id, operation } => {
                #[cfg(windows)]
                {
                    let original =
                        api.request(Method::GET, &format!("/photos/{id}/original"), None)?;
                    super::originals::perform(&window, original, operation)?;
                    Ok(json!({"ok":true}))
                }
                #[cfg(not(windows))]
                {
                    let _ = (id, operation);
                    Err("Original file actions require Windows".into())
                }
            }
            Action::ClearCache => api.request(Method::DELETE, "/cache", None),
            Action::CacheLimit { mib } => {
                api.request(Method::POST, "/cache/limit", Some(json!({"mib":mib})))
            }
            Action::Sources => api.request(Method::GET, "/sources", None),
            Action::Photos { page, person } => {
                let filter = person.map(|id| format!("&person={id}")).unwrap_or_default();
                api.request(
                    Method::GET,
                    &format!("/photos?page={page}&limit=50{filter}"),
                    None,
                )
            }
            Action::People { page, all, review } => api.request(
                Method::GET,
                &format!("/people?page={page}&show_all={all}&review={review}"),
                None,
            ),
            Action::FacePreview { id } => {
                api.request(Method::GET, &format!("/people/faces/{id}"), None)
            }
            Action::Manage { payload } => {
                api.request(Method::POST, "/people/manage", Some(payload))
            }
            Action::FindPeople => api.request(Method::POST, "/people/match", None),
            Action::Minimum { value } => {
                api.request(Method::POST, &format!("/people/minimum/{value}"), None)
            }
            Action::Decide { id, decision } => {
                let choice = match decision {
                    Decision::Same => "same",
                    Decision::Different => "different",
                    Decision::Skip => "skip",
                };
                api.request(Method::POST, &format!("/people/review/{id}/{choice}"), None)
            }
            Action::Rescan { id } => {
                api.request(Method::POST, &format!("/sources/{id}/rescan"), None)
            }
            Action::Remove { id } => api.request(Method::DELETE, &format!("/sources/{id}"), None),
            Action::StoragePick => {
                let path = choice.as_ref().ok_or("Select a folder")?["path"].clone();
                let ticket = api.request(Method::POST, "/selections", choice)?;
                Ok(json!({"ticket":ticket["ticket"],"path":path}))
            }
            Action::StorageChange { payload } => {
                api.request(Method::POST, "/storage/change", Some(payload))
            }
            Action::Storage => api.request(Method::GET, "/storage", None),
            Action::Backup => api.request(Method::POST, "/storage/backup", None),
            Action::AddSource | Action::Relocate | Action::CacheLocation => {
                let ticket = api.request(Method::POST, "/selections", choice)?;
                let route = if matches!(action, Action::AddSource) {
                    "/sources"
                } else if matches!(action, Action::CacheLocation) {
                    "/cache/location"
                } else {
                    "/storage/relocate"
                };
                api.request(Method::POST, route, Some(ticket))
            }
        }
    })
    .await
    .map_err(|_| "Catalogue task interrupted")?
}

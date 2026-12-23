use reqwest::blocking::Client;
use serde::{Deserialize, Serialize};
use std::{
    io::{BufRead, BufReader, Write},
    path::PathBuf,
    process::{Child, Command, Stdio},
    sync::mpsc,
    thread,
    time::Duration,
};

#[derive(Deserialize)]
pub struct Layout {
    #[serde(default)]
    pub config: Option<PathBuf>,
    pub data: PathBuf,
    pub cache: PathBuf,
    pub profile: PathBuf,
    pub scratch: PathBuf,
}

#[cfg(feature = "packaged")]
pub fn python(module: &str) -> Result<Command, String> {
    let exe = std::env::current_exe().map_err(|_| "Installation unavailable")?;
    let base = exe
        .parent()
        .ok_or("Missing installation directory")?
        .join("Backend");
    let program = base.join("FaceGallery-Backend.exe");
    if !program.is_file() {
        return Err("Backend missing. Repair the FaceGallery installation.".into());
    }
    let mut cmd = Command::new(program);
    cmd.arg(module).current_dir(base);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x08000000);
    }
    Ok(cmd)
}

#[cfg(not(feature = "packaged"))]
pub fn python(module: &str) -> Result<Command, String> {
    let backend = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../backend");
    let interpreter = backend.join(if cfg!(windows) {
        ".venv/Scripts/python.exe"
    } else {
        ".venv/bin/python"
    });
    if !interpreter.is_file() {
        return Err("Create the backend virtual environment first".into());
    }
    let mut cmd = Command::new(interpreter);
    cmd.current_dir(backend)
        .args(["-E", "-s", "-B", "-m", module]);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x08000000);
    }
    Ok(cmd)
}

#[derive(Deserialize, Serialize)]
pub struct Health {
    pub status: String,
    pub version: String,
}

pub struct Service {
    child: Child,
    port: u16,
    token: String,
    client: Client,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn desktop_supervises_an_authenticated_backend() {
        let base = std::env::temp_dir().join(uuid::Uuid::new_v4().to_string());
        std::fs::create_dir(&base).unwrap();
        let layout = Layout {
            config: None,
            data: base.clone(),
            cache: base.clone(),
            scratch: base.clone(),
            profile: base.clone(),
        };
        let service = Service::start(&layout).expect("backend startup");
        assert_eq!(
            service.health().expect("authenticated health").status,
            "ready"
        );
        let port = service.port;
        drop(service);
        assert!(std::net::TcpStream::connect(("127.0.0.1", port)).is_err());
        std::fs::remove_dir(&base).unwrap();
    }

    #[test]
    fn one_photo_from_two_sources_across_the_native_bridge() {
        use reqwest::Method;
        use serde_json::json;

        let base = std::env::temp_dir().join(uuid::Uuid::new_v4().to_string());
        let config = base.join("config");
        let layout = Layout {
            config: Some(config.clone()),
            data: base.join("Data"),
            cache: base.join("ImageCache"),
            scratch: base.join("Scratch"),
            profile: base.join("WebView2"),
        };
        let root = base.join("photos");
        let nested = root.join("nested");
        for dir in [
            &config,
            &layout.data,
            &layout.cache,
            &layout.scratch,
            &layout.profile,
            &nested,
        ] {
            std::fs::create_dir_all(dir).unwrap();
        }
        std::fs::write(
            config.join("bootstrap.json"),
            json!({"version":1,"id":"test","data": layout.data}).to_string(),
        )
        .unwrap();
        std::fs::write(
            layout.data.join("settings.json"),
            json!({"version":1,"id":"test","cache": layout.cache}).to_string(),
        )
        .unwrap();
        let file = nested.join("example.png");
        let original = include_bytes!("../icons/32x32.png");
        std::fs::write(&file, original).unwrap();
        let service = Service::start(&layout).unwrap();
        for folder in [&root, &nested] {
            let ticket = service
                .request(
                    Method::POST,
                    "/selections",
                    Some(json!({"path":folder,"purpose":"source"})),
                )
                .unwrap();
            service
                .request(Method::POST, "/sources", Some(ticket))
                .unwrap();
        }
        let deadline = std::time::Instant::now() + Duration::from_secs(10);
        loop {
            let sources = service.request(Method::GET, "/sources", None).unwrap();
            if sources
                .as_array()
                .unwrap()
                .iter()
                .all(|s| s["scan_status"] == "complete")
            {
                break;
            }
            assert!(
                std::time::Instant::now() < deadline,
                "Scan failed to complete"
            );
            thread::sleep(Duration::from_millis(50));
        }
        let photos = service.request(Method::GET, "/photos", None).unwrap();
        assert_eq!(photos["total"], 1);
        assert_eq!(photos["items"][0]["width"], 32);
        assert_eq!(std::fs::read(&file).unwrap().as_slice(), original);
        drop(service);
        std::fs::remove_dir_all(base).unwrap();
    }
}

impl Drop for Service {
    fn drop(&mut self) {
        self.child.stdin.take();
        for _ in 0..80 {
            if matches!(self.child.try_wait(), Ok(Some(_))) {
                return;
            }
            thread::sleep(Duration::from_millis(50));
        }
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

impl Service {
    pub fn start(layout: &Layout) -> Result<Self, String> {
        let client = Client::builder()
            .no_proxy()
            .redirect(reqwest::redirect::Policy::none())
            .timeout(Duration::from_secs(2))
            .build()
            .map_err(|_| "Cannot initialize local client")?;
        let token = uuid::Uuid::new_v4().simple().to_string();
        let mut command = python("app.service")?;
        if let Some(config) = &layout.config {
            command.env("FPM_CONFIG_DIR", config).env(
                "FPM_INSTALL_DIR",
                std::env::current_exe()
                    .map_err(|_| "Missing installation directory")?
                    .parent()
                    .unwrap(),
            );
        }
        let child = command
            .env("OPENBLAS_NUM_THREADS", "1")
            .env("TEMP", &layout.scratch)
            .env("TMP", &layout.scratch)
            .env("TMPDIR", &layout.scratch)
            .env("FPM_DATA_DIR", &layout.data)
            .env("FPM_CACHE_DIR", &layout.cache)
            .env("FPM_LOG_DIR", layout.data.join("logs"))
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null())
            .spawn()
            .map_err(|_| "Could not launch the local service")?;
        let mut service = Self {
            child,
            port: 0,
            token,
            client,
        };
        writeln!(
            service.child.stdin.as_mut().unwrap(),
            "{}",
            serde_json::json!({"token":service.token})
        )
        .map_err(|_| "Could not initialize the local session")?;
        let output = service.child.stdout.take().unwrap();
        let (tx, rx) = mpsc::channel();
        thread::spawn(move || {
            let mut line = String::new();
            let _ = BufReader::new(output).read_line(&mut line);
            let _ = tx.send(line.trim().parse::<u16>());
        });
        service.port = rx
            .recv_timeout(Duration::from_secs(40))
            .map_err(|_| "Service startup timed out")?
            .map_err(|_| "Service failed to start. Check backend dependencies.")?;
        Ok(service)
    }

    pub fn health(&self) -> Result<Health, String> {
        self.client
            .get(format!("http://127.0.0.1:{}/health", self.port))
            .bearer_auth(&self.token)
            .send()
            .and_then(|r| r.error_for_status())
            .and_then(|r| r.json::<Health>())
            .map_err(|_| "Local service is unavailable. Retry to reconnect.".into())
    }

    pub fn request(
        &self,
        method: reqwest::Method,
        route: &str,
        body: Option<serde_json::Value>,
    ) -> Result<serde_json::Value, String> {
        let mut req = self
            .client
            .request(
                method.clone(),
                format!("http://127.0.0.1:{}{}", self.port, route),
            )
            .bearer_auth(&self.token)
            .timeout(Duration::from_secs(if method == reqwest::Method::GET {
                60
            } else {
                3600
            }));
        if let Some(payload) = body {
            req = req.json(&payload);
        }
        let response = req.send().map_err(|_| "Service connection failed")?;
        let success = response.status().is_success();
        let value: serde_json::Value =
            response.json().map_err(|_| "Unreadable service response")?;
        if !success {
            return Err(value["detail"]
                .as_str()
                .unwrap_or("Catalogue operation failed")
                .to_owned());
        }
        Ok(value)
    }
}

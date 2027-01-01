//! Vesper — janela nativa (Tauri 2) no fluxo do ArrumAI.
//!
//! O binário é o `AppRun` do AppImage. Ao iniciar ele:
//! 1. localiza o backend local: `server/vesper-studio` ao lado do executável
//!    (AppImage) ou `packaging/launcher.py` no checkout de desenvolvimento;
//! 2. executa `--serve` e lê a URL local impressa (`http://127.0.0.1:<porta>`);
//! 3. abre a janela nativa apontando para essa URL — sem navegador externo;
//! 4. ao fechar, encerra o servidor com `--stop`.
//!
//! O frontend React/TypeScript é servido pelo backend em `/static/`; a Fase 2
//! da conversão porta as rotas `/api/*` para comandos Tauri em Rust.

use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::mpsc;
use std::time::Duration;

use tauri::{Manager, RunEvent, WebviewUrl, WebviewWindowBuilder};

enum Backend {
    Sidecar(PathBuf),
    PythonLauncher(PathBuf),
}

struct BackendHandle {
    kind: Backend,
}

impl BackendHandle {
    fn command(&self) -> Command {
        match &self.kind {
            Backend::Sidecar(path) => Command::new(path),
            Backend::PythonLauncher(script) => {
                let mut command = Command::new("python3");
                command.arg(script);
                command
            }
        }
    }

    fn stop(&self) {
        let mut command = self.command();
        command
            .arg("--stop")
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null());
        let _ = command.status();
    }
}

fn find_backend() -> Result<BackendHandle, String> {
    if let Ok(path) = std::env::var("VESPER_SERVER_BIN") {
        let path = PathBuf::from(path);
        if path.is_file() {
            return Ok(BackendHandle {
                kind: Backend::Sidecar(path),
            });
        }
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            let candidate = dir.join("server").join("vesper-studio");
            if candidate.is_file() {
                return Ok(BackendHandle {
                    kind: Backend::Sidecar(candidate),
                });
            }
        }
    }
    // Desenvolvimento: sobe pelo launcher Python (a partir do diretório atual
    // ou subindo a partir do executável em src-tauri/target/release).
    let mut roots: Vec<PathBuf> = Vec::new();
    if let Ok(cwd) = std::env::current_dir() {
        roots.push(cwd);
    }
    if let Ok(exe) = std::env::current_exe() {
        let mut cursor: Option<&Path> = exe.parent();
        while let Some(dir) = cursor {
            roots.push(dir.to_path_buf());
            cursor = dir.parent();
        }
    }
    for root in roots {
        let script = root.join("packaging").join("launcher.py");
        if script.is_file() {
            return Ok(BackendHandle {
                kind: Backend::PythonLauncher(script),
            });
        }
    }
    Err(
        "Backend do Vesper não encontrado (server/vesper-studio ao lado do executável ou packaging/launcher.py no checkout)."
            .to_string(),
    )
}

fn start_backend(handle: &BackendHandle) -> Result<String, String> {
    let mut command = handle.command();
    command
        .arg("--serve")
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::inherit());
    let mut child = command
        .spawn()
        .map_err(|err| format!("Falha ao iniciar o backend do Vesper: {err}"))?;
    let stdout = child
        .stdout
        .take()
        .ok_or_else(|| "O backend não expôs a saída padrão.".to_string())?;
    let (sender, receiver) = mpsc::channel::<String>();
    std::thread::spawn(move || {
        let reader = BufReader::new(stdout);
        for line in reader.lines().map_while(Result::ok) {
            let line = line.trim().to_string();
            if line.starts_with("http://127.0.0.1:") || line.starts_with("http://localhost:") {
                let _ = sender.send(line);
                break;
            }
        }
    });
    let url = receiver
        .recv_timeout(Duration::from_secs(45))
        .map_err(|_| "O backend do Vesper não respondeu em 45 s.".to_string())?;
    let _ = child.wait();
    Ok(url)
}

fn main() {
    // Os temas autorais do Vesper são GTK 4/libadwaita: sem isto, o chrome
    // GTK 3 da janela (barra de título e botões de cima) cai no Adwaita claro
    // enquanto o aplicativo é escuro. Adwaita:dark mantém a moldura coerente.
    std::env::set_var("GTK_THEME", "Adwaita:dark");

    let backend = match find_backend() {
        Ok(handle) => handle,
        Err(message) => {
            eprintln!("Vesper: {message}");
            std::process::exit(1);
        }
    };
    let app = tauri::Builder::default()
        // Register before --serve: only the primary instance owns the sidecar.
        .plugin(tauri_plugin_single_instance::init(|app, _, _| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.show();
                let _ = window.unminimize();
                let _ = window.set_focus();
            }
        }))
        .manage(backend)
        .setup(move |app| {
            let handle = app.state::<BackendHandle>();
            let url = start_backend(&handle).map_err(std::io::Error::other)?;
            let target = url.parse()?;
            let window = WebviewWindowBuilder::new(app, "main", WebviewUrl::External(target))
                .title(format!("Vesper {}", env!("CARGO_PKG_VERSION")))
                .inner_size(1280.0, 860.0)
                .min_inner_size(980.0, 640.0)
                .build()?;
            let _ = window.set_focus();
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("erro ao iniciar a janela do Vesper");

    app.run(move |app_handle, event| {
        if let RunEvent::Exit = event {
            app_handle.state::<BackendHandle>().stop();
        }
    });
}

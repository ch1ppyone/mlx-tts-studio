// Adapted from murrka's supervised sidecar. Audio streams over loopback,
// leaving the control pipes for readiness and parent lifetime only.
use std::{
    io::{self, BufRead, BufReader},
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::{mpsc, Mutex},
    thread,
    time::{Duration, Instant},
};

pub struct Bridge(Mutex<Option<Child>>);

fn project_root(executable: &Path) -> io::Result<PathBuf> {
    // Both the release kit and local builds keep the bundle in dist/.
    let root = executable
        .ancestors()
        .nth(5)
        .ok_or_else(|| io::Error::new(io::ErrorKind::NotFound, "Missing MLX Studio folder"))?;
    if !executable.ends_with("dist/MLX Studio.app/Contents/MacOS/mlx-tts-studio")
        || !root.join("app/desktop.py").is_file()
        || !root.join(".venv/bin/python").is_file()
    {
        return Err(io::Error::new(
            io::ErrorKind::NotFound,
            "Keep MLX Studio.app in dist/ and run bash install.sh in the project folder.",
        ));
    }
    Ok(root.to_owned())
}

impl Bridge {
    pub fn spawn() -> io::Result<Self> {
        let root = project_root(&std::env::current_exe()?)?;
        let mut child = Command::new(root.join(".venv/bin/python"))
            .arg(root.join("app/desktop.py"))
            .current_dir(&root)
            .env(
                "PATH",
                format!(
                    "/opt/homebrew/bin:/usr/local/bin:{}",
                    std::env::var("PATH").unwrap_or_default()
                ),
            )
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()?;
        let output = child.stdout.take().unwrap();
        let bridge = Self(Mutex::new(Some(child)));
        let (ready, signal) = mpsc::channel();
        thread::spawn(move || {
            for line in BufReader::new(output).lines().map_while(Result::ok) {
                if line == "studio-ready" {
                    let _ = ready.send(());
                }
            }
        });
        signal.recv_timeout(Duration::from_secs(30)).map_err(|_| {
            io::Error::other("Не удалось запустить MLX Studio. Проверьте .venv и порт 17860.")
        })?;
        Ok(bridge)
    }

    pub fn stop(&self) {
        let Some(mut child) = self.0.lock().unwrap().take() else {
            return;
        };
        drop(child.stdin.take());
        let deadline = Instant::now() + Duration::from_secs(10);
        while Instant::now() < deadline {
            match child.try_wait() {
                Ok(Some(_)) => return,
                Ok(None) => thread::sleep(Duration::from_millis(25)),
                Err(_) => break,
            }
        }
        let _ = child.kill();
        let _ = child.wait();
    }
}

impl Drop for Bridge {
    fn drop(&mut self) {
        self.stop();
    }
}

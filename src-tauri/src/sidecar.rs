// Adapted from murrka's supervised sidecar. Audio streams over loopback,
// leaving the control pipes for readiness and parent lifetime only.
use std::{
    io::{self, BufRead, BufReader},
    path::Path,
    process::{Child, Command, Stdio},
    sync::{mpsc, Mutex},
    thread,
    time::{Duration, Instant},
};

pub struct Bridge(Mutex<Option<Child>>);

fn worker(executable: &Path) -> io::Result<Command> {
    let missing = || io::Error::new(io::ErrorKind::NotFound, "Missing MLX Studio runtime");
    let contents = executable.ancestors().nth(2).ok_or_else(missing)?;
    let bundle = contents.join("Resources/Studio");
    let (root, python) = if bundle.is_dir() {
        let python = bundle.join("runtime/bin/python3.11");
        (bundle, python)
    } else {
        // Development builds live under dist/ in the project checkout.
        let root = executable.ancestors().nth(5).ok_or_else(missing)?;
        if !executable.ends_with("dist/MLX Studio.app/Contents/MacOS/mlx-tts-studio") {
            return Err(missing());
        }
        (root.to_owned(), root.join(".venv/bin/python"))
    };
    if !root.join("app/desktop.py").is_file() || !python.is_file() {
        return Err(missing());
    }
    let mut command = Command::new(python);
    command
        .args(["-E", "-s", "-B"])
        .arg(root.join("app/desktop.py"))
        .current_dir(root);
    Ok(command)
}

impl Bridge {
    pub fn spawn() -> io::Result<Self> {
        let mut child = worker(&std::env::current_exe()?)?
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
        signal.recv_timeout(Duration::from_secs(90)).map_err(|_| {
            io::Error::other("Не удалось запустить MLX Studio. Проверьте установку и порт 17860.")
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

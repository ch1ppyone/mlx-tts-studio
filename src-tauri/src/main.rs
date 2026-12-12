mod sidecar;

use tauri::{
    webview::NewWindowResponse, Manager, RunEvent, WebviewUrl, WebviewWindowBuilder, WindowEvent,
};

fn main() {
    tauri::Builder::default()
        .setup(|app| {
            let bridge = sidecar::Bridge::spawn()?;
            let mut config = app.config().app.windows[0].clone();
            let url = tauri::Url::parse("http://127.0.0.1:17860/")?;
            let origin = url.origin();
            config.url = WebviewUrl::External(url);
            WebviewWindowBuilder::from_config(app, &config)?
                .disable_drag_drop_handler()
                .on_navigation(move |url| url.origin() == origin)
                .on_new_window(|url, _| {
                    if url.scheme() == "https" && url.host_str() == Some("huggingface.co") {
                        let _ = std::process::Command::new("/usr/bin/open")
                            .arg(url.as_str())
                            .status();
                    }
                    NewWindowResponse::Deny
                })
                .build()?;
            app.manage(bridge);
            Ok(())
        })
        .on_window_event(|window, event| {
            if matches!(event, WindowEvent::Destroyed) {
                window.app_handle().exit(0);
            }
        })
        .build(tauri::generate_context!())
        .expect("Не удалось открыть MLX Studio")
        .run(|app, event| {
            if matches!(event, RunEvent::Exit) {
                app.state::<sidecar::Bridge>().stop();
            }
        });
}

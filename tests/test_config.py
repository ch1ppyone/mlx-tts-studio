import os
from pathlib import Path
import subprocess
import sys


def test_dotenv_is_loaded_relative_to_app_and_environment_wins(tmp_path):
    app_dir = tmp_path / "app"
    app_dir.mkdir()
    target = app_dir / "config.py"
    target.write_text((Path(__file__).parents[1] / "app" / "config.py").read_text())
    (tmp_path / ".env").write_text(
        'MLX_TTS_PORT=9001\nMLX_TTS_PREVIEW_TEXT="Hello from .env"\n'
    )
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("MLX_TTS_")
    }
    environment["MLX_TTS_PORT"] = "9002"
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            'import runpy, sys; c = runpy.run_path(sys.argv[1]); print(c["HOST"], c["PORT"], c["PREVIEW_TEXT"])',
            str(target),
        ],
        cwd="/",
        env=environment,
        text=True,
        capture_output=True,
        check=True,
    )
    assert result.stdout.strip() == "127.0.0.1 9002 Hello from .env"

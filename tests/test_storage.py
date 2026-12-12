from storage import AudioLibrary


def test_saved_audio_survives_restart_and_deletes(tmp_path):
    first = AudioLibrary(tmp_path)
    audio_id = first.save(
        b"RIFFtest",
        {"engine": "kokoro", "model": "one", "text": "Hello"},
        {"duration": "1"},
    )
    restarted = AudioLibrary(tmp_path)
    assert restarted.path(audio_id).read_bytes() == b"RIFFtest"
    assert restarted.history()[0]["settings"]["text"] == "Hello"
    assert restarted.history(engine="qwen3") == []
    assert restarted.history(model="other") == []
    restarted.delete(audio_id)
    assert restarted.path(audio_id) is None
    assert restarted.history() == []


def test_paths_cannot_escape_library(tmp_path):
    library = AudioLibrary(tmp_path)
    assert library.path("../outside") is None
    assert library.path("a" * 32 + "/../../outside") is None

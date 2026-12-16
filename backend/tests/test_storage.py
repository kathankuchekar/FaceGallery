import json
from dataclasses import replace

import pytest

from app import storage
from app import setup
from unittest.mock import Mock


def test_setup_restores_distinct_roots_and_identity(tmp_path):
    layout = storage.Layout.proposed(tmp_path / "chosen", tmp_path / "images")
    config, install = tmp_path / "config", tmp_path / "install"
    assert storage.initialize(layout, install, config) == layout
    assert storage.restore(install, config) == layout
    assert (layout.data / "logs").is_dir() and (layout.data / "backups").is_dir()
    before = (config / "bootstrap.json").read_bytes()
    layout.data.rename(tmp_path / "disconnected")
    with pytest.raises(FileNotFoundError):
        storage.restore(install, config)
    assert (config / "bootstrap.json").read_bytes() == before
    assert not layout.data.exists()
    layout.data.mkdir()
    (layout.data / "settings.json").write_text(json.dumps({"version": 1, "id": "other"}))
    with pytest.raises(ValueError, match="verified"):
        storage.restore(install, config)


def test_rejects_overlapping_or_occupied_directories(tmp_path):
    layout = storage.Layout.proposed(tmp_path, tmp_path)
    install, config = tmp_path / "install", tmp_path / "config"
    with pytest.raises(ValueError, match="separate"):
        storage.initialize(replace(layout, cache=layout.data / "images"), install, config)
    layout.cache.mkdir()
    keep = layout.cache / "existing"
    keep.write_bytes(b"keep")
    with pytest.raises(ValueError, match="empty"):
        storage.initialize(layout, install, config)
    assert keep.read_bytes() == b"keep"
    assert not (config / "bootstrap.json").exists()


def test_low_space_preserves_bootstrap(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "free_bytes", lambda _: 0)
    with pytest.raises(ValueError, match="space"):
        storage.initialize(storage.Layout.proposed(tmp_path, tmp_path), tmp_path/"app", tmp_path/"config")
    assert not (tmp_path/"config/bootstrap.json").exists()


def test_failed_bootstrap_write_can_retry(tmp_path, monkeypatch):
    layout = storage.Layout.proposed(tmp_path, tmp_path)
    install, config = tmp_path / "install", tmp_path / "config"
    write = storage.write_json

    def fail_pointer(path, value):
        if path.name == "bootstrap.json":
            raise OSError("disk full")
        write(path, value)

    with monkeypatch.context() as patch:
        patch.setattr(storage, "write_json", fail_pointer)
        with pytest.raises(OSError, match="disk full"):
            storage.initialize(layout, install, config)
    assert storage.initialize(layout, install, config) == layout


def test_recovery_retries_same_pointer_or_cancels(tmp_path, monkeypatch):
    layout = storage.Layout.proposed(tmp_path, tmp_path)
    install, config = tmp_path / "install", tmp_path / "config"
    storage.initialize(layout, install, config)
    original = (config / "bootstrap.json").read_bytes()
    offline = tmp_path / "unmounted"
    layout.data.rename(offline)
    monkeypatch.setattr(setup.tk, "Tk", Mock)
    monkeypatch.setattr(setup.messagebox, "askretrycancel", lambda *a, **k: False)
    assert setup.choose(install, config, tmp_path) is None
    assert not layout.data.exists()

    def reconnect(*args, **kwargs):
        offline.rename(layout.data)
        return True

    monkeypatch.setattr(setup.messagebox, "askretrycancel", reconnect)
    assert setup.choose(install, config, tmp_path) == layout
    assert (config / "bootstrap.json").read_bytes() == original


def test_first_run_cancel_creates_no_files(tmp_path, monkeypatch):
    root = Mock()
    commands = {}

    def button(parent, *, text, command):
        commands[text] = command
        return Mock()

    monkeypatch.setattr(setup.tk, "Tk", lambda: root)
    monkeypatch.setattr(setup.tk, "StringVar", Mock)
    monkeypatch.setattr(setup.ttk, "Frame", Mock())
    monkeypatch.setattr(setup.ttk, "Label", Mock())
    monkeypatch.setattr(setup.ttk, "Button", button)
    root.mainloop.side_effect = lambda: commands["Cancel"]()
    assert setup.choose(tmp_path/"install", tmp_path/"config", tmp_path/"default") is None
    root.quit.assert_called_once()
    root.destroy.assert_called_once()
    assert list(tmp_path.iterdir()) == []

"""The desktop launcher (app/desktop.py), run as the Windows app runs it but without a window
(--server-only): per-user folders, demo corpus copied once, local-only server with corpus
management, Quit, single instance."""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from corpus_factory import random_docs, write_index

ROOT = Path(__file__).resolve().parent.parent


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


H_JSON = {"X-Corpus-App": "1", "Content-Type": "application/json"}


def get(url, headers=None, data=None, method=None):
    req = urllib.request.Request(url, data=data, headers=headers or {},
                                 method=method or ("POST" if data is not None else "GET"))
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def start(cfg, port, *extra):
    p = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "app.desktop", "--server-only", "--config", str(cfg),
                          "--port", str(port), *extra], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8")
    t = time.time()
    while time.time() - t < 60:
        try:
            st = get(f"http://127.0.0.1:{port}/api/manage")
            if Path(st["config_dir"]) == cfg:    # this app, not another one still on the port
                return p, st
            time.sleep(0.2)
        except OSError:
            if p.poll() is not None:
                raise AssertionError(p.stdout.read())
            time.sleep(0.2)
    p.kill()
    raise AssertionError("server did not start")


def test_copy_demo_once(tmp_path, monkeypatch):
    from app import desktop
    demo = tmp_path / "demo"
    write_index(demo / "corpora" / "demo-corpus", random_docs(), "Demo")
    monkeypatch.setattr(desktop, "DEMO", demo)
    cfg, data = tmp_path / "cfg", tmp_path / "data"
    assert desktop.copy_demo(cfg, data) == ["demo-corpus"]
    assert (data / "corpora" / "demo-corpus" / "index" / "meta.json").exists()
    import shutil
    shutil.rmtree(data / "corpora" / "demo-corpus")       # the user deleted it: it does not come back
    assert desktop.copy_demo(cfg, data) == [] and not (data / "corpora" / "demo-corpus").exists()
    assert json.loads((cfg / "settings.json").read_text(encoding="utf-8"))["demo_copied"] is True


def test_server_only_quit_and_single_instance(tmp_path):
    cfg = tmp_path / "cfg"
    port = free_port()
    p, st = start(cfg, port)
    try:
        assert st["desktop"] and st["enabled"]
        assert Path(st["data_dir"]) == (cfg / "data").resolve() and Path(st["config_dir"]) == cfg
        assert get(f"http://127.0.0.1:{port}/api/corpora")["corpora"] == []
        # a second start finds the running app and exits at once
        r = subprocess.run([sys.executable, "-m", "app.desktop", "--server-only", "--config", str(cfg),
                            "--port", str(port)], cwd=ROOT, capture_output=True, text=True, timeout=60)
        assert r.returncode == 0
        # Quit needs the app's header
        with pytest.raises(urllib.error.HTTPError) as e:
            get(f"http://127.0.0.1:{port}/api/manage/quit", data=b"")
        assert e.value.code == 403
        assert get(f"http://127.0.0.1:{port}/api/manage/quit", {"X-Corpus-App": "1"}, b"") == {"quitting": True}
        assert p.wait(30) == 0
    finally:
        if p.poll() is None:
            p.kill()
    logtext = (cfg / "logs" / "app.log").read_text(encoding="utf-8")
    assert "serving http://127.0.0.1:" in logtext and "stopped" in logtext


def test_data_folder_from_settings(tmp_path):
    cfg, data = tmp_path / "cfg", tmp_path / "my data"
    write_index(data / "corpora" / "rand", random_docs(), "Random corpus")
    cfg.mkdir()
    (cfg / "settings.json").write_text(json.dumps({"data_dir": str(data)}), encoding="utf-8")
    port = free_port()
    p, st = start(cfg, port)
    try:
        assert Path(st["data_dir"]) == data.resolve()
        assert [c["id"] for c in get(f"http://127.0.0.1:{port}/api/corpora")["corpora"]] == ["rand"]
    finally:
        try:
            get(f"http://127.0.0.1:{port}/api/manage/quit", {"X-Corpus-App": "1"}, b"")
            p.wait(30)
        finally:
            if p.poll() is None:
                p.kill()
            out = p.stdout.read()
    assert p.returncode == 0, out


def test_changed_data_folder_then_restart(tmp_path):
    """The user's sequence: change the data folder on the Corpora page, quit, move the old data
    folder *into* the new one, start again. The setting is used and the corpus, one level too deep,
    is reported and can be moved into place."""
    cfg, new = tmp_path / "cfg", tmp_path / "new folder"
    write_index(cfg / "data" / "corpora" / "rand", random_docs(n_docs=6), "Random corpus")
    port = free_port()
    p, st = start(cfg, port)
    try:
        assert Path(st["data_dir"]) == (cfg / "data").resolve() and st["misplaced"] == []
        st = get(f"http://127.0.0.1:{port}/api/manage/settings", H_JSON, json.dumps({"data_dir": str(new)}).encode(), "PUT")
        assert st["settings"]["data_dir"] == str(new)
        get(f"http://127.0.0.1:{port}/api/manage/quit", {"X-Corpus-App": "1"}, b"")
        assert p.wait(30) == 0
    finally:
        if p.poll() is None:
            p.kill()
    os.replace(cfg / "data", new / "data")              # the whole folder, not its contents
    port = free_port()
    p, st = start(cfg, port)
    try:
        assert Path(st["data_dir"]) == new.resolve()
        assert get(f"http://127.0.0.1:{port}/api/corpora")["corpora"] == []
        (it,) = st["misplaced"]
        assert Path(it["path"]) == (new / "data" / "corpora" / "rand").resolve()
        assert Path(it["target"]) == (new / "corpora" / "rand").resolve()
        r = get(f"http://127.0.0.1:{port}/api/manage/relocate", H_JSON, b"{}")
        assert r["moved"] == ["Random corpus"] and r["misplaced"] == []
        assert [c["id"] for c in get(f"http://127.0.0.1:{port}/api/corpora")["corpora"]] == ["rand"]
    finally:
        try:
            get(f"http://127.0.0.1:{port}/api/manage/quit", {"X-Corpus-App": "1"}, b"")
            p.wait(30)
        finally:
            if p.poll() is None:
                p.kill()

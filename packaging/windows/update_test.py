#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""
End-to-end test, on Windows, of updating the installed app from the app (app/updater.py).
Uses only the standard library.

    python update_test.py --app "%LOCALAPPDATA%\\Programs\\Lexidion Lab" --installer build\\windows\\Lexidion-Setup-<v>.exe

A fake GitHub on this computer publishes a release v99.0.0 whose installer is the one just built
(with its SHA-256 digest, as GitHub gives it). The installed app is started as the Start-menu
shortcut starts it, but without a window (--server-only) and with its own configuration folder;
then, through the same requests as the Updates box of the Settings page:
  - the check finds v99.0.0 and says that this app can install it;
  - the installer is downloaded and verified;
  - Install and restart starts the installer and stops the app;
  - the installer succeeds (its log), replaces the program files (a file planted in the program
    folder is gone), keeps the user's data and settings, and starts the app again, which is then
    closed with Quit.
Exit code 0 if everything worked.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

H = {"X-Corpus-App": "1", "Content-Type": "application/json"}
VERSION = "99.0.0"
DEFAULT_PORT = 38765          # app/desktop.py: the relaunched app uses the default configuration


def req(url, data=None, method=None, timeout=30):
    r = urllib.request.Request(url, data=None if data is None else json.dumps(data).encode(), headers=H,
                               method=method or ("POST" if data is not None else "GET"))
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def fake_github(installer: Path):
    data = installer.read_bytes()
    name = f"Lexidion-Setup-{VERSION}.exe"
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    release = json.dumps({
        "tag_name": f"v{VERSION}", "name": f"Lexidion Lab {VERSION}", "draft": False, "prerelease": False,
        "html_url": f"{base}/release", "published_at": "2026-12-20T10:00:00Z", "body": "Test release.",
        "assets": [{"name": name, "size": len(data), "state": "uploaded",
                    "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
                    "browser_download_url": f"{base}/download/{name}"}]}).encode()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            body = release if self.path == "/latest" else data if self.path == f"/download/{name}" else None
            if body is None:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"{base}/latest"


def wait(what, fn, timeout):
    t = time.time()
    while time.time() - t < timeout:
        try:
            v = fn()
            if v:
                return v
        except (OSError, ValueError):
            pass
        time.sleep(0.5)
    raise AssertionError(f"timed out: {what}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--app", type=Path, required=True, help="installation folder")
    p.add_argument("--installer", type=Path, required=True, help="the installer to offer as the update")
    a = p.parse_args()
    app = a.app.resolve()
    work = Path(tempfile.mkdtemp(prefix="cw-update-"))
    cfg = work / "config"
    srv, api = fake_github(a.installer)
    port = free_port()
    stale = app / "app" / "stale-file-from-an-old-version.txt"
    stale.write_text("must be removed by the update", encoding="utf-8")

    env = {**os.environ, "CORPUS_UPDATE_API": api}
    # pythonw.exe, as the Start-menu shortcut: no console (a console app would get the Ctrl+C that
    # Restart Manager sends to close console programs, and so would this script, sharing its console)
    proc = subprocess.Popen([str(app / "python" / "pythonw.exe"), "-E", "-s", "-X", "utf8", str(app / "Lexidion.pyw"),
                             "--server-only", "--config", str(cfg), "--port", str(port)], cwd=app, env=env)
    base = f"http://127.0.0.1:{port}"
    try:
        st = wait("app start", lambda: req(f"{base}/api/manage"), 90)
        old_version = st["version"]
        print(f"app {old_version} on {base}, data {st['data_dir']}")
        marker = Path(st["data_dir"]) / "lexicons" / "keep-me.txt"
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("user data", encoding="utf-8")
        req(f"{base}/api/manage/settings", {"n_process": 3}, "PUT")

        st = req(f"{base}/api/update?force=1")
        print("check:", json.dumps({k: st[k] for k in ("current", "can_install", "error")}), st["release"]["latest"])
        assert st["error"] is None and st["can_install"], st
        assert st["release"]["newer"] and st["release"]["latest"] == VERSION and st["release"]["asset"], st

        req(f"{base}/api/update/download", {})
        st = wait("download", lambda: (s := req(f"{base}/api/update"))["download"]["state"] != "downloading" and s, 300)
        assert st["download"]["state"] == "ready", st["download"]
        print(f"downloaded {st['download']['done']:,} bytes, verified")

        st = req(f"{base}/api/update/install", {})
        assert st["installing"], st
        code = proc.wait(60)
        print(f"app stopped (exit code {code})")
        assert code == 0, code

        log = cfg / "logs" / "update-install.log"
        text = wait("installer log", lambda: "Log closed." in (t := log.read_text(encoding="utf-8", errors="replace")) and t, 600)
        print("\n".join(text.splitlines()[-15:]))
        assert "Installation process succeeded." in text, "installer failed"
        assert not stale.exists(), "program files not replaced"
        assert (app / "Lexidion.pyw").exists() and (app / "python" / "pythonw.exe").exists()
        assert marker.read_text(encoding="utf-8") == "user data", "user data lost"
        assert json.loads((cfg / "settings.json").read_text(encoding="utf-8"))["n_process"] == 3, "settings lost"

        # /RELAUNCH=1: the installer started the app again (default configuration, default port)
        relaunched = f"http://127.0.0.1:{DEFAULT_PORT}"
        st = wait("relaunched app", lambda: (s := req(f"{relaunched}/api/manage", timeout=5)).get("desktop") and s, 180)
        print(f"relaunched: {st['version']} ({st['config_dir']})")
        # the window sets the app's shutdown function a moment after the server answers (app/desktop.py):
        # until then Quit is refused (403), so retry it
        wait("relaunched app to accept Quit", lambda: req(f"{relaunched}/api/manage/quit", {}, timeout=5).get("quitting"), 60)
        wait("relaunched app to stop", lambda: not _answers(relaunched), 60)
        print("UPDATE TEST OK")
        return 0
    except BaseException:
        for f in (cfg / "logs" / "app.log", cfg / "logs" / "update-install.log"):
            if f.exists():
                print(f"---- {f.name}:\n" + "\n".join(f.read_text(encoding="utf-8", errors="replace").splitlines()[-40:]))
        raise
    finally:
        if proc.poll() is None:
            proc.kill()
        srv.shutdown()


def _answers(base):
    try:
        req(f"{base}/api/manage", timeout=3)
        return True
    except (OSError, ValueError):
        return False


if __name__ == "__main__":
    sys.exit(main())

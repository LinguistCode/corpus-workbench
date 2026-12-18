#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""
Update of an install made before the app was renamed (Corpus Workbench <= 1.3.1 -> Lexidion Lab),
on a Windows CI runner. Uses only the standard library.

    python rename_test.py --old-installer CorpusWorkbench-Setup-1.3.0.exe --installer Lexidion-Setup-<v>.exe

1. installs the old version and starts it once, as a user would (no --config): it creates its
   per-user folder %LOCALAPPDATA%\\CorpusWorkbench and copies the demo corpus there;
2. runs the new installer as the old version's updater runs it (/SILENT ... /CURRENTUSER);
3. checks the program: same program folder, new launcher and shortcut, old ones gone, the
   uninstaller's entry renamed;
4. starts the new version without --config: the per-user folder has moved to
   %LOCALAPPDATA%\\Lexidion, the data folder setting follows it, the corpora are still there;
5. uninstalls.

It deletes both per-user folders first, so it refuses to run outside CI (CI=true).
Exit code 0 if everything worked.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

LOCAL = Path(os.environ.get("LOCALAPPDATA", ""))
OLD_APP = LOCAL / "Programs" / "Corpus Workbench"
OLD_CFG, NEW_CFG = LOCAL / "CorpusWorkbench", LOCAL / "Lexidion"
MENU = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
APP_ID = "{6C2D7B5E-8F3A-4E7B-9B0C-3A1F5D2E7C41}_is1"      # installer.iss AppId
H = {"X-Corpus-App": "1", "Content-Type": "application/json"}


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    if not cond:
        raise SystemExit(1)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def get(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def run_app(app: Path, port: int):
    """Start the installed app without a window and without --config; return (process, /api/manage)."""
    p = subprocess.Popen([str(app / "python" / "python.exe"), "-E", "-s", "-X", "utf8", str(launcher(app)),
                          "--server-only", "--port", str(port)], cwd=app)
    t = time.time()
    while time.time() - t < 120:
        try:
            return p, get(f"http://127.0.0.1:{port}/api/manage")
        except OSError:
            if p.poll() is not None:
                raise SystemExit(f"the app stopped with code {p.returncode}")
            time.sleep(0.5)
    p.kill()
    raise SystemExit("the app did not start")


def launcher(app: Path) -> Path:
    new = app / "Lexidion.pyw"
    return new if new.exists() else app / "CorpusWorkbench.pyw"


def quit_app(p, port):
    get(f"http://127.0.0.1:{port}/api/manage/quit", data=b"", headers=H)
    check(p.wait(60) == 0, "the app quit")


def install(setup: Path, log: Path, *flags):
    r = subprocess.run([str(setup), *flags, "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER", f"/LOG={log}"])
    if r.returncode != 0:
        print(log.read_text(encoding="utf-8", errors="replace")[-4000:])
    check(r.returncode == 0, f"{setup.name} installed")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--old-installer", type=Path, required=True)
    a.add_argument("--installer", type=Path, required=True)
    args = a.parse_args()
    if os.environ.get("CI") != "true" or os.name != "nt":
        raise SystemExit("rename_test.py deletes the app's per-user folders: it runs only on a Windows CI runner")
    for d in (OLD_CFG, NEW_CFG):
        shutil.rmtree(d, ignore_errors=True)
    logs = Path(os.environ.get("RUNNER_TEMP") or LOCAL)

    # 1. the old version, used once
    install(args.old_installer, logs / "old-install.log", "/VERYSILENT")
    check((OLD_APP / "CorpusWorkbench.pyw").exists(), f"old version installed in {OLD_APP}")
    check((MENU / "Corpus Workbench.lnk").exists(), "old Start-menu shortcut")
    port = free_port()
    p, st = run_app(OLD_APP, port)
    check(Path(st["config_dir"]) == OLD_CFG, f"old per-user folder {st['config_dir']}")
    before = sorted(c["id"] for c in get(f"http://127.0.0.1:{port}/api/corpora")["corpora"])
    check(len(before) > 0, f"corpora before the update: {before}")
    quit_app(p, port)
    s = json.loads((OLD_CFG / "settings.json").read_text(encoding="utf-8"))
    s["data_dir"] = str(OLD_CFG / "data")             # as if chosen on the Corpora page
    (OLD_CFG / "settings.json").write_text(json.dumps(s), encoding="utf-8")

    # 2. the new installer, as the old version's updater starts it
    install(args.installer, logs / "rename-install.log", "/SILENT", "/CLOSEAPPLICATIONS")

    # 3. the program
    check((OLD_APP / "Lexidion.pyw").exists(), "new launcher in the same program folder")
    check(not (OLD_APP / "CorpusWorkbench.pyw").exists(), "old launcher removed")
    check(not (OLD_APP / "packaging" / "windows" / "corpus-workbench.ico").exists(), "old icon removed")
    check((MENU / "Lexidion Lab.lnk").exists(), "new Start-menu shortcut")
    check(not (MENU / "Corpus Workbench.lnk").exists(), "old Start-menu shortcut removed")
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                        rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}") as k:
        name = winreg.QueryValueEx(k, "DisplayName")[0]
        where = winreg.QueryValueEx(k, "InstallLocation")[0]
    check(name == "Lexidion Lab", f"Installed apps lists {name!r}")
    check(Path(where.rstrip("\\")) == OLD_APP, f"one installation, in {where}")

    # 4. the new version, first start
    port = free_port()
    p, st = run_app(OLD_APP, port)
    check(Path(st["config_dir"]) == NEW_CFG, f"per-user folder moved to {st['config_dir']}")
    check(Path(st["data_dir"]) == NEW_CFG / "data", f"data folder {st['data_dir']}")
    check(Path(st["settings"]["data_dir"]) == NEW_CFG / "data", "data folder setting rewritten")
    check(not OLD_CFG.exists(), "old per-user folder gone")
    after = sorted(c["id"] for c in get(f"http://127.0.0.1:{port}/api/corpora")["corpora"])
    check(after == before, f"corpora after the update: {after}")
    check(st["version"] == args.installer.stem.removeprefix("Lexidion-Setup-"), f"version {st['version']}")
    quit_app(p, port)
    check("per-user folder moved from" in (NEW_CFG / "logs" / "app.log").read_text(encoding="utf-8"), "move logged")

    # 5. uninstall
    subprocess.run([str(OLD_APP / "unins000.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], check=True)
    for _ in range(60):
        if not OLD_APP.exists():
            break
        time.sleep(2)
    check(not OLD_APP.exists(), "uninstalled")
    check(not (MENU / "Lexidion Lab.lnk").exists(), "shortcut removed")
    return 0


if __name__ == "__main__":
    sys.exit(main())

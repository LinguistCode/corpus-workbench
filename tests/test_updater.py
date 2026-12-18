"""Updating the app from the app (app/updater.py and the /api/update endpoints), against a fake
GitHub on this computer: version comparison, the release's installer found and verified (size and
SHA-256 digest), refused when it does not match, cancelled, started with the right command line,
and the desktop-only, X-Corpus-App and running-task guards of the endpoints."""
import hashlib
import importlib
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import updater as up
from corpus_factory import random_docs, write_index

INSTALLER = os.urandom(300_000) + b"Inno Setup"


class FakeGitHub:
    """/latest -> self.release (JSON); /dl/<name> -> self.files[name], `slow` seconds per 16 KB."""

    def __init__(self):
        self.release, self.files, self.hits, self.status, self.slow = {}, {}, [], 200, 0.0
        gh = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                gh.hits.append(self.path)
                if self.path == "/latest":
                    body = self.release_body()
                    self.send_response(gh.status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                name = self.path.removeprefix("/dl/")
                if name not in gh.files:
                    self.send_error(404)
                    return
                data = gh.files[name]
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                try:
                    for i in range(0, len(data), 16384):
                        self.wfile.write(data[i:i + 16384])
                        if gh.slow:
                            time.sleep(gh.slow)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def release_body(self):
                r = gh.release
                return r if isinstance(r, bytes) else json.dumps(r).encode()

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def publish(self, tag="v9.1.0", data=INSTALLER, digest=None, size=None, name=None, **extra):
        version = tag.lstrip("v")
        name = name or f"Lexidion-Setup-{version}.exe"
        self.files[name] = data
        self.release = {
            "tag_name": tag, "name": f"Lexidion Lab {version}", "draft": False, "prerelease": False,
            "html_url": f"https://github.com/x/releases/tag/{tag}", "published_at": "2026-12-20T10:00:00Z",
            "body": "Changes:\r\n\r\n- a\r\n- b",
            "assets": [
                {"name": f"Lexidion-Lab-{version}-manual.pdf", "size": 3, "state": "uploaded",
                 "digest": "sha256:" + hashlib.sha256(b"pdf").hexdigest(), "browser_download_url": self.url + "/dl/m.pdf"},
                {"name": name, "size": len(data) if size is None else size, "state": "uploaded",
                 "digest": ("sha256:" + hashlib.sha256(data).hexdigest()) if digest is None else digest,
                 "browser_download_url": f"{self.url}/dl/{name}"}],
            **extra}


@pytest.fixture()
def gh(monkeypatch):
    g = FakeGitHub()
    monkeypatch.setenv("CORPUS_UPDATE_API", g.url + "/latest")
    yield g
    g.srv.shutdown()


def wait_download(u, timeout=20):
    t = time.time()
    while u.dl["state"] == "downloading" and time.time() - t < timeout:
        time.sleep(0.02)
    return u.dl


# ---------------------------------------------------------------------------------- versions
@pytest.mark.parametrize("s, v", [("v1.2.0", (1, 2, 0)), ("1.2.0", (1, 2, 0)), ("v1.2", (1, 2, 0)), ("v2", (2, 0, 0)),
                                  ("v1.10.3", (1, 10, 3)), (" v1.0.1 ", (1, 0, 1)), ("v1.2.0-rc1", None),
                                  ("nightly", None), ("", None), ("v1.2.3.4", None)])
def test_parse_version(s, v):
    assert up.parse_version(s) == v


def test_versions_compare_as_numbers_not_strings():
    assert up.parse_version("1.10.0") > up.parse_version("1.9.9")
    assert up.parse_version("2.0.0") > up.parse_version("1.99.99")


# ---------------------------------------------------------------------------------- check
def test_check_newer_release(gh):
    gh.publish("v9.1.0")
    r = up.check("1.1.0")
    assert r["newer"] and r["latest"] == "9.1.0" and r["current"] == "1.1.0"
    assert r["notes"] == "Changes:\n\n- a\n- b"                 # GitHub's CRLF normalised
    a = r["asset"]
    assert a["name"] == "Lexidion-Setup-9.1.0.exe" and a["size"] == len(INSTALLER)
    assert a["sha256"] == hashlib.sha256(INSTALLER).hexdigest()
    assert r["published"] == "2026-12-20T10:00:00Z"


@pytest.mark.parametrize("tag, newer", [("v1.1.0", False), ("v1.0.9", False), ("v1.1.1", True), ("v1.10.0", True)])
def test_check_same_or_older_is_not_newer(gh, tag, newer):
    gh.publish(tag)
    assert up.check("1.1.0")["newer"] is newer


def test_installer_not_attached_yet(gh):
    """A release published on GitHub before the build has attached its installer."""
    gh.publish("v9.1.0")
    gh.release["assets"] = gh.release["assets"][:1]
    r = up.check("1.1.0")
    assert r["newer"] and r["asset"] is None


def test_installer_of_another_version_is_ignored(gh):
    gh.publish("v9.1.0", name="Lexidion-Setup-9.0.0.exe")
    assert up.check("1.1.0")["asset"] is None


def test_installer_still_uploading_is_ignored(gh):
    gh.publish("v9.1.0")
    gh.release["assets"][1]["state"] = "starter"
    assert up.check("1.1.0")["asset"] is None


@pytest.mark.parametrize("change", [{"prerelease": True}, {"draft": True}, {"tag_name": "v9.1.0-beta"}])
def test_check_refuses_prereleases_and_odd_tags(gh, change):
    gh.publish("v9.1.0", **change)
    with pytest.raises(up.UpdateError):
        up.check("1.1.0")


@pytest.mark.parametrize("status, words", [(404, "No release"), (403, "too many requests"), (500, "500")])
def test_check_http_errors_are_explained(gh, status, words):
    gh.publish("v9.1.0")
    gh.status = status
    with pytest.raises(up.UpdateError, match=words):
        up.check("1.1.0")


def test_check_unreadable_answer(gh):
    gh.release = b"<html>proxy login</html>"
    with pytest.raises(up.UpdateError, match="could not be read"):
        up.check("1.1.0")


def test_check_offline(monkeypatch):
    monkeypatch.setenv("CORPUS_UPDATE_API", "http://127.0.0.1:9/latest")    # nothing listens on port 9
    with pytest.raises(up.UpdateError, match="Could not reach GitHub"):
        up.check("1.1.0")


def test_updater_caches_checks_unless_forced(gh, tmp_path):
    gh.publish("v9.1.0")
    u = up.Updater(tmp_path, "1.1.0", can_install=True)
    assert u.check()["release"]["latest"] == "9.1.0"
    u.check()
    assert gh.hits.count("/latest") == 1
    u.check(force=True)
    assert gh.hits.count("/latest") == 2


def test_failed_check_keeps_the_last_good_answer(gh, tmp_path):
    gh.publish("v9.1.0")
    u = up.Updater(tmp_path, "1.1.0", can_install=True)
    u.check()
    gh.status = 500
    st = u.check(force=True)
    assert st["error"] and st["release"]["latest"] == "9.1.0"


# ---------------------------------------------------------------------------------- download
def test_download_verifies_and_keeps_the_installer(gh, tmp_path):
    gh.publish("v9.1.0")
    u = up.Updater(tmp_path, "1.1.0", can_install=True)
    u.check()
    u.download()
    d = wait_download(u)
    assert d["state"] == "ready" and d["done"] == d["total"] == len(INSTALLER) and d["version"] == "9.1.0"
    p = tmp_path / "updates" / "Lexidion-Setup-9.1.0.exe"
    assert p.read_bytes() == INSTALLER and u.path == p
    assert not list((tmp_path / "updates").glob("*.part"))
    n = len(gh.hits)
    u.download()                                  # already there: not downloaded again
    assert len(gh.hits) == n and u.dl["state"] == "ready"


@pytest.mark.parametrize("kw, words", [
    ({"digest": "sha256:" + "0" * 64}, "checksum"),
    ({"size": len(INSTALLER) + 1}, "Incomplete"),
])
def test_download_that_does_not_match_is_deleted(gh, tmp_path, kw, words):
    gh.publish("v9.1.0", **kw)
    u = up.Updater(tmp_path, "1.1.0", can_install=True)
    u.check()
    u.download()
    d = wait_download(u)
    assert d["state"] == "error" and words in d["error"]
    assert not list((tmp_path / "updates").iterdir()) and u.path is None
    with pytest.raises(up.UpdateError, match="Download the update first"):
        u.install(tmp_path / "log.txt", popen=lambda *a, **k: pytest.fail("must not run"))


def test_download_refused_without_digest(gh, tmp_path):
    gh.publish("v9.1.0", digest="")
    u = up.Updater(tmp_path, "1.1.0", can_install=True)
    u.check()
    with pytest.raises(up.UpdateError, match="no checksum"):
        u.download()


def test_download_refused_outside_the_windows_app(gh, tmp_path):
    gh.publish("v9.1.0")
    u = up.Updater(tmp_path, "1.1.0", can_install=False)
    u.check()
    with pytest.raises(up.UpdateError, match="Windows app"):
        u.download()


def test_download_refused_when_not_newer_or_not_attached(gh, tmp_path):
    gh.publish("v1.1.0")
    u = up.Updater(tmp_path, "1.1.0", can_install=True)
    u.check()
    with pytest.raises(up.UpdateError, match="No newer version"):
        u.download()
    gh.publish("v9.1.0")
    gh.release["assets"] = gh.release["assets"][:1]
    u.check(force=True)
    with pytest.raises(up.UpdateError, match="not on GitHub yet"):
        u.download()


def test_download_only_from_the_project_releases(gh, tmp_path, monkeypatch):
    """Without the test override, the installer must come from this repository's releases."""
    gh.publish("v9.1.0")
    u = up.Updater(tmp_path, "1.1.0", can_install=True)
    u.check()
    monkeypatch.delenv("CORPUS_UPDATE_API")
    with pytest.raises(up.UpdateError, match="Unexpected download address"):
        u.download()
    for repo in ("LinguistCode/lexidion", "LinguistCode/Lexidion", "linguistcode/LEXIDION",
                 "LinguistCode/corpus-workbench"):    # renamed (any case: GitHub ignores it), and before
        u.info["asset"]["url"] = f"https://github.com/{repo}/releases/download/v9.1.0/Lexidion-Setup-9.1.0.exe"
        assert u._target()["name"] == "Lexidion-Setup-9.1.0.exe"
    u.info["asset"]["url"] = "https://github.com/someone/lexidion/releases/download/v9.1.0/Lexidion-Setup-9.1.0.exe"
    with pytest.raises(up.UpdateError, match="Unexpected download address"):
        u._target()


def test_repository_asked_under_its_new_then_its_old_name(gh, monkeypatch):
    """Until the repository is renamed, LinguistCode/lexidion does not exist (404): the release is
    read from LinguistCode/corpus-workbench."""
    monkeypatch.delenv("CORPUS_UPDATE_API")
    assert [u.split("/repos/")[1] for u in up.api_urls()] == [
        "LinguistCode/lexidion/releases/latest", "LinguistCode/corpus-workbench/releases/latest"]
    gh.publish("v9.1.0")
    monkeypatch.setattr(up, "api_urls", lambda: [gh.url + "/missing", gh.url + "/latest"])
    assert up.check("1.1.0")["latest"] == "9.1.0"
    assert gh.hits == ["/missing", "/latest"]
    monkeypatch.setattr(up, "api_urls", lambda: [gh.url + "/missing", gh.url + "/missing2"])
    with pytest.raises(up.UpdateError, match="No release has been published yet"):
        up.check("1.1.0")


def test_download_can_be_cancelled(gh, tmp_path):
    gh.publish("v9.1.0", data=os.urandom(2_000_000))
    gh.slow = 0.01
    u = up.Updater(tmp_path, "1.1.0", can_install=True)
    u.check()
    u.download()
    t = time.time()
    while u.dl["done"] == 0 and time.time() - t < 10:
        time.sleep(0.01)
    st = u.cancel()
    assert st["download"]["state"] == "cancelled" and st["download"]["error"] == "Download cancelled"
    assert not list((tmp_path / "updates").iterdir())
    gh.slow = 0
    u.download()                                  # and started again
    assert wait_download(u)["state"] == "ready"


def test_unreachable_download_is_an_error(gh, tmp_path):
    gh.publish("v9.1.0")
    u = up.Updater(tmp_path, "1.1.0", can_install=True)
    u.check()
    u.info["asset"]["url"] = gh.url + "/dl/missing.exe"
    u.download()
    d = wait_download(u)
    assert d["state"] == "error" and d["error"].startswith("Download failed")


# ---------------------------------------------------------------------------------- install
def ready_updater(gh, tmp_path):
    gh.publish("v9.1.0")
    u = up.Updater(tmp_path, "1.1.0", can_install=True)
    u.check()
    u.download()
    assert wait_download(u)["state"] == "ready"
    return u


def test_install_starts_the_installer_silently_and_detached(gh, tmp_path):
    u = ready_updater(gh, tmp_path)
    calls = []
    log = tmp_path / "logs" / "update-install.log"
    u.install(log, popen=lambda cmd, **kw: calls.append((cmd, kw)))
    (cmd, kw), = calls
    assert cmd == [str(tmp_path / "updates" / "Lexidion-Setup-9.1.0.exe"), "/SILENT", "/SUPPRESSMSGBOXES",
                   "/NORESTART", "/CURRENTUSER", "/CLOSEAPPLICATIONS", "/RELAUNCH=1", f"/LOG={log}"]
    assert kw["close_fds"] and kw["stdin"] == kw["stdout"] == kw["stderr"] == up.subprocess.DEVNULL
    assert log.parent.is_dir() and u.dl["state"] == "installing"


def test_install_can_wait_for_the_app_to_stop(gh, tmp_path):
    """The desktop app passes its at-exit list: the installer starts only after the server has
    stopped (app/desktop.py run_at_exit), so it never finds the app still running."""
    u = ready_updater(gh, tmp_path)
    calls, at_exit = [], []
    u.install(tmp_path / "log.txt", popen=lambda cmd, **kw: calls.append(cmd), at_exit=at_exit)
    assert calls == [] and len(at_exit) == 1 and u.dl["state"] == "installing"
    from app import desktop
    assert desktop.run_at_exit(at_exit) == 0
    assert calls and calls[0][1] == "/SILENT"


def test_installer_that_cannot_start_at_exit_is_reported(gh, tmp_path, monkeypatch):
    u = ready_updater(gh, tmp_path)
    at_exit = []

    def boom(*a, **k):
        raise PermissionError("blocked")

    u.install(tmp_path / "log.txt", popen=boom, at_exit=at_exit)
    from app import desktop
    shown = []
    monkeypatch.setattr(desktop, "message_box", lambda text, **kw: shown.append(text))
    assert desktop.run_at_exit(at_exit) == 1
    assert "could not be started: blocked" in shown[0] and "releases" in shown[0]


def test_install_refuses_a_file_changed_after_download(gh, tmp_path):
    u = ready_updater(gh, tmp_path)
    u.path.write_bytes(b"MZ something else")
    with pytest.raises(up.UpdateError, match="has changed"):
        u.install(tmp_path / "log.txt", popen=lambda *a, **k: pytest.fail("must not run"))
    assert not (tmp_path / "updates" / "Lexidion-Setup-9.1.0.exe").exists()
    assert u.dl["state"] == "error"


def test_install_reports_an_installer_that_cannot_start(gh, tmp_path):
    u = ready_updater(gh, tmp_path)

    def boom(*a, **k):
        raise PermissionError("blocked by antivirus")

    with pytest.raises(up.UpdateError, match="could not be started: blocked by antivirus"):
        u.install(tmp_path / "log.txt", popen=boom)


def test_old_installers_are_removed(gh, tmp_path):
    d = tmp_path / "updates"
    d.mkdir()
    for n in ("Lexidion-Setup-1.0.0.exe", "Lexidion-Setup-1.1.0.exe", "CorpusWorkbench-Setup-1.1.0.exe",
              "Lexidion-Setup-9.1.0.exe.part", "Lexidion-Setup-9.2.0.exe", "notes.txt"):
        (d / n).write_bytes(b"x")
    gh.publish("v9.2.0")
    up.Updater(tmp_path, "1.1.0", can_install=True).check()
    assert sorted(p.name for p in d.iterdir()) == ["Lexidion-Setup-9.1.0.exe.part", "Lexidion-Setup-9.2.0.exe", "notes.txt"]
    up.Updater(tmp_path, "9.2.0", can_install=True).check()      # after updating to 9.2.0
    assert [p.name for p in d.iterdir()] == ["notes.txt"]


def test_installed_app_detection(tmp_path, monkeypatch):
    assert not up.installed_app(tmp_path)
    (tmp_path / "unins000.exe").write_bytes(b"")
    monkeypatch.setattr(up.os, "name", "nt")
    assert up.installed_app(tmp_path)


# ---------------------------------------------------------------------------------- endpoints
H = {"X-Corpus-App": "1"}


def _main(**env):
    for k in ("CORPUS_JOBS", "CORPUS_DESKTOP", "CORPUS_CONFIG", "CORPUS_PASSWORD"):
        os.environ.pop(k, None)
    os.environ.update(env)
    import app.main as main
    return importlib.reload(main)


@pytest.fixture()
def desktop(gh, tmp_path):
    data, cfg = tmp_path / "data", tmp_path / "config"
    write_index(data / "corpora" / "rand", random_docs(n_docs=4), "Random corpus")
    main = _main(CORPUS_DATA=str(data), CORPUS_CONFIG=str(cfg), CORPUS_JOBS="1", CORPUS_DESKTOP="1")
    main.updater.can_install = True                  # as in the installed Windows app
    with TestClient(main.app, base_url="http://127.0.0.1:38765") as c:
        yield c, main, cfg
    _main()


def test_api_check_and_auto_check_setting(desktop, gh):
    c, main, _ = desktop
    gh.publish("v9.1.0")
    st = c.get("/api/update?auto=1").json()
    assert st["release"]["newer"] and st["can_install"] and st["current"] == main.__version__
    # turned off on the Corpora page: the automatic check at start-up asks nothing
    assert c.put("/api/manage/settings", json={"check_updates": False}, headers=H).json()["settings"]["check_updates"] is False
    n = gh.hits.count("/latest")
    assert c.get("/api/update?auto=1").json()["skipped"]
    assert gh.hits.count("/latest") == n
    c.get("/api/update?force=1")                     # the Check button always asks
    assert gh.hits.count("/latest") == n + 1


def test_api_download_and_install(desktop, gh, monkeypatch):
    c, main, cfg = desktop
    gh.publish("v9.1.0")
    c.get("/api/update")
    assert c.post("/api/update/download").status_code == 403          # no X-Corpus-App header
    assert c.post("/api/update/download", headers=H).json()["download"]["state"] in ("downloading", "ready")
    assert wait_download(main.updater)["state"] == "ready"
    calls, stopped = [], threading.Event()
    monkeypatch.setattr(up.subprocess, "Popen", lambda cmd, **kw: calls.append(cmd))
    main.app.state.shutdown = stopped.set
    main.app.state.at_exit = at_exit = []            # as app/desktop.py sets it
    r = c.post("/api/update/install", headers=H)
    assert r.status_code == 200 and r.json()["installing"]
    assert calls == [] and len(at_exit) == 1         # started once the server has stopped
    at_exit[0]()
    assert calls[0][0].endswith("Lexidion-Setup-9.1.0.exe")
    assert f"/LOG={cfg / 'logs' / 'update-install.log'}" in calls[0]
    assert stopped.wait(5), "the app must close so that the installer can replace it"


def test_api_install_waits_for_running_tasks(desktop, gh, monkeypatch):
    c, main, _ = desktop
    gh.publish("v9.1.0")
    c.get("/api/update")
    c.post("/api/update/download", headers=H)
    wait_download(main.updater)
    monkeypatch.setattr(up.subprocess, "Popen", lambda *a, **k: pytest.fail("must not run"))

    class Running:
        status = "running"

    main.manage_router.jobs.jobs["x"] = Running()
    r = c.post("/api/update/install", headers=H)
    assert r.status_code == 409 and "task is still running" in r.json()["detail"]
    del main.manage_router.jobs.jobs["x"]


def test_api_errors_are_messages(desktop, gh):
    c, main, _ = desktop
    gh.publish("v1.0.0")
    c.get("/api/update")
    r = c.post("/api/update/download", headers=H)
    assert r.status_code == 400 and r.json()["detail"] == "No newer version to download"
    r = c.post("/api/update/install", headers=H)
    assert r.status_code == 400 and r.json()["detail"] == "Download the update first"


def test_api_server_only_checks(gh, tmp_path):
    """On a server (no CORPUS_DESKTOP) the version can be checked, never downloaded or installed,
    and nothing is asked of GitHub at start-up."""
    data = tmp_path / "data"
    write_index(data / "corpora" / "rand", random_docs(n_docs=4), "Random corpus")
    main = _main(CORPUS_DATA=str(data))
    try:
        gh.publish("v9.1.0")
        with TestClient(main.app) as c:
            assert c.get("/api/update?auto=1").json()["skipped"] and "/latest" not in gh.hits
            st = c.get("/api/update").json()
            assert st["release"]["newer"] and not st["can_install"]
            for path in ("/api/update/download", "/api/update/install", "/api/update/cancel"):
                assert c.post(path, headers=H).status_code == 403
    finally:
        _main()

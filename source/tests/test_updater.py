"""Desktop-client self-update: release parsing, download and apply staging."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest

import app.updater as updater_module
from app.updater import (
    AppUpdater,
    UpdateError,
    build_apply_script,
    powershell_candidates,
    _setup_asset,
)
from tests.hub_server import FakeHub


def make_release(
    *,
    version: str = "0.8.0",
    url: str = "https://example.test/setup.exe",
    data: bytes = b"setup-payload",
    digest: str | None = None,
    extra_assets: list[dict] | None = None,
) -> dict:
    sha = digest if digest is not None else "sha256:" + hashlib.sha256(data).hexdigest()
    assets = [
        {
            "name": f"TelaDirector-Setup-{version}.exe",
            "size": len(data),
            "digest": sha,
            "browser_download_url": url,
        }
    ]
    assets.extend(extra_assets or [])
    return {
        "tag_name": f"v{version}",
        "name": f"TelaDirector {version}",
        "body": "release notes",
        "published_at": "2026-12-15T00:00:00Z",
        "html_url": "https://github.com/yeesir99/tela-director/releases/tag/v0.8.0",
        "prerelease": False,
        "draft": False,
        "assets": assets,
    }


def make_updater(tmp_path: Path, **kwargs) -> AppUpdater:
    return AppUpdater(
        current_version=kwargs.pop("current_version", "0.7.1"),
        download_dir=tmp_path / "updates",
        installable_provider=kwargs.pop("installable_provider", lambda: (True, "")),
        **kwargs,
    )


def test_setup_asset_prefers_exact_version_and_ignores_zips() -> None:
    release = make_release(
        version="0.8.0",
        extra_assets=[
            {"name": "TelaDirector-0.8.0-portable.zip", "size": 1, "digest": ""},
            {
                "name": "TelaDirector-Setup-0.7.9.exe",
                "size": 1,
                "digest": "sha256:" + "a" * 64,
                "browser_download_url": "https://example.test/old.exe",
            },
        ],
    )
    asset = _setup_asset(release, "0.8.0")
    assert asset is not None
    assert asset["name"] == "TelaDirector-Setup-0.8.0.exe"
    assert len(asset["sha256"]) == 64


def test_setup_asset_accepts_previous_teladesktop_installer_name() -> None:
    release = make_release(version="0.8.0")
    release["assets"][0]["name"] = "TelaDesktop-Setup-0.8.0.exe"

    asset = _setup_asset(release, "0.8.0")

    assert asset is not None
    assert asset["name"] == "TelaDesktop-Setup-0.8.0.exe"


def test_setup_asset_rejects_stale_legacy_tela_desktop_installer() -> None:
    release = make_release(version="0.8.0")
    release["assets"] = [
        {
            "name": "TelaDesktop-Setup-0.7.9.exe",
            "size": 1,
            "digest": "",
            "browser_download_url": "https://example.test/stale.exe",
        }
    ]

    assert _setup_asset(release, "0.8.0") is None


def test_release_public_marks_newer_and_exposes_installability(tmp_path: Path) -> None:
    updater = make_updater(tmp_path)
    public = updater.release_public(make_release())
    assert public["latest"] == "0.8.0"
    assert public["updateAvailable"] is True
    assert public["installable"] is True
    assert public["asset"]["name"].endswith("0.8.0.exe")
    assert public["notes"] == "release notes"


def test_release_public_does_not_offer_same_or_prerelease(tmp_path: Path) -> None:
    updater = make_updater(tmp_path, current_version="0.8.0")
    assert updater.release_public(make_release())["updateAvailable"] is False

    prerelease = make_release()
    prerelease["prerelease"] = True
    updater = make_updater(tmp_path)
    assert updater.release_public(prerelease)["updateAvailable"] is False


def test_check_is_cached_and_force_refetches(tmp_path: Path) -> None:
    updater = make_updater(tmp_path)
    calls = {"n": 0}

    def fetch():
        calls["n"] += 1
        return make_release()

    updater._fetch_release = fetch  # type: ignore[method-assign]
    first = updater.check()
    second = updater.check()
    assert first["cached"] is False
    assert second["cached"] is True
    assert calls["n"] == 1
    updater.check(force=True)
    assert calls["n"] == 2


def test_download_verifies_digest_and_reports_progress(tmp_path: Path) -> None:
    payload = b"x" * 4096
    with FakeHub() as hub:
        digest = hashlib.sha256(payload).hexdigest()
        hub.add("/TelaDirector-Setup-0.8.0.exe", payload)
        updater = make_updater(tmp_path)
        release = make_release(
            url=hub.endpoint + "/TelaDirector-Setup-0.8.0.exe",
            data=payload,
            digest="sha256:" + digest,
        )
        updater._fetch_release = lambda: release  # type: ignore[method-assign]
        check = updater.check()
        progress: list[tuple[str, float | None]] = []
        result = updater.download(check, emit=lambda phase, _m, pct, _e: progress.append((phase, pct)))
        target = Path(result["path"])
        assert target.is_file()
        assert target.read_bytes() == payload
        assert result["verified"] == "sha256"
        assert progress and progress[-1][0] in {"download", "verify"}
        # A second call reuses the verified file instead of downloading again.
        before = len(hub.requests)
        cached = updater.download(check)
        assert cached["cached"] is True
        assert len(hub.requests) == before


def test_download_rejects_hash_mismatch_and_removes_partial(tmp_path: Path) -> None:
    with FakeHub() as hub:
        hub.add("/bad.exe", b"actual-payload")
        updater = make_updater(tmp_path)
        release = make_release(url=hub.endpoint + "/bad.exe", data=b"different")
        updater._fetch_release = lambda: release  # type: ignore[method-assign]
        check = updater.check()
        with pytest.raises(UpdateError) as caught:
            updater.download(check)
        assert caught.value.code == "UPDATE_HASH_MISMATCH"
        assert not (tmp_path / "updates" / "0.8.0" / "TelaDirector-Setup-0.8.0.exe").exists()


def test_download_requires_an_asset(tmp_path: Path) -> None:
    updater = make_updater(tmp_path)
    release = make_release()
    release["assets"] = [{"name": "notes.txt", "size": 1, "digest": "", "browser_download_url": ""}]
    updater._fetch_release = lambda: release  # type: ignore[method-assign]
    check = updater.check()
    with pytest.raises(UpdateError) as caught:
        updater.download(check)
    assert caught.value.code == "UPDATE_ASSET_MISSING"


def test_download_rejects_when_up_to_date(tmp_path: Path) -> None:
    updater = make_updater(tmp_path, current_version="0.8.0")
    updater._fetch_release = lambda: make_release()  # type: ignore[method-assign]
    with pytest.raises(UpdateError) as caught:
        updater.download(updater.check())
    assert caught.value.code == "UPDATE_NOT_AVAILABLE"


def test_apply_script_quotes_paths_and_waits_for_pid() -> None:
    script = build_apply_script(
        setup=Path(r"C:\Users\O'Brien\TelaDirector-Setup-0.8.0.exe"),
        exe=Path(r"C:\Program Files\Tela\TelaDirector.exe"),
        pid=4321,
        log_path=Path(r"C:\Users\O'Brien\apply.log"),
        version="0.8.0",
        run_id="run-42",
    )
    assert "$appPid = 4321" in script
    assert "O''Brien" in script
    assert "Start-Process -FilePath $setup -ArgumentList '/S' -Wait" in script
    assert "Start-Process -FilePath $exe" in script
    # The launcher waits for this handshake before asking the app to exit.
    assert 'helper started run=$runId' in script
    assert "$runId = 'run-42'" in script
    # A locked-file silent install exits 0; the helper must verify the result.
    assert "$expectedVersion = '0.8.0'" in script
    assert "version check failed" in script
    # Never install while the old process still holds its files.
    assert "aborting before install" in script


def test_prepare_apply_writes_utf8_bom_helper(tmp_path: Path) -> None:
    updater = make_updater(tmp_path)
    setup = tmp_path / "updates" / "0.8.0" / "TelaDirector-Setup-0.8.0.exe"
    setup.parent.mkdir(parents=True)
    setup.write_bytes(b"setup")
    exe = tmp_path / "TelaDirector.exe"
    exe.write_bytes(b"exe")
    prepared = updater.prepare_apply(setup_path=setup, exe_path=exe, pid=99, version="0.8.0")
    script = Path(prepared["script"])
    raw = script.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    assert "TelaDirector-Setup-0.8.0.exe" in text
    assert "TelaDirector.exe" in text
    assert prepared["runId"] and prepared["runId"] in text
    assert prepared["version"] == "0.8.0"
    # The cmd fallback ships beside the PowerShell helper, parameterised so its
    # own file stays ASCII.
    batch = Path(prepared["batch"])
    assert batch.is_file()
    batch_text = batch.read_text(encoding="ascii")
    assert batch_text.startswith("@echo off")
    assert 'start "" /wait "%SETUP%" /S' in batch_text
    assert "helper started run=%RUN_ID%" in batch_text
    assert prepared["pid"] == 99


def test_prepare_apply_requires_the_installer(tmp_path: Path) -> None:
    updater = make_updater(tmp_path)
    with pytest.raises(UpdateError) as caught:
        updater.prepare_apply(setup_path=tmp_path / "missing.exe")
    assert caught.value.code == "UPDATE_NOT_READY"


def test_powershell_candidates_prefers_system32_before_path(tmp_path: Path) -> None:
    root = tmp_path / "Windows"
    canonical = root / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    canonical.parent.mkdir(parents=True)
    canonical.write_bytes(b"")
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "powershell.exe").write_bytes(b"")
    env = {"SystemRoot": str(root), "PATH": str(tools)}
    candidates = powershell_candidates(env)
    assert candidates[0] == str(canonical)
    assert str(tools / "powershell.exe") in candidates


def test_powershell_candidates_falls_back_to_pwsh(tmp_path: Path) -> None:
    tools = tmp_path / "tools"
    tools.mkdir()
    pwsh = tools / "pwsh.exe"
    pwsh.write_bytes(b"")
    candidates = powershell_candidates({"SystemRoot": str(tmp_path / "empty"), "PATH": str(tools)})
    assert candidates == [str(pwsh)]


def test_powershell_candidates_empty_when_nothing_installed(tmp_path: Path) -> None:
    assert powershell_candidates(
        {
            "SystemRoot": str(tmp_path / "empty"),
            "PATH": str(tmp_path / "nothing"),
            "ProgramFiles": str(tmp_path / "pf"),
            "ProgramFiles(x86)": str(tmp_path / "pf86"),
        }
    ) == []


def test_launch_apply_uses_absolute_powershell_without_a_shell(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    updater = make_updater(tmp_path)
    script = tmp_path / "apply-update.ps1"
    script.write_text("Write-Output hi", encoding="utf-8")
    powershell = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
    monkeypatch.setattr(updater_module, "powershell_candidates", lambda: [powershell])
    captured: dict[str, object] = {}

    def spawn(argv, *, flags, cwd):
        captured.update(argv=argv, flags=flags, cwd=cwd)

    updater._spawn = spawn  # type: ignore[method-assign]
    updater.launch_apply(script)
    argv = captured["argv"]
    assert isinstance(argv, list)
    assert argv[0] == powershell
    assert argv[-1] == str(script)
    assert "-File" in argv
    flags = int(captured["flags"])
    # CREATE_NO_WINDOW keeps powershell.exe runnable; DETACHED_PROCESS makes
    # Windows PowerShell 5.1 exit 0 before -File, so it must never be used.
    assert flags & 0x08000000
    assert not flags & 0x00000008


def test_launch_apply_falls_back_to_cmd_helper(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if os.name != "nt":
        pytest.skip("cmd.exe fallback is Windows only")
    updater = make_updater(tmp_path)
    setup = tmp_path / "updates" / "0.8.0" / "TelaDirector-Setup-0.8.0.exe"
    setup.parent.mkdir(parents=True)
    setup.write_bytes(b"setup")
    exe = tmp_path / "TelaDirector.exe"
    exe.write_bytes(b"exe")
    prepared = updater.prepare_apply(setup_path=setup, exe_path=exe, pid=99, version="0.8.0")
    monkeypatch.setattr(updater_module, "powershell_candidates", lambda: [])
    captured: dict[str, object] = {}

    def spawn(argv, *, flags, cwd):
        captured.update(argv=argv, flags=flags, cwd=cwd)

    updater._spawn = spawn  # type: ignore[method-assign]
    updater.launch_apply(prepared["script"], helper=prepared)
    argv = captured["argv"]
    assert isinstance(argv, list)
    assert Path(argv[0]).name.lower() == "cmd.exe"
    assert argv[1:5] == ["/d", "/c", "call", prepared["batch"]]
    assert argv[5:] == [
        str(setup),
        str(exe),
        prepared["log"],
        "99",
        prepared["runId"],
    ]
    flags = int(captured["flags"])
    assert flags & 0x08000000
    assert not flags & 0x00000008


def test_launch_apply_retries_next_launcher_after_spawn_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if os.name != "nt":
        pytest.skip("cmd.exe fallback is Windows only")
    updater = make_updater(tmp_path)
    setup = tmp_path / "updates" / "0.8.0" / "TelaDirector-Setup-0.8.0.exe"
    setup.parent.mkdir(parents=True)
    setup.write_bytes(b"setup")
    exe = tmp_path / "TelaDirector.exe"
    exe.write_bytes(b"exe")
    prepared = updater.prepare_apply(setup_path=setup, exe_path=exe, pid=99, version="0.8.0")
    monkeypatch.setattr(
        updater_module,
        "powershell_candidates",
        lambda: [str(tmp_path / "powershell.exe")],
    )
    attempts: list[list[str]] = []

    def spawn(argv, *, flags, cwd):
        attempts.append(list(argv))
        if Path(argv[0]).name.lower() == "powershell.exe":
            raise FileNotFoundError(2, "The system cannot find the file specified")

    updater._spawn = spawn  # type: ignore[method-assign]
    updater.launch_apply(prepared["script"], helper=prepared)
    # PowerShell (one try per working directory) fails over to the cmd helper.
    assert [Path(argv[0]).name.lower() for argv in attempts] == [
        "powershell.exe",
        "powershell.exe",
        "cmd.exe",
    ]


def test_launch_apply_reports_missing_launchers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    updater = make_updater(tmp_path)
    script = tmp_path / "apply-update.ps1"
    script.write_text("Write-Output hi", encoding="utf-8")
    monkeypatch.setattr(updater_module, "powershell_candidates", lambda: [])

    def spawn(argv, *, flags, cwd):  # pragma: no cover - must not be reached
        raise AssertionError("no launcher should have been spawned")

    updater._spawn = spawn  # type: ignore[method-assign]
    with pytest.raises(UpdateError) as caught:
        updater.launch_apply(script)
    assert caught.value.code == "UPDATE_LAUNCH_FAILED"
    assert "PowerShell" in caught.value.detail


def test_launch_apply_reports_each_spawn_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if os.name != "nt":
        pytest.skip("cmd.exe fallback is Windows only")
    updater = make_updater(tmp_path)
    setup = tmp_path / "updates" / "0.8.0" / "TelaDirector-Setup-0.8.0.exe"
    setup.parent.mkdir(parents=True)
    setup.write_bytes(b"setup")
    exe = tmp_path / "TelaDirector.exe"
    exe.write_bytes(b"exe")
    prepared = updater.prepare_apply(setup_path=setup, exe_path=exe, pid=99, version="0.8.0")
    monkeypatch.setattr(
        updater_module,
        "powershell_candidates",
        lambda: [str(tmp_path / "powershell.exe")],
    )

    def spawn(argv, *, flags, cwd):
        raise OSError(2, "系统找不到指定的文件。", None, 2)

    updater._spawn = spawn  # type: ignore[method-assign]
    with pytest.raises(UpdateError) as caught:
        updater.launch_apply(prepared["script"], helper=prepared)
    detail = caught.value.detail
    assert str(tmp_path / "powershell.exe") in detail
    assert "cmd.exe" in detail
    assert "WinError 2" in detail


def test_launch_apply_waits_for_helper_handshake(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    updater = make_updater(tmp_path)
    script = tmp_path / "apply-update.ps1"
    script.write_text("Write-Output hi", encoding="utf-8")
    log_file = tmp_path / "apply.log"
    monkeypatch.setattr(updater_module, "powershell_candidates", lambda: ["C:/fake/powershell.exe"])

    def spawn(argv, *, flags, cwd):
        log_file.write_text("2026-12-23T00:00:00+08:00 helper started run=abc123 (pid 7)\n", encoding="utf-8")

    updater._spawn = spawn  # type: ignore[method-assign]
    updater.launch_apply(script, log_path=log_file, run_id="abc123", wait_seconds=1.0)


def test_launch_apply_reports_when_helper_never_starts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    updater = make_updater(tmp_path)
    script = tmp_path / "apply-update.ps1"
    script.write_text("Write-Output hi", encoding="utf-8")
    log_file = tmp_path / "apply.log"
    monkeypatch.setattr(updater_module, "powershell_candidates", lambda: ["C:/fake/powershell.exe"])
    updater._spawn = lambda argv, *, flags, cwd: None  # type: ignore[method-assign]
    with pytest.raises(UpdateError) as caught:
        updater.launch_apply(script, log_path=log_file, run_id="abc123", wait_seconds=0.2)
    assert caught.value.code == "UPDATE_LAUNCH_FAILED"


def test_installable_gate_requires_frozen_build_and_registered_dir(tmp_path: Path, monkeypatch) -> None:
    from app import updater as updater_module

    updater = AppUpdater(current_version="0.7.1", download_dir=tmp_path / "updates")

    monkeypatch.setattr(updater_module.paths, "is_frozen", lambda: False)
    ok, reason = updater.installable()
    assert ok is False
    assert "源码" in reason

    monkeypatch.setattr(updater_module.paths, "is_frozen", lambda: True)
    monkeypatch.setattr(updater_module, "_registered_install_dir", lambda: "")
    ok, reason = updater.installable()
    assert ok is False
    assert "免安装" in reason

    install_dir = tmp_path / "install"
    install_dir.mkdir()
    (install_dir / "TelaDirector.exe").write_bytes(b"exe")
    monkeypatch.setattr(updater_module, "_registered_install_dir", lambda: str(install_dir))
    monkeypatch.setattr(updater_module.paths, "install_root", lambda: install_dir)
    ok, reason = updater.installable()
    assert ok is True, reason

    other = tmp_path / "other"
    other.mkdir()
    monkeypatch.setattr(updater_module, "_registered_install_dir", lambda: str(other))
    ok, reason = updater.installable()
    assert ok is False
    assert "不一致" in reason

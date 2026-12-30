from __future__ import annotations

from pathlib import Path

from app import paths


ROOT = Path(__file__).resolve().parents[1]


def test_packaging_metadata_uses_tela_director_names() -> None:
    assert paths.APP_NAME == "TelaDirector"
    assert paths.APP_TITLE == "TelaDirector"
    assert paths.APP_EXE == "TelaDirector.exe"
    assert paths.PREVIOUS_EXE == "TelaDesktop.exe"
    assert paths.APP_ID == "TelaStudio"
    assert (ROOT / "TelaDirector.spec").is_file()
    assert not (ROOT / "TelaDesktop.spec").exists()
    assert (ROOT / "installer" / "TelaDirector.exe.config").is_file()
    assert not (ROOT / "installer" / "TelaDesktop.exe.config").exists()

    spec = (ROOT / "TelaDirector.spec").read_text(encoding="utf-8")
    assert 'name="TelaDirector"' in spec
    version_info = (ROOT / "installer" / "version_info.txt").read_text(encoding="utf-8")
    assert "TelaDirector.exe" in version_info
    assert "TelaDirector" in version_info


def test_installer_migrates_old_name_without_changing_registry_identity() -> None:
    installer = (ROOT / "installer" / "installer.nsi").read_text(encoding="utf-8-sig")
    assert '!define APP_NAME       "TelaDirector"' in installer
    assert '!define APP_ID         "TelaStudio"' in installer
    assert '!define APP_EXE        "TelaDirector.exe"' in installer
    assert '!define PREVIOUS_APP_EXE  "TelaDesktop.exe"' in installer
    assert 'InstallDirRegKey HKCU "${APP_KEY}" "InstallDir"' in installer
    assert 'OutFile "..\\dist\\TelaDirector-Setup-${APP_VERSION}.exe"' in installer
    assert "Function .onInstSuccess" in installer
    assert 'Exec \'"$INSTDIR\\${APP_EXE}"\'' in installer
    assert 'StrCmp $PreviousAppInstalled "1" 0 td_inst_success_done' in installer
    assert 'IfFileExists "$INSTDIR\\${PREVIOUS_APP_EXE}" td_previous_app_found' in installer
    assert 'ReadRegStr $INSTDIR HKCU "${APP_KEY}" "InstallDir"' in installer
    assert '"$INSTDIR\\Uninstall.exe"' in installer
    assert '"$INSTDIR\\Uninstall.exe" /S' in installer
    assert '_?=$INSTDIR' not in installer


def test_build_script_outputs_tela_director_but_cleans_previous_dist() -> None:
    build = (ROOT / "build.ps1").read_text(encoding="utf-8-sig")
    assert '"TelaDirector"' in build
    assert '"TelaDirector.exe"' in build
    assert 'Join-Path $Dist "TelaDesktop"' in build

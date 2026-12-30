; TelaDirector —— NSIS 安装脚本
;
; 用法（由 build.ps1 调用）：
;   makensis /DAPP_VERSION=0.21.0 /DAPP_VERSION4=0.21.0.0 installer.nsi
;
; 说明：
;   - 新安装默认装到 %LOCALAPPDATA%\TelaDirector；APP_ID 仍为 TelaStudio（稳定升级身份）；
;     TelaDesktop 老用户由 InstallDirRegKey 沿用原目录，不迁移/丢失 config/jobs/library/logs；
;   - 安装前检测 WebView2 Runtime；缺失时尝试运行 assets 下的离线安装包，
;     没有离线包则提示用户下载（应用仍可用 --browser 模式启动）；
;   - 若 build\payload\engines\tela 存在，则提供“内置 tela 引擎”可选组件；
;   - 卸载时询问是否保留配置/任务/作品索引/日志；模型、输出、缓存永不删除。

Unicode true
SetCompressor /SOLID lzma
SetCompressorDictSize 64
RequestExecutionLevel user

!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "WinVer.nsh"
!include "x64.nsh"

; ---------- 版本回退（直接调用 makensis 时） ----------
!ifndef APP_VERSION
  !define APP_VERSION "0.21.0"
!endif
!ifndef APP_VERSION4
  !define APP_VERSION4 "0.21.0.0"
!endif

; ---------- 基本信息 ----------
!define APP_NAME       "TelaDirector"
!define APP_ID         "TelaStudio"
!define APP_PUBLISHER  "TelaDirector Project"
!define APP_EXE        "TelaDirector.exe"
!define PREVIOUS_APP_EXE  "TelaDesktop.exe"
!define PREVIOUS_APP_NAME "Tela Desktop"
; Historical TelaStudio binary/shortcut names, removed on install and uninstall
; so upgrades from versions predating TelaDesktop do not leave stale shortcuts.
!define LEGACY_EXE     "TelaStudio.exe"
!define LEGACY_NAME    "Tela Studio"
!define UNINST_KEY     "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_ID}"
!define APP_KEY        "Software\${APP_ID}"
!define WEBVIEW2_KEY   "Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
!define WEBVIEW2_URL   "https://developer.microsoft.com/microsoft-edge/webview2/"

; Set only for a one-time upgrade from an older executable name. New-version
; self-updates are relaunched by their own update helper and must not double-start.
Var PreviousAppInstalled

; 资源目录（相对于 installer\installer.nsi）
!define ASSETS         "assets"

Name "${APP_NAME} ${APP_VERSION}"
BrandingText "${APP_NAME} ${APP_VERSION}"
OutFile "..\dist\TelaDirector-Setup-${APP_VERSION}.exe"
InstallDir "$LOCALAPPDATA\TelaDirector"
InstallDirRegKey HKCU "${APP_KEY}" "InstallDir"
ShowInstDetails show
ShowUninstDetails show

VIProductVersion "${APP_VERSION4}"
VIAddVersionKey /LANG=2052 "ProductName"     "${APP_NAME}"
VIAddVersionKey /LANG=2052 "FileDescription" "${APP_NAME} 安装程序"
VIAddVersionKey /LANG=2052 "FileVersion"     "${APP_VERSION}"
VIAddVersionKey /LANG=2052 "ProductVersion"  "${APP_VERSION}"
VIAddVersionKey /LANG=2052 "CompanyName"     "${APP_PUBLISHER}"
VIAddVersionKey /LANG=2052 "LegalCopyright"  "© ${APP_PUBLISHER}"

; ---------- 界面 ----------
!define MUI_ABORTWARNING
!define MUI_ICON   "icon.ico"
!define MUI_UNICON "icon.ico"

!define MUI_WELCOMEPAGE_TITLE "欢迎安装 ${APP_NAME}"
!define MUI_WELCOMEPAGE_TEXT "本向导将引导您完成 ${APP_NAME} ${APP_VERSION} 的安装。$\r$\n$\r$\n${APP_NAME} 是 tela 推理引擎的桌面工作台，安装完成后会自动检测显卡、CUDA 与引擎状态。$\r$\n$\r$\n点击“下一步”继续。"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "LICENSE.txt"

!define MUI_DIRECTORYPAGE_TEXT_TOP "安装程序将把 ${APP_NAME} 安装到下面的文件夹。若要安装到其他位置，点击“浏览”选择，或直接输入路径。"
!define MUI_DIRECTORYPAGE_TEXT_DESTINATION "目标文件夹"
!define MUI_DIRECTORYPAGE_VARIABLE $INSTDIR
!insertmacro MUI_PAGE_DIRECTORY

!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES

!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "立即运行 ${APP_NAME}"
!define MUI_FINISHPAGE_SHOWREADME "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_SHOWREADME_TEXT "创建桌面快捷方式"
!define MUI_FINISHPAGE_SHOWREADME_FUNCTION CreateDesktopShortcut
!define MUI_FINISHPAGE_TEXT "${APP_NAME} 已安装到：$\r$\n$INSTDIR$\r$\n$\r$\n首次运行时，程序会检测显卡与 CUDA 版本；未内置引擎时可在“设置 → 引擎”中一键下载。"
!define MUI_FINISHPAGE_TEXT_LARGE
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH

!insertmacro MUI_LANGUAGE "SimpChinese"
!insertmacro MUI_LANGUAGE "English"

; ---------- 结束页回调：创建桌面快捷方式 ----------
Function CreateDesktopShortcut
  CreateShortCut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0 SW_SHOWNORMAL "" "启动 ${APP_NAME}"
FunctionEnd

; ---------- WebView2 Runtime 检测 ----------
Function EnsureWebView2
  ; 常见三处注册位置：系统级 32/64 位与用户级
  ReadRegStr $0 HKLM "SOFTWARE\WOW6432Node\${WEBVIEW2_KEY}" "pv"
  ${If} $0 == ""
  ${OrIf} $0 == "0.0.0.0"
    ReadRegStr $0 HKLM "SOFTWARE\${WEBVIEW2_KEY}" "pv"
  ${EndIf}
  ${If} $0 == ""
  ${OrIf} $0 == "0.0.0.0"
    ReadRegStr $0 HKCU "Software\${WEBVIEW2_KEY}" "pv"
  ${EndIf}

  ${If} $0 != ""
  ${AndIf} $0 != "0.0.0.0"
    DetailPrint "WebView2 Runtime 已安装：$0"
    Return
  ${EndIf}

  DetailPrint "未检测到 WebView2 Runtime"

!if /FileExists "${ASSETS}\MicrosoftEdgeWebView2Setup.exe"
  ; 离线安装包从安装器资源中解出到临时目录，再静默运行
  InitPluginsDir
  File /oname=$PLUGINSDIR\MicrosoftEdgeWebView2Setup.exe "${ASSETS}\MicrosoftEdgeWebView2Setup.exe"
!endif

  ; 静默安装不能弹窗：有离线包就自动装，没有就交给应用以浏览器模式启动
  ${If} ${Silent}
!if /FileExists "${ASSETS}\MicrosoftEdgeWebView2Setup.exe"
    DetailPrint "静默安装 WebView2 Runtime…"
    ExecWait '"$PLUGINSDIR\MicrosoftEdgeWebView2Setup.exe" /silent /install' $1
!endif
    Return
  ${EndIf}

!if /FileExists "${ASSETS}\MicrosoftEdgeWebView2Setup.exe"
  MessageBox MB_ICONINFORMATION|MB_OKCANCEL \
    "未检测到 Microsoft Edge WebView2 Runtime。$\r$\n$\r$\n${APP_NAME} 使用 WebView2 显示界面。$\r$\n现在安装内置的 WebView2 Runtime 吗？" \
    IDOK install_webview IDCANCEL skip_webview

  install_webview:
    DetailPrint "正在安装 WebView2 Runtime…"
    ExecWait '"$PLUGINSDIR\MicrosoftEdgeWebView2Setup.exe" /silent /install' $1
    ${If} $1 != 0
      MessageBox MB_ICONEXCLAMATION|MB_OK "WebView2 Runtime 安装未成功（退出码 $1）。$\r$\n$\r$\n应用仍可用浏览器模式（--browser）启动。"
    ${EndIf}
    Return

  skip_webview:
    Return
!else
  MessageBox MB_ICONEXCLAMATION|MB_YESNO \
    "未检测到 Microsoft Edge WebView2 Runtime。$\r$\n$\r$\n${APP_NAME} 需要它来显示界面；缺失时可改用浏览器模式启动。$\r$\n$\r$\n是否现在打开 WebView2 下载页面？" \
    IDYES open_webview IDNO done_webview

  open_webview:
    ExecShell "open" "${WEBVIEW2_URL}"
  done_webview:
    Return
!endif
FunctionEnd

; ---------- 组件说明 ----------
LangString DESC_SecCore     ${LANG_SIMPCHINESE} "应用程序、内置 Python 运行时与卸载程序（必需）。"
LangString DESC_SecEngine   ${LANG_SIMPCHINESE} "随安装包附带的 tela 推理引擎；取消后可在应用内下载。"
LangString DESC_SecShortcut ${LANG_SIMPCHINESE} "在开始菜单中创建程序与卸载入口。"
LangString DESC_SecCore     ${LANG_ENGLISH} "Application, bundled Python runtime and uninstaller (required)."
LangString DESC_SecEngine   ${LANG_ENGLISH} "Bundled tela inference engine; skip to download it later in the app."
LangString DESC_SecShortcut ${LANG_ENGLISH} "Create Start Menu entries for the app and uninstaller."

; ---------- 安装组件 ----------
Section "核心文件 (必需)" SecCore
  SectionIn RO
  SetOutPath "$INSTDIR"
  SetOverwrite on

  StrCpy $PreviousAppInstalled "0"
  IfFileExists "$INSTDIR\${PREVIOUS_APP_EXE}" td_previous_app_found
  IfFileExists "$INSTDIR\${LEGACY_EXE}" td_previous_app_found
  Goto td_previous_app_checked
td_previous_app_found:
  StrCpy $PreviousAppInstalled "1"
td_previous_app_checked:

  ; 停止旧版进程，防止原地升级时旧 exe / log 文件被占用。
  ExecWait '"$SYSDIR\taskkill.exe" /F /IM ${PREVIOUS_APP_EXE} /T' $0
  ExecWait '"$SYSDIR\taskkill.exe" /F /IM ${APP_EXE} /T' $0
  ExecWait '"$SYSDIR\taskkill.exe" /F /IM ${LEGACY_EXE} /T' $0

  ; 应用本体（PyInstaller onedir 输出）
  File /r "..\dist\TelaDirector\*.*"

  ; 删除前一代 TelaDesktop 文件与快捷方式；保留 TelaStudio 注册表升级身份和用户数据。
  Delete "$INSTDIR\${PREVIOUS_APP_EXE}"
  Delete "$INSTDIR\TelaDesktop.exe.config"
  Delete "$DESKTOP\${PREVIOUS_APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${PREVIOUS_APP_NAME}\${PREVIOUS_APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${PREVIOUS_APP_NAME}\卸载 ${PREVIOUS_APP_NAME}.lnk"
  RMDir "$SMPROGRAMS\${PREVIOUS_APP_NAME}"

  ; 清理更早 Tela Studio 版本遗留的文件与快捷方式。
  Delete "$INSTDIR\${LEGACY_EXE}"
  Delete "$DESKTOP\${LEGACY_NAME}.lnk"
  Delete "$SMPROGRAMS\${LEGACY_NAME}\${LEGACY_NAME}.lnk"
  Delete "$SMPROGRAMS\${LEGACY_NAME}\卸载 ${LEGACY_NAME}.lnk"
  RMDir "$SMPROGRAMS\${LEGACY_NAME}"

  ; 卸载信息
  SetOutPath "$INSTDIR"
  WriteRegStr HKCU "${APP_KEY}" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "${APP_KEY}" "Version" "${APP_VERSION}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "${APP_NAME}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKCU "${UNINST_KEY}" "Publisher" "${APP_PUBLISHER}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE}"
  ; The uninstaller reads this key in un.onInit after NSIS relocates itself to %TEMP%.
  WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${UNINST_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegStr HKCU "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoRepair" 1

  WriteUninstaller "$INSTDIR\Uninstall.exe"

  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  IntFmt $0 "0x%08X" $0
  WriteRegDWORD HKCU "${UNINST_KEY}" "EstimatedSize" "$0"
SectionEnd

; 内置引擎：仅当 build\payload\engines\tela 存在时编译进安装包
!if /FileExists "..\build\payload\engines\tela"
Section "内置 tela 引擎" SecEngine
  SetOutPath "$INSTDIR\engines\tela"
  File /r "..\build\payload\engines\tela\*.*"
SectionEnd
!endif

Section "开始菜单快捷方式" SecShortcut
  CreateDirectory "$SMPROGRAMS\${APP_NAME}"
  CreateShortCut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0
  CreateShortCut "$SMPROGRAMS\${APP_NAME}\卸载 ${APP_NAME}.lnk" "$INSTDIR\Uninstall.exe" "" "$INSTDIR\Uninstall.exe" 0
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecCore}     $(DESC_SecCore)
!if /FileExists "..\build\payload\engines\tela"
  !insertmacro MUI_DESCRIPTION_TEXT ${SecEngine}   $(DESC_SecEngine)
!endif
  !insertmacro MUI_DESCRIPTION_TEXT ${SecShortcut} $(DESC_SecShortcut)
!insertmacro MUI_FUNCTION_DESCRIPTION_END

; ---------- 初始化 ----------
Function .onInit
  ${IfNot} ${AtLeastWin10}
    MessageBox MB_ICONSTOP "本程序需要 Windows 10 或更高版本。"
    Abort
  ${EndIf}

  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "本程序仅支持 64 位 Windows。"
    Abort
  ${EndIf}

  ; 已安装则沿用原目录；命令行 /D= 优先
  ${GetParameters} $R0
  ${GetOptions} $R0 "/D=" $R1
  ${If} ${Errors}
    ReadRegStr $0 HKCU "${APP_KEY}" "InstallDir"
    ${If} $0 != ""
      StrCpy $INSTDIR $0
    ${EndIf}
  ${Else}
    StrCpy $INSTDIR $R1
  ${EndIf}

  ; WebView2 检测放在组件选择之前，避免装完才发现不能开窗
  Call EnsureWebView2
FunctionEnd

; 目录页离开前校验
Function .onVerifyInstDir
  ${GetRoot} $INSTDIR $0
  ${If} $INSTDIR == $0
    Abort
  ${EndIf}
  ${If} $INSTDIR == ""
    Abort
  ${EndIf}
FunctionEnd

; Silent installs are used by the in-app updater. On the one-time rename,
; the old updater may still try to relaunch TelaDesktop.exe after this installer
; removes it, so launch the new executable from the installer itself.
Function .onInstSuccess
  IfSilent td_inst_success_silent td_inst_success_done
td_inst_success_silent:
  StrCmp $PreviousAppInstalled "1" 0 td_inst_success_done
  Exec '"$INSTDIR\${APP_EXE}"'
td_inst_success_done:
FunctionEnd

; ---------- 卸载 ----------
Section "Uninstall"
  ; 结束新版本及两个历史命名版本的进程。
  ExecWait '"$SYSDIR\taskkill.exe" /F /IM ${APP_EXE} /T' $0
  ExecWait '"$SYSDIR\taskkill.exe" /F /IM ${PREVIOUS_APP_EXE} /T' $0
  ExecWait '"$SYSDIR\taskkill.exe" /F /IM ${LEGACY_EXE} /T' $0

  ; 快捷方式
  Delete "$DESKTOP\${APP_NAME}.lnk"
  Delete "$DESKTOP\${PREVIOUS_APP_NAME}.lnk"
  Delete "$DESKTOP\${LEGACY_NAME}.lnk"
  Delete "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${APP_NAME}\卸载 ${APP_NAME}.lnk"
  RMDir "$SMPROGRAMS\${APP_NAME}"
  Delete "$SMPROGRAMS\${PREVIOUS_APP_NAME}\${PREVIOUS_APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${PREVIOUS_APP_NAME}\卸载 ${PREVIOUS_APP_NAME}.lnk"
  RMDir "$SMPROGRAMS\${PREVIOUS_APP_NAME}"
  Delete "$SMPROGRAMS\${LEGACY_NAME}\${LEGACY_NAME}.lnk"
  Delete "$SMPROGRAMS\${LEGACY_NAME}\卸载 ${LEGACY_NAME}.lnk"
  RMDir "$SMPROGRAMS\${LEGACY_NAME}"

  ; 配置/任务/作品索引/日志是用户数据，询问是否保留。
  ; 引擎与 webview 数据默认删除；模型、输出、缓存不在安装目录内，永不删除。
  ; 静默卸载（/S）没有交互机会，默认保留用户数据，避免自动化卸载误删。
  IfSilent keep_data

  MessageBox MB_ICONQUESTION|MB_YESNO \
    "是否保留配置、任务、作品索引与日志？$\r$\n$\r$\n选择“是”将保留这些数据，便于重装后继续使用。$\r$\n选择“否”将一并删除（模型、输出、缓存始终保留）。" \
    IDYES keep_data IDNO remove_all

  remove_all:
    RMDir /r "$INSTDIR"
    Goto cleanup_reg

  keep_data:
    ; 先删应用本体与引擎/WebView/托管工具，再保留用户数据目录。
    RMDir /r "$INSTDIR\_internal"
    RMDir /r "$INSTDIR\engines"
    RMDir /r "$INSTDIR\webview"
    ; llama.cpp / FFmpeg 是应用托管下载的二进制，可重新安装；配置/任务/作品/日志保留。
    RMDir /r "$INSTDIR\tools"
    ; Windows may briefly retain an image-file handle after taskkill (e.g. child
    ; shutdown/antivirus scanning). Retry before finishing the data-preserving uninstall.
    StrCpy $0 0
td_delete_app_exe:
    Delete "$INSTDIR\${APP_EXE}"
    IfFileExists "$INSTDIR\${APP_EXE}" 0 td_delete_app_exe_done
    IntOp $0 $0 + 1
    IntCmp $0 20 td_delete_app_exe_done td_delete_app_exe_wait td_delete_app_exe_done
td_delete_app_exe_wait:
    Sleep 500
    Goto td_delete_app_exe
td_delete_app_exe_done:
    Delete "$INSTDIR\${PREVIOUS_APP_EXE}"
    Delete "$INSTDIR\TelaDesktop.exe.config"
    Delete "$INSTDIR\${LEGACY_EXE}"
    Delete "$INSTDIR\Uninstall.exe"
    ; 没有需要保留的数据时顺手删掉空目录。
    RMDir "$INSTDIR"
    Goto cleanup_reg

  cleanup_reg:
    DeleteRegKey HKCU "${UNINST_KEY}"
    DeleteRegKey HKCU "${APP_KEY}"
SectionEnd

Function un.onInit
  ; NSIS runs a temporary copy of the uninstaller. Restore the real install root
  ; from the stable registry identity before any Delete/RMDir instruction executes.
  ReadRegStr $INSTDIR HKCU "${APP_KEY}" "InstallDir"
  StrCmp $INSTDIR "" un_missing_install_dir
  Goto un_have_install_dir
un_missing_install_dir:
  IfSilent un_abort_missing_install_dir
  MessageBox MB_ICONSTOP "无法读取安装目录，已取消卸载以避免误删其他目录。"
un_abort_missing_install_dir:
  Abort
un_have_install_dir:
  ; 静默卸载（/S）不弹确认框
  IfSilent +3
  MessageBox MB_ICONQUESTION|MB_YESNO "确定要卸载 ${APP_NAME} 吗？" IDYES +2
    Abort
FunctionEnd

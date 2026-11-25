Unicode true
Target amd64-unicode

!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "nsDialogs.nsh"

!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\LeafCheck"
!include "install-info.nsh"
Name "LeafCheck"
OutFile "LeafCheck-Setup-${APP_VERSION}.exe"
InstallDir "$LOCALAPPDATA\Programs\LeafCheck"
RequestExecutionLevel user
SetCompressor /SOLID lzma
SetCompressorDictSize 32
ShowInstDetails nevershow
ShowUninstDetails nevershow
VIProductVersion "${WINDOWS_VERSION}"
VIAddVersionKey /LANG=1042 "ProductName" "LeafCheck"
VIAddVersionKey /LANG=1042 "ProductVersion" "${APP_VERSION}"
VIAddVersionKey /LANG=1042 "FileDescription" "LeafCheck 설치 프로그램"
VIAddVersionKey /LANG=1042 "FileVersion" "${APP_VERSION}"

Var Scope
Var Relaunched
Var CurrentChoice
Var AllChoice
Var PreviousDir
Var PreviousVersion
Var PreviousPayload
Var Payload
Var PayloadName
Var PayloadOwned
Var FailurePath
Var FailureDetail
Var DesktopCreated
Var MenuCreated
Var DesktopBackup
Var MenuBackup
Var LauncherCreated
Var UninstallerCreated
Var RegistryChanged

!define MUI_ICON "leafcheck.ico"
!define MUI_UNICON "leafcheck.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "LeafCheck 설치"
!define MUI_WELCOMEPAGE_TEXT "LeafCheck를 설치합니다. 설치를 마치면 바탕화면과 시작 메뉴에서 앱을 열 수 있습니다."
!insertmacro MUI_PAGE_WELCOME
Page custom ScopeCreate ScopeLeave
!define MUI_PAGE_CUSTOMFUNCTION_LEAVE DirectoryLeave
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "LeafCheck 설치 완료"
!define MUI_FINISHPAGE_TEXT "바탕화면 또는 시작 메뉴의 LeafCheck 아이콘을 눌러 앱을 시작하세요."
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Korean"

Function .onInit
  SetRegView 64
  StrCpy $Scope "current"
  StrCpy $Relaunched "no"
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/ALLUSERS" $1
  ${IfNot} ${Errors}
    System::Call 'shell32::IsUserAnAdmin() i .r0'
    ${If} $0 == 0
      MessageBox MB_ICONSTOP "모든 사용자용 설치에는 관리자 승인이 필요합니다." /SD IDOK
      Abort
    ${EndIf}
    StrCpy $Scope "all"
    StrCpy $Relaunched "yes"
  ${EndIf}
  Call SetInstallScope
FunctionEnd

Function SetInstallScope
  ${If} $Scope == "all"
    SetShellVarContext all
    StrCpy $INSTDIR "$PROGRAMFILES64\LeafCheck"
  ${Else}
    SetShellVarContext current
    StrCpy $INSTDIR "$LOCALAPPDATA\Programs\LeafCheck"
  ${EndIf}
  ReadRegStr $PreviousDir SHCTX "${UNINSTALL_KEY}" "InstallLocation"
  ${If} $PreviousDir != ""
    System::Call 'kernel32::GetFileAttributesW(w "$PreviousDir\LeafCheck.exe") i.r0 ?e'
    Pop $1
    ; Only a missing file/path makes the record stale. Keep it if the
    ; old location cannot be checked because of an access or drive error.
    ${If} $0 == -1
    ${AndIf} $1 == 2
      StrCpy $PreviousDir ""
    ${ElseIf} $0 == -1
    ${AndIf} $1 == 3
      StrCpy $PreviousDir ""
    ${Else}
      StrCpy $INSTDIR "$PreviousDir"
    ${EndIf}
  ${EndIf}
FunctionEnd

Function ScopeCreate
  ${If} $Relaunched == "yes"
    Abort
  ${EndIf}
  !insertmacro MUI_HEADER_TEXT "설치 대상 선택" "누가 LeafCheck를 사용할지 선택하세요."
  nsDialogs::Create 1018
  Pop $0
  ${If} $0 == error
    Abort
  ${EndIf}
  ${NSD_CreateRadioButton} 0 12u 100% 18u "현재 Windows 사용자만"
  Pop $CurrentChoice
  ${NSD_CreateLabel} 12u 32u 90% 24u "현재 계정의 바탕화면과 시작 메뉴에 추가합니다. 관리자 권한이 필요하지 않습니다."
  Pop $0
  ${NSD_CreateRadioButton} 0 65u 100% 18u "이 컴퓨터의 모든 사용자"
  Pop $AllChoice
  ${NSD_CreateLabel} 12u 85u 90% 24u "모든 계정에서 사용할 수 있습니다. Windows의 관리자 승인이 필요합니다."
  Pop $0
  ${If} $Scope == "all"
    ${NSD_Check} $AllChoice
  ${Else}
    ${NSD_Check} $CurrentChoice
  ${EndIf}
  nsDialogs::Show
FunctionEnd

Function ScopeLeave
  ${NSD_GetState} $AllChoice $0
  ${If} $0 == ${BST_CHECKED}
    System::Call 'shell32::IsUserAnAdmin() i .r0'
    ${If} $0 == 0
      ClearErrors
      ExecShell "runas" "$EXEPATH" "/ALLUSERS"
      ${If} ${Errors}
        MessageBox MB_ICONINFORMATION "관리자 승인이 완료되지 않았습니다. 설치 대상을 다시 선택하세요."
        Abort
      ${EndIf}
      Quit
    ${EndIf}
    ${If} $Scope != "all"
      StrCpy $Scope "all"
      Call SetInstallScope
    ${EndIf}
  ${ElseIf} $Scope != "current"
    StrCpy $Scope "current"
    Call SetInstallScope
  ${EndIf}
FunctionEnd

Function DirectoryLeave
  ${If} $PreviousDir != ""
    ${If} $INSTDIR != $PreviousDir
      MessageBox MB_ICONINFORMATION "기존 설치 위치는 $PreviousDir 입니다.$\r$\n위치를 바꾸려면 먼저 기존 LeafCheck를 제거하세요."
      Abort
    ${EndIf}
    Return
  ${EndIf}
  ${If} ${FileExists} "$INSTDIR\*.*"
    FindFirst $0 $1 "$INSTDIR\*"
    ${While} $1 != ""
      ${If} $1 != "."
      ${AndIf} $1 != ".."
        FindClose $0
        MessageBox MB_ICONEXCLAMATION "LeafCheck를 설치할 새 폴더 또는 빈 폴더를 선택하세요."
        Abort
      ${EndIf}
      FindNext $0 $1
    ${EndWhile}
    FindClose $0
  ${EndIf}
FunctionEnd

!macro EnsureAppClosed
  ${Do}
    System::Call 'kernel32::OpenMutexW(i 0x00100000, i 0, w "Local\LeafCheck.Running") p .r0'
    ${If} $0 == 0
      ${ExitDo}
    ${EndIf}
    System::Call 'kernel32::CloseHandle(p r0)'
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "LeafCheck 창을 닫은 뒤 다시 시도하세요. 창이 보이지 않으면 작업 관리자에서 LeafCheck를 종료하세요." /SD IDCANCEL IDRETRY +2
    Abort
  ${Loop}
!macroend

!macro LockSetup
  System::Call 'kernel32::CreateMutexW(p 0, i 0, w "Global\LeafCheck.Setup") p.r0 ?e'
  Pop $1
  ${If} $0 == 0
  ${OrIf} $1 == 183
    MessageBox MB_ICONEXCLAMATION "다른 LeafCheck 설치 또는 제거가 진행 중입니다. 완료된 뒤 다시 실행하세요." /SD IDOK
    SetErrorLevel 1
    Abort
  ${EndIf}
  ; Keep the handle until this installer process exits.
!macroend

!macro MoveToRoot File
  StrCpy $FailurePath "$INSTDIR\${File}"
  System::Call 'kernel32::MoveFileExW(w "$Payload\${File}", w "$FailurePath", i 9) i.r0'
  StrCmp $0 0 InstallFailed
!macroend

!macro InstallShortcut Folder Changed Backup
  StrCpy $FailurePath "${Folder}\LeafCheck.lnk"
  ${If} $PreviousDir == ""
  ${OrIfNot} ${FileExists} "$FailurePath"
    ${If} ${FileExists} "$FailurePath"
      ; Back up the old shortcut next to itself so moving it works even
      ; with the app and Desktop on different drives.
      System::Call 'kernel32::GetFileAttributesW(w "$FailurePath") i.r0'
      IntOp $0 $0 & 0x10
      StrCmp $0 0 +2
      Goto InstallFailed
      GetTempFileName ${Backup} "${Folder}"
      IfErrors InstallFailed
      System::Call 'kernel32::MoveFileExW(w "$FailurePath", w "${Backup}", i 9) i.r0'
      ${If} $0 == 0
        Delete "${Backup}"
        StrCpy ${Backup} ""
        Goto InstallFailed
      ${EndIf}
    ${EndIf}
    StrCpy ${Changed} "yes"
    CreateShortCut "$FailurePath" "$INSTDIR\LeafCheck.exe"
    IfErrors InstallFailed
  ${EndIf}
!macroend

!macro RestoreShortcut Folder Changed Backup
  ${If} ${Changed} == "yes"
    ${If} ${Backup} == ""
      Delete "${Folder}\LeafCheck.lnk"
    ${Else}
      System::Call 'kernel32::MoveFileExW(w "${Backup}", w "${Folder}\LeafCheck.lnk", i 9) i.r0'
    ${EndIf}
  ${EndIf}
!macroend

Function ReadCurrentPayload
  StrCpy $PreviousPayload "$INSTDIR"
  ClearErrors
  FileOpen $0 "$INSTDIR\.leafcheck-current" r
  IfErrors read_done
  FileRead $0 $1
  FileClose $0
  StrCpy $2 $1 4
  StrCmp $2 "app-" 0 read_done
  System::Call 'shlwapi::PathIsFileSpecW(w r1) i.r0'
  StrCmp $0 0 read_done
  IfFileExists "$INSTDIR\$1\.leafcheck-payload" 0 read_done
  StrCpy $PreviousPayload "$INSTDIR\$1"
read_done:
FunctionEnd

Section "LeafCheck"
  !insertmacro LockSetup
  Call DirectoryLeave
  !insertmacro EnsureAppClosed
  Call ReadCurrentPayload
  ReadRegStr $PreviousVersion SHCTX "${UNINSTALL_KEY}" "DisplayVersion"

  StrCpy $FailureDetail "선택한 경로에 쓸 수 없습니다. 사용 중인 파일을 닫거나 쓰기 권한을 확인하세요."
  StrCpy $FailurePath "$INSTDIR"
  ClearErrors
  CreateDirectory "$INSTDIR"
  IfErrors InstallFailed
new_payload:
  GetTempFileName $0 "$INSTDIR"
  IfErrors InstallFailed
  ${GetBaseName} "$0" $PayloadName
  StrCpy $PayloadName "app-$PayloadName"
  Delete "$0"
  ClearErrors
  IfFileExists "$INSTDIR\$PayloadName" new_payload
  StrCpy $Payload "$INSTDIR\$PayloadName"
  StrCpy $FailurePath "$Payload"
  System::Call 'kernel32::CreateDirectoryW(w "$Payload", p 0) i.r0'
  StrCmp $0 0 InstallFailed
  StrCpy $PayloadOwned "yes"
  StrLen $0 $Payload
  IntOp $0 $0 + ${PAYLOAD_MAX_PATH}
  ${If} $0 >= 259
    StrCpy $FailureDetail "설치 폴더 경로가 너무 깁니다. 더 짧은 위치에 다시 설치하세요."
    Goto InstallFailed
  ${EndIf}

  SetOverwrite try
  !include "install-files.nsh"

  StrCpy $FailurePath "$Payload\.leafcheck-payload"
  FileOpen $0 "$FailurePath" w
  IfErrors InstallFailed
  FileWrite $0 "${APP_VERSION}"
  FileClose $0
  IfErrors InstallFailed
  StrCpy $FailurePath "$Payload\.leafcheck-current"
  FileOpen $0 "$FailurePath" w
  IfErrors InstallFailed
  FileWrite $0 "$PayloadName"
  FileClose $0
  IfErrors InstallFailed
  StrCpy $FailurePath "$Payload\Uninstall.exe"
  WriteUninstaller "$FailurePath"
  IfErrors InstallFailed

  !insertmacro MoveToRoot "LeafCheck.exe"
  StrCpy $LauncherCreated "yes"
  !insertmacro MoveToRoot "Uninstall.exe"
  StrCpy $UninstallerCreated "yes"

  StrCpy $FailurePath "$INSTDIR"
  SetOutPath "$INSTDIR"
  IfErrors InstallFailed
  !insertmacro InstallShortcut "$DESKTOP" $DesktopCreated $DesktopBackup
  StrCpy $FailurePath "$SMPROGRAMS\LeafCheck"
  CreateDirectory "$FailurePath"
  IfErrors InstallFailed
  !insertmacro InstallShortcut "$SMPROGRAMS\LeafCheck" $MenuCreated $MenuBackup

  StrCpy $FailurePath "Windows 설치된 앱 목록 (LeafCheck)"
  StrCpy $RegistryChanged "yes"
  WriteRegStr SHCTX "${UNINSTALL_KEY}" "DisplayName" "LeafCheck"
  WriteRegStr SHCTX "${UNINSTALL_KEY}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr SHCTX "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\LeafCheck.exe"
  WriteRegStr SHCTX "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr SHCTX "${UNINSTALL_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr SHCTX "${UNINSTALL_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD SHCTX "${UNINSTALL_KEY}" "NoModify" 1
  WriteRegDWORD SHCTX "${UNINSTALL_KEY}" "NoRepair" 1
  IfErrors InstallFailed

  ; Atomically switch the stable desktop shortcut to the fully staged runtime.
  !insertmacro MoveToRoot ".leafcheck-current"
  ${If} $DesktopBackup != ""
    Delete "$DesktopBackup"
  ${EndIf}
  ${If} $MenuBackup != ""
    Delete "$MenuBackup"
  ${EndIf}
  ${If} $PreviousDir != ""
    StrCpy $Payload "$PreviousPayload"
    Call RemoveOldPayload
    ClearErrors
  ${EndIf}
  Goto InstallDone

InstallFailed:
  SetOutPath "$TEMP"
  !insertmacro RestoreShortcut "$DESKTOP" $DesktopCreated $DesktopBackup
  !insertmacro RestoreShortcut "$SMPROGRAMS\LeafCheck" $MenuCreated $MenuBackup
  ${If} $MenuCreated == "yes"
    RMDir "$SMPROGRAMS\LeafCheck"
  ${EndIf}
  ${If} $RegistryChanged == "yes"
    ${If} $PreviousDir == ""
      DeleteRegKey SHCTX "${UNINSTALL_KEY}"
    ${Else}
      WriteRegStr SHCTX "${UNINSTALL_KEY}" "DisplayVersion" "$PreviousVersion"
    ${EndIf}
  ${EndIf}
  ${If} $PayloadOwned == "yes"
    RMDir /r "$Payload"
  ${EndIf}
  ${If} $PreviousDir == ""
    ${If} $LauncherCreated == "yes"
      Delete "$INSTDIR\LeafCheck.exe"
    ${EndIf}
    ${If} $UninstallerCreated == "yes"
      Delete "$INSTDIR\Uninstall.exe"
    ${EndIf}
    RMDir "$INSTDIR"
  ${EndIf}
  MessageBox MB_ICONSTOP "LeafCheck 설치를 완료하지 못했습니다.$\r$\n$\r$\n$FailureDetail$\r$\n$\r$\n$FailurePath" /SD IDOK
  SetErrorLevel 1
  Abort
InstallDone:
SectionEnd

Function RemoveOldPayload
  ClearErrors
  !include "uninstall-files.nsh"
  IfErrors old_done
  !include "uninstall-dirs.nsh"
  ${If} $Payload != $INSTDIR
    Delete "$Payload\.leafcheck-payload"
    RMDir "$Payload"
  ${EndIf}
old_done:
FunctionEnd

Function un.onInit
  SetRegView 64
  SetShellVarContext current
  ReadRegStr $0 HKCU "${UNINSTALL_KEY}" "InstallLocation"
  ${If} $0 == $INSTDIR
    Return
  ${EndIf}

  ReadRegStr $0 HKLM "${UNINSTALL_KEY}" "InstallLocation"
  ${If} $0 != $INSTDIR
    MessageBox MB_ICONSTOP "이 위치의 LeafCheck 설치 기록을 찾을 수 없습니다." /SD IDOK
    Abort
  ${EndIf}

  SetShellVarContext all
  System::Call 'shell32::IsUserAnAdmin() i .r0'
  ${If} $0 == 0
    StrCpy $1 ""
    IfSilent 0 +2
      StrCpy $1 "/S"
    ClearErrors
    ExecShell "runas" "$INSTDIR\Uninstall.exe" "$1"
    ${If} ${Errors}
      MessageBox MB_ICONINFORMATION "LeafCheck를 제거하려면 관리자 승인이 필요합니다." /SD IDOK
    ${EndIf}
    Quit
  ${EndIf}
FunctionEnd

Section "Uninstall"
  !insertmacro LockSetup
  !insertmacro EnsureAppClosed
  SetOutPath "$TEMP"

  FindFirst $3 $4 "$INSTDIR\app-*"
  ${While} $4 != ""
    StrCpy $Payload "$INSTDIR\$4"
    ${If} ${FileExists} "$Payload\.leafcheck-payload"
      Call un.RemovePayload
      IfErrors UninstallFailed
    ${EndIf}
    FindNext $3 $4
  ${EndWhile}
  FindClose $3
  StrCpy $Payload "$INSTDIR"
  Call un.RemovePayload
  IfErrors UninstallFailed

  ClearErrors
  Delete "$INSTDIR\LeafCheck.exe"
  Delete "$INSTDIR\.leafcheck-current"
  IfErrors UninstallFailed
  Delete "$DESKTOP\LeafCheck.lnk"
  Delete "$SMPROGRAMS\LeafCheck\LeafCheck.lnk"
  RMDir "$SMPROGRAMS\LeafCheck"
  DeleteRegKey SHCTX "${UNINSTALL_KEY}"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  Goto UninstallDone
UninstallFailed:
  FindClose $3
  MessageBox MB_ICONSTOP "일부 설치 파일을 제거하지 못했습니다. 사용 중인 파일을 닫고 다시 시도하세요." /SD IDOK
  SetErrorLevel 1
  Abort
UninstallDone:
SectionEnd

Function un.RemovePayload
  ClearErrors
  !include "uninstall-files.nsh"
  IfErrors remove_done
  !include "uninstall-dirs.nsh"
  ${If} $Payload != $INSTDIR
    Delete "$Payload\.leafcheck-payload"
    RMDir "$Payload"
  ${EndIf}
  ; A directory may contain files that did not come from the installer.
  ClearErrors
remove_done:
FunctionEnd

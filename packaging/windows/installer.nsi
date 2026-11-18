Unicode true
Target amd64-unicode

!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "nsDialogs.nsh"

!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\LeafCheck"
!define APP_VERSION "1.0.1"
Name "LeafCheck"
OutFile "LeafCheck-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\LeafCheck"
RequestExecutionLevel user
SetCompressor /SOLID lzma
ShowInstDetails nevershow
ShowUninstDetails nevershow
VIProductVersion "${APP_VERSION}.0"
VIAddVersionKey /LANG=1042 "ProductName" "LeafCheck"
VIAddVersionKey /LANG=1042 "ProductVersion" "${APP_VERSION}"
VIAddVersionKey /LANG=1042 "FileDescription" "LeafCheck 설치 프로그램"
VIAddVersionKey /LANG=1042 "FileVersion" "${APP_VERSION}"

Var Scope
Var Relaunched
Var CurrentChoice
Var AllChoice
Var PreviousDir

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
    StrCpy $INSTDIR "$PreviousDir"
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

Section "LeafCheck"
  Call DirectoryLeave
  !insertmacro EnsureAppClosed
  SetOutPath "$INSTDIR"
  SetOverwrite on
  File /r "LeafCheck\*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateDirectory "$SMPROGRAMS\LeafCheck"
  CreateShortCut "$DESKTOP\LeafCheck.lnk" "$INSTDIR\LeafCheck.exe"
  CreateShortCut "$SMPROGRAMS\LeafCheck\LeafCheck.lnk" "$INSTDIR\LeafCheck.exe"
  WriteRegStr SHCTX "${UNINSTALL_KEY}" "DisplayName" "LeafCheck"
  WriteRegStr SHCTX "${UNINSTALL_KEY}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr SHCTX "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\LeafCheck.exe"
  WriteRegStr SHCTX "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr SHCTX "${UNINSTALL_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr SHCTX "${UNINSTALL_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD SHCTX "${UNINSTALL_KEY}" "NoModify" 1
  WriteRegDWORD SHCTX "${UNINSTALL_KEY}" "NoRepair" 1
SectionEnd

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
  !insertmacro EnsureAppClosed
  SetOutPath "$TEMP"
  ClearErrors
  !include "uninstall-files.nsh"
  IfErrors 0 +3
    MessageBox MB_ICONSTOP "일부 설치 파일을 제거하지 못했습니다. 사용 중인 파일을 닫고 다시 시도하세요." /SD IDOK
    Abort
  !include "uninstall-dirs.nsh"
  Delete "$DESKTOP\LeafCheck.lnk"
  Delete "$SMPROGRAMS\LeafCheck\LeafCheck.lnk"
  RMDir "$SMPROGRAMS\LeafCheck"
  DeleteRegKey SHCTX "${UNINSTALL_KEY}"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd

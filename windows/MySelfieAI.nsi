Unicode true
Name "MySelfieAI"
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\Programs\MySelfieAI"
InstallDirRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MySelfieAI.MySelfieBooth.17CB793D" "InstallLocation"
RequestExecutionLevel user
SetCompressor /SOLID lzma
BrandingText "MySelfieBooth"

!include "MUI2.nsh"
!include "x64.nsh"
!include "WinVer.nsh"
!include "FileFunc.nsh"

!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\MySelfieAI.MySelfieBooth.17CB793D"
!define SHORTCUT "MySelfieAI Photobooth.lnk"
!define MUI_ICON "${APP_ICON}"
!define MUI_UNICON "${APP_ICON}"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\MySelfieAI.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Ouvrir MySelfieAI"
!ifdef UPDATE_PACKAGE
    Var UpdateStaging
!endif

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "French"

VIProductVersion "${VERSION_RESOURCE}"
VIAddVersionKey /LANG=1036 "ProductName" "MySelfieAI"
VIAddVersionKey /LANG=1036 "CompanyName" "MySelfieBooth"
VIAddVersionKey /LANG=1036 "FileDescription" "Installation de MySelfieAI"
VIAddVersionKey /LANG=1036 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=1036 "ProductVersion" "${VERSION}"
VIAddVersionKey /LANG=1036 "LegalCopyright" "MySelfieBooth"

!macro RequireClosed
    FindWindow $0 "" "MySelfieAI · MySelfieBooth"
    ${If} $0 != 0
        MessageBox MB_OK|MB_ICONEXCLAMATION "Ferme MySelfieAI avant de continuer." /SD IDOK
        SetErrorLevel 1
        Abort
    ${EndIf}
!macroend

Function .onInit
    ${Unless} ${IsNativeAMD64}
        MessageBox MB_OK|MB_ICONSTOP "MySelfieAI nécessite un PC Intel ou AMD 64 bits." /SD IDOK
        SetErrorLevel 1
        Abort
    ${EndUnless}
    ${Unless} ${AtLeastWin11}
        MessageBox MB_OK|MB_ICONSTOP "Cette version de MySelfieAI est prévue pour Windows 11." /SD IDOK
        SetErrorLevel 1
        Abort
    ${EndUnless}
    SetRegView 64
    SetShellVarContext current
    !insertmacro RequireClosed
    !ifdef UPDATE_PACKAGE
        ${GetParameters} $R0
        ClearErrors
        ${GetOptions} $R0 "/MSB_STAGE" $R1
        ${IfNot} ${Errors}
            StrCpy $UpdateStaging "1"
        ${EndIf}
    !endif
FunctionEnd

Section "MySelfieAI"
    !include "${INSTALL_MANIFEST}"
    SetOutPath "$INSTDIR"
    WriteUninstaller "$INSTDIR\Desinstaller.exe"
    !ifdef UPDATE_PACKAGE
        ${If} $UpdateStaging == "1"
            Goto staged
        ${EndIf}
    !endif
    CreateShortCut "$DESKTOP\${SHORTCUT}" "$INSTDIR\MySelfieAI.exe" "" "$INSTDIR\MySelfieAI.exe"
    CreateShortCut "$SMPROGRAMS\${SHORTCUT}" "$INSTDIR\MySelfieAI.exe" "" "$INSTDIR\MySelfieAI.exe"
    WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "MySelfieAI"
    WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayVersion" "${VERSION}"
    WriteRegStr HKCU "${UNINSTALL_KEY}" "Publisher" "MySelfieBooth"
    WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\MySelfieAI.exe"
    WriteRegStr HKCU "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
    WriteRegStr HKCU "${UNINSTALL_KEY}" "UninstallString" '"$INSTDIR\Desinstaller.exe"'
    WriteRegStr HKCU "${UNINSTALL_KEY}" "QuietUninstallString" '"$INSTDIR\Desinstaller.exe" /S'
    WriteRegDWORD HKCU "${UNINSTALL_KEY}" "EstimatedSize" ${SIZE_KB}
    WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoModify" 1
    WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoRepair" 1
    !ifdef UPDATE_PACKAGE
        staged:
    !endif
SectionEnd

Function un.onInit
    SetRegView 64
    SetShellVarContext current
    !insertmacro RequireClosed
FunctionEnd

Section "Uninstall"
    SetOutPath "$TEMP"
    !include "${UNINSTALL_MANIFEST}"
    Delete "$INSTDIR\Desinstaller.exe"
    RMDir "$INSTDIR"
    Delete "$DESKTOP\${SHORTCUT}"
    Delete "$SMPROGRAMS\${SHORTCUT}"
    DeleteRegKey HKCU "${UNINSTALL_KEY}"
SectionEnd

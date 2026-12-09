; ===== GTS Transcriber installer extras =====
; 1) A "Speech models" page lets the user choose which models to download.
; 2) After the files are copied, the bundled backend downloads them (resumable, checksummed by the HF client).
; 3) If the download fails (offline, proxy...) the install still succeeds; the app offers the download on first start.
; Silent installs:  Setup.exe /S /MODELS=small,medium     (or /MODELS=auto, or /SKIPMODELS)

!include nsDialogs.nsh
!include LogicLib.nsh
!include FileFunc.nsh

!ifndef BUILD_UNINSTALLER   ; (this file is processed twice; the uninstaller pass must not see installer-only code)
Var mdSmall
Var mdMedium
Var mdLarge
Var mdList

!macro customHeader
  ShowInstDetails show          ; show the download log while installing
!macroend

!macro customPageAfterChangeDir
  Page custom ModelsPageCreate ModelsPageLeave
!macroend

Function ModelsPageCreate
  ${If} ${Silent}
    Abort
  ${EndIf}
  nsDialogs::Create 1018
  Pop $0
  ${NSD_CreateLabel} 0 0 100% 28u "GTS Transcriber needs a speech model to work. Models are downloaded once now (internet required) and then everything runs offline. Bigger models are more accurate but need more memory and time."
  Pop $0
  ${NSD_CreateCheckbox} 0 38u 100% 12u "Small  (~0.5 GB)  fast, works on any computer   [recommended]"
  Pop $mdSmall
  ${NSD_Check} $mdSmall
  ${NSD_CreateCheckbox} 0 54u 100% 12u "Medium  (~1.5 GB)  better accuracy, needs about 2 GB free memory"
  Pop $mdMedium
  ${NSD_Check} $mdMedium
  ${NSD_CreateCheckbox} 0 70u 100% 12u "Large v3  (~3 GB)  best accuracy, slow without a GPU, needs about 4 GB free memory"
  Pop $mdLarge
  ${NSD_CreateLabel} 0 92u 100% 24u "Untick everything to skip. You can also download models later from the Models button inside the app."
  Pop $0
  nsDialogs::Show
FunctionEnd

Function ModelsPageLeave
  StrCpy $mdList ""
  ${NSD_GetState} $mdSmall $0
  ${If} $0 == 1
    StrCpy $mdList "small"
  ${EndIf}
  ${NSD_GetState} $mdMedium $0
  ${If} $0 == 1
    ${If} $mdList == ""
      StrCpy $mdList "medium"
    ${Else}
      StrCpy $mdList "$mdList,medium"
    ${EndIf}
  ${EndIf}
  ${NSD_GetState} $mdLarge $0
  ${If} $0 == 1
    ${If} $mdList == ""
      StrCpy $mdList "large-v3"
    ${Else}
      StrCpy $mdList "$mdList,large-v3"
    ${EndIf}
  ${EndIf}
FunctionEnd

!endif

!macro customInstall
  ; silent installs: take the list from /MODELS=..., default "auto" (picked by RAM), /SKIPMODELS disables
  ${If} ${Silent}
    ${GetParameters} $R0
    ${GetOptions} $R0 "/SKIPMODELS" $R1
    ${IfNot} ${Errors}
      StrCpy $mdList ""
    ${Else}
      ClearErrors
      ${GetOptions} $R0 "/MODELS=" $mdList
      ${If} ${Errors}
        StrCpy $mdList "auto"
      ${EndIf}
    ${EndIf}
  ${EndIf}

  ${If} $mdList != ""
    DetailPrint "Downloading speech models: $mdList"
    DetailPrint "This can take several minutes. Please keep this window open."
    nsExec::ExecToLog '"$INSTDIR\resources\backend\gts-backend.exe" --download-models "$mdList"'
    Pop $0
    ${If} $0 == 0
      DetailPrint "Speech models are ready."
    ${Else}
      DetailPrint "Model download did not finish (code $0). The app will offer to download it on first start."
      ${IfNot} ${Silent}
        MessageBox MB_OK|MB_ICONINFORMATION "The speech model could not be downloaded now (no internet?).$\r$\n$\r$\nThe app is installed. Open it later with an internet connection and it will download the model once."
      ${EndIf}
    ${EndIf}
  ${Else}
    DetailPrint "Model download skipped."
  ${EndIf}
!macroend

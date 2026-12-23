!macro NSIS_HOOK_PREUNINSTALL
  ; keep the catalogue on uninstall
  StrCpy $DeleteAppDataCheckboxState 0
!macroend

!macro NSIS_HOOK_POSTUNINSTALL
  ${If} $UpdateMode <> 1
    ReadRegStr $0 HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "FacePhotoManager"
    StrCmp $0 '"$INSTDIR\FaceGallery.exe" --login' 0 +2
    DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "FacePhotoManager"
  ${EndIf}
!macroend

!macro NSIS_HOOK_PREINSTALL
  nsExec::ExecToLog '"$SYSDIR\taskkill.exe" /F /T /IM gearless.exe'
  Pop $R9
  nsExec::ExecToLog '"$SYSDIR\taskkill.exe" /F /T /IM gearless-sidecar.exe'
  Pop $R9
  Sleep 500
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  nsExec::ExecToLog '"$SYSDIR\taskkill.exe" /F /T /IM gearless.exe'
  Pop $R9
  nsExec::ExecToLog '"$SYSDIR\taskkill.exe" /F /T /IM gearless-sidecar.exe'
  Pop $R9
  Sleep 500
!macroend

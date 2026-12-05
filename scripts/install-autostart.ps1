$ErrorActionPreference = 'Stop'

$RootDir = Split-Path -Parent $PSScriptRoot
$VbsPath = Join-Path $PSScriptRoot 'start-background.vbs'
$StartupDir = [Environment]::GetFolderPath('Startup')
$StartupVbs = Join-Path $StartupDir 'ViralVideoStudioPanel.vbs'

# 1. Install lightweight Startup launcher (works for all users without requiring UAC elevation)
$StartupContent = @"
Set WshShell = CreateObject("WScript.Shell")
WshShell.Run "wscript.exe ""$VbsPath""", 0, False
"@
Set-Content -Path $StartupVbs -Value $StartupContent -Encoding ASCII
Write-Output "Startup launcher installed: $StartupVbs"

# 2. Also register a Windows Scheduled Task (At Logon + restart on failure)
$TaskName = 'ViralVideoStudioPanel'
try {
    $Action = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument "`"$VbsPath`"" -WorkingDirectory $RootDir
    $Trigger = New-ScheduledTaskTrigger -AtLogOn
    $Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit (New-TimeSpan -Days 0) -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Description 'Viral Video Studio Web Panel (Auto-Start)' -Force | Out-Null
    Write-Output "Scheduled Task registered: $TaskName"
} catch {
    Write-Output "Scheduled Task skipped (using Startup folder launcher instead): $($_.Exception.Message)"
}

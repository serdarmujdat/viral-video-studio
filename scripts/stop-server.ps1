$RootDir = Split-Path -Parent $PSScriptRoot
$DataDir = Join-Path $RootDir 'data'

foreach ($pidFile in @('supervisor.pid', 'factory.pid', 'tunnel.pid', 'server.pid')) {
    $full = Join-Path $DataDir $pidFile
    if (Test-Path $full) {
        $procId = (Get-Content $full -ErrorAction SilentlyContinue | Select-Object -First 1).Trim()
        if ($procId -match '^\d+$') {
            Stop-Process -Id ([int]$procId) -Force -ErrorAction SilentlyContinue
            Write-Output "Stopped PID $procId ($pidFile)"
        }
        Remove-Item $full -Force -ErrorAction SilentlyContinue
    }
}

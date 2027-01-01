[CmdletBinding()]
param([string]$PgBin = "$PSScriptRoot\.local-postgres\pgsql\bin", [int]$PgPort = 5432)
$ErrorActionPreference = 'Stop'
$run = Join-Path $PSScriptRoot '.cardshield-runtime'
$cluster = Join-Path $PSScriptRoot '.pgdata'
$python = Join-Path $PSScriptRoot 'backend\.venv\Scripts\python.exe'
function Test-CardShieldPort([int]$Port) {
    $client = [System.Net.Sockets.TcpClient]::new()
    try { $client.Connect('127.0.0.1',$Port); return $true }
    catch { return $false } finally { $client.Dispose() }
}
if (!(Test-Path $python) -or !(Test-Path "$PSScriptRoot\frontend\build\index.html")) {
    throw 'Complete README setup and build the frontend first.'
}
if ((Test-CardShieldPort 8000) -or (Test-CardShieldPort 3000)) {
    throw 'Port 3000 or 8000 is in use. Existing processes were left alone.'
}
New-Item -ItemType Directory -Path $run -Force | Out-Null
if (!(Test-CardShieldPort $PgPort)) {
    if (!(Test-Path "$cluster\PG_VERSION") -or !(Test-Path "$PgBin\pg_ctl.exe")) { throw 'Start your configured PostgreSQL service first.' }
    & "$PgBin\pg_ctl.exe" -D $cluster -l "$run\postgres.log" -o "-h 127.0.0.1 -p $PgPort" -w start
    if ($LASTEXITCODE -ne 0) { throw 'Project PostgreSQL failed to start.' }
    Get-Content "$cluster\postmaster.pid" -TotalCount 4 | Set-Content "$run\owned-postgres"
}
foreach ($name in 'stop','ready') {
    if (Test-Path "$run\$name") { Remove-Item -LiteralPath "$run\$name" }
}
$proc = Start-Process -FilePath $python -WorkingDirectory "$PSScriptRoot\backend" -ArgumentList 'demo_server.py' -WindowStyle Hidden -PassThru -RedirectStandardError "$run\api.log" -RedirectStandardOutput "$run\stdout.log"
for ($i=0; $i -lt 120; $i++) {
    if ($proc.HasExited) { throw 'Server stopped. Check .cardshield-runtime\api.log and backend configuration.' }
    if (Test-Path "$run\ready") {
        try {
            $health = Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/health' -TimeoutSec 3
            $uiResponse = Invoke-WebRequest 'http://127.0.0.1:3000/' -UseBasicParsing -TimeoutSec 3
            if ($health.database -eq 'connected' -and $uiResponse.StatusCode -eq 200) {
                Write-Output 'CardShield ready at http://localhost:3000'
                return
            }
        } catch { }
    }
    Start-Sleep -Milliseconds 500
}
New-Item -ItemType File -Path "$run\stop" -Force | Out-Null
throw 'Readiness timed out. Shutdown requested. Check .cardshield-runtime\api.log.'

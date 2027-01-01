[CmdletBinding()]
param([string]$PgBin = "$PSScriptRoot\.local-postgres\pgsql\bin")
$ErrorActionPreference = 'Stop'
$run = Join-Path $PSScriptRoot '.cardshield-runtime'
$cluster = Join-Path $PSScriptRoot '.pgdata'
if (Test-Path "$run\ready") {
    New-Item -ItemType File -Path "$run\stop" -Force | Out-Null
    for ($i=0; $i -lt 80 -and (Test-Path "$run\ready"); $i++) { Start-Sleep -Milliseconds 500 }
    if (Test-Path "$run\ready") { throw 'Shutdown not confirmed. Left PostgreSQL and all processes alone.' }
}
if ((Test-Path "$run\owned-postgres") -and (Test-Path "$cluster\postmaster.pid")) {
    $owned = Get-Content "$run\owned-postgres"
    $live = Get-Content "$cluster\postmaster.pid" -TotalCount 4
    if ($owned.Count -ne 4 -or ($owned -join '|') -ne ($live -join '|') -or $live[1].Replace('/','\') -ne $cluster) {
        throw 'Cluster identity changed. PostgreSQL left running.'
    }
    & "$PgBin\pg_ctl.exe" -D $cluster -m smart -w -t 30 stop
    if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL shutdown pending. Check for open sessions.' }
    Remove-Item -LiteralPath "$run\owned-postgres"
}
Write-Output 'CardShield stopped. Pre-existing database services were left alone.'

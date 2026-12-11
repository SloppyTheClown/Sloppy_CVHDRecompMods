# Hands a .hodmusic to the HoD Tools Mod Loader and installs it into the game, the same as its
# Music packs "add" then "install" buttons. A new build of the same pack (same uuid) replaces the
# old one and keeps its package number. Run after each pack build:
#   powershell -ExecutionPolicy Bypass -File install_hodmusic.ps1 -Pack <file.hodmusic>
#
# Uses the loader's local web API (tools/modloader/modloader.py in HoD Tools 0.8.1:
# POST /api/music/add {path}, then /api/music/install {id}; POSTs need the X-HoD-Loader header).
# Reuses a loader that is running (HoD Tools window open); else starts one hidden and stops it
# afterwards. Installing needs the game closed.
#
# HoD Tools: https://github.com/diabloterrorgf/Castlevania-Harmony-of-Despair-Tools (GPLv3)

param(
    [Parameter(Mandatory = $true)][string]$Pack,
    [string]$GameExe = ''
)

# (Windows PowerShell 5.1 has no $PSScriptRoot in param defaults: the default is set here)
if (-not $GameExe) { $GameExe = Join-Path (Split-Path (Split-Path $PSScriptRoot)) '_Releases\CastlevaniaHOD\HarmonyRecomp\harmonyrecomp.exe' }

$LoaderUrl = 'http://127.0.0.1:8780'          # the loader's default --port
$Headers = @{ 'X-HoD-Loader' = '1' }

function Get-LoaderState {
    try { Invoke-RestMethod -Uri "$LoaderUrl/api/state" -Headers $Headers -TimeoutSec 20 } catch { $null }
}

function Invoke-Loader($Path, $Body) {
    $json = $Body | ConvertTo-Json -Compress
    Invoke-RestMethod -Method Post -Uri "$LoaderUrl$Path" -Headers $Headers -ContentType 'application/json' `
        -Body ([Text.Encoding]::UTF8.GetBytes($json)) -TimeoutSec 600
}

if (-not (Test-Path -LiteralPath $Pack)) { Write-Host "Music pack not found: $Pack" -ForegroundColor Red; exit 1 }
$Pack = (Resolve-Path -LiteralPath $Pack).Path
$tools = Join-Path (Split-Path $GameExe) 'HoD Editor Files\tools\hodtools.exe'
if (-not (Test-Path -LiteralPath $tools)) { Write-Host "HoD Tools not found: $tools" -ForegroundColor Red; exit 1 }

$loader = $null
$state = Get-LoaderState
if (-not $state) {
    Write-Host 'Starting the HoD Mod Loader (hidden) ...'
    $loader = Start-Process -FilePath $tools -ArgumentList 'loader-server', '--no-browser' `
                -WorkingDirectory (Split-Path $tools) -WindowStyle Hidden -PassThru
    for ($i = 0; $i -lt 120 -and -not $state; $i++) {   # up to 60 s: its first start checks every package
        if ($loader.HasExited) { break }
        Start-Sleep -Milliseconds 500
        $state = Get-LoaderState
    }
}

$code = 0
try {
    if (-not $state) { throw 'the Mod Loader did not answer' }
    $added = Invoke-Loader '/api/music/add' @{ path = $Pack }
    $r = Invoke-Loader '/api/music/install' @{ id = $added.music.id }
    Write-Host ("Installed music pack: {0} (package {1})" -f $added.music.title, $r.result.package) -ForegroundColor Green
    foreach ($w in @($r.result.warnings)) { if ($w) { Write-Host "  warning: $w" -ForegroundColor Yellow } }
}
catch {
    $why = $_.Exception.Message
    if ($_.ErrorDetails -and $_.ErrorDetails.Message) {
        try { $why = ($_.ErrorDetails.Message | ConvertFrom-Json).error } catch { $why = $_.ErrorDetails.Message }
    }
    Write-Host "Not installed: $why" -ForegroundColor Red
    Write-Host 'Add it by hand in HoD Tools (Mod Loader: Music packs) instead.'
    $code = 1
}
finally {
    if ($loader -and -not $loader.HasExited) { try { Stop-Process -Id $loader.Id -Force -ErrorAction Stop } catch { } }
}
exit $code

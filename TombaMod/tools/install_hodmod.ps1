# Hands a .hodmod to the HoD Tools Mod Loader, the same as its "add mod" button: a new
# build of a mod that is already added (same uuid and id) replaces the old copy, and the
# loader keeps the mod's on/off state (it goes by id). Run after each mod build:
#   powershell -ExecutionPolicy Bypass -File install_hodmod.ps1 -Mod <file.hodmod>
#
# Uses the loader's local web API (tools/modloader/modloader.py in HoD Tools 0.7.3,
# POST /api/hodmods/upload?name=<file>, raw bytes; POSTs need the X-HoD-Loader header).
# Reuses a loader that is running (HoD Tools window open); else starts one hidden and
# stops it afterwards. It does NOT turn the mod on: do that once in the Mod Loader.
#
# HoD Tools: https://github.com/diabloterrorgf/Castlevania-Harmony-of-Despair-Tools (GPLv3)

param(
    [Parameter(Mandatory = $true)][string]$Mod,
    [string]$GameExe = ''
)

# (Windows PowerShell 5.1 has no $PSScriptRoot in param defaults: the default is set here)
if (-not $GameExe) { $GameExe = Join-Path (Split-Path (Split-Path $PSScriptRoot)) '_Releases\CastlevaniaHOD\HarmonyRecomp\harmonyrecomp.exe' }

$LoaderUrl = 'http://127.0.0.1:8780'          # the loader's default --port
$Headers = @{ 'X-HoD-Loader' = '1' }

# (90 s: on a busy Z: drive the loader took 22-42 s to answer, 2026-12-17; with 20 s no try ever succeeded)
function Get-LoaderState {
    try { Invoke-RestMethod -Uri "$LoaderUrl/api/state" -Headers $Headers -TimeoutSec 90 } catch { $null }
}

if (-not (Test-Path -LiteralPath $Mod)) { Write-Host "Mod file not found: $Mod" -ForegroundColor Red; exit 1 }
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
    $name = [Uri]::EscapeDataString([IO.Path]::GetFileName($Mod))
    $bytes = [IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $Mod).Path)
    $r = Invoke-RestMethod -Method Post -Uri "$LoaderUrl/api/hodmods/upload?name=$name" -Headers $Headers `
            -ContentType 'application/octet-stream' -Body $bytes -TimeoutSec 120
    # The loader keeps its copy as loader_data\hodmods\<id>.hodmod. Check it is this build: once (2026-12-11,
    # Tomba v48) the user tested a build that never reached the loader, which still held the one before.
    $kept = Join-Path (Split-Path $tools) ("modloader\loader_data\hodmods\{0}.hodmod" -f $r.hodmod.id)
    if (-not (Test-Path -LiteralPath $kept)) { throw "the loader has no copy at $kept" }
    $want = (Get-FileHash -LiteralPath $Mod -Algorithm SHA256).Hash
    $got = (Get-FileHash -LiteralPath $kept -Algorithm SHA256).Hash
    if ($want -ne $got) { throw ("the loader's copy {0} is not this build (sha256 {1}, this build {2})" -f $kept, $got.Substring(0, 16), $want.Substring(0, 16)) }
    Write-Host ("Installed in the Mod Loader: {0} (id {1}, sha256 {2}). If it is new, turn it on once in HoD Tools." -f $r.hodmod.title, $r.hodmod.id, $want.Substring(0, 16)) -ForegroundColor Green
}
catch {
    $why = $_.Exception.Message
    if ($_.ErrorDetails -and $_.ErrorDetails.Message) {
        try { $why = ($_.ErrorDetails.Message | ConvertFrom-Json).error } catch { $why = $_.ErrorDetails.Message }
    }
    Write-Host "Not installed: $why" -ForegroundColor Red
    Write-Host 'Add it by hand in HoD Tools (Mod Loader: add mod) instead.'
    $code = 1
}
finally {
    if ($loader -and -not $loader.HasExited) { try { Stop-Process -Id $loader.Id -Force -ErrorAction Stop } catch { } }
}
exit $code

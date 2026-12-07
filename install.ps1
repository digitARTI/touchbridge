# Installs Touchbridge for this user and puts an icon on the Desktop. No administrator rights.
# Run it again to update.
$ErrorActionPreference = 'Stop'

# Everything is inside a function: a download cut in half must not run half a script.
function Install-Touchbridge {
    $source = $env:TOUCHBRIDGE_SOURCE
    if (-not $source) { $source = 'https://github.com/digitARTI/touchbridge/archive/refs/heads/main.zip' }
    $folder = $env:TOUCHBRIDGE_FOLDER
    if (-not $folder) { $folder = [Environment]::GetFolderPath('Desktop') }

    # uv downloads the right Python by itself: https://docs.astral.sh/uv/
    $own = Join-Path $env:USERPROFILE '.local\bin\uv.exe'
    $uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
    if (-not $uv -and (Test-Path $own)) { $uv = $own }
    if (-not $uv) {
        Write-Host 'Scarico uv (da astral.sh)...'
        $env:UV_NO_MODIFY_PATH = '1'
        Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
        $uv = $own
    }

    # A running Touchbridge keeps its files locked and the update would fail halfway.
    if (Get-Process touchbridge -ErrorAction SilentlyContinue) {
        throw 'Chiudi prima la finestra di Touchbridge, poi ripeti il comando.'
    }

    Write-Host 'Installo Touchbridge: la prima volta serve qualche minuto...'
    # The icon uses the full path: this only silences uv's warning about it.
    $env:Path = (Join-Path $env:USERPROFILE '.local\bin') + ';' + $env:Path
    # uv writes its progress as if it were errors: only its exit code counts.
    $ErrorActionPreference = 'Continue'
    & $uv tool install --force --reinstall --python 3.12 $source
    $failed = $LASTEXITCODE
    $bin = (& $uv tool dir --bin)
    $ErrorActionPreference = 'Stop'
    if ($failed) { throw 'Installazione non riuscita.' }

    $program = Join-Path $bin 'touchbridge.exe'
    # Keeps accented user names out of the file.
    $program = $program.Replace($env:USERPROFILE, '%USERPROFILE%')
    $icon = Join-Path $folder 'Touchbridge.bat'
    Set-Content -Path $icon -Encoding Ascii -Value @('@echo off', "`"$program`" %*", 'pause')

    Write-Host ''
    Write-Host "Fatto. Apri Touchbridge con un doppio clic su: $icon"
    Write-Host 'Quando il firewall lo chiede, consenti solo le reti private.'
}

Install-Touchbridge

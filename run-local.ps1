# Starts the bot locally with the settings from .env (stop with Ctrl+C).
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path .env)) { throw ".env missing - copy .env.example to .env and set DISCORD_TOKEN." }
if (-not (Test-Path .venv)) {
    python -m venv .venv
    .\.venv\Scripts\python -m pip install -q -e .
}

Get-Content .env | Where-Object { $_ -match '^\s*([A-Z_]+)\s*=(.*)$' } | ForEach-Object {
    Set-Item "env:$($Matches[1])" $Matches[2].Trim()
}

.\.venv\Scripts\python -m dc_item_linker

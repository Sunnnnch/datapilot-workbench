$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

python -m pip install -r requirements.txt
python -m pip install pyinstaller

python -m PyInstaller `
  --noconfirm `
  --clean `
  --windowed `
  --name DataPilot `
  --add-data "data_workbench/assets;data_workbench/assets" `
  run_app.py

Write-Host "Build complete: dist\DataPilot\DataPilot.exe"

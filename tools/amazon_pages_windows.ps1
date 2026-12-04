# TRI · Amazon.es product pages on a Windows computer in Spain.
#
# Run once from the repository folder, in PowerShell:
#     powershell -ExecutionPolicy Bypass -File tools\amazon_pages_windows.ps1
#
# What it does:
#   1. Creates a Python virtual environment in .venv and installs TRI + Playwright.
#   2. Checks that .env has TRI_DATABASE_URL (Supabase "Session pooler" string). Data never goes to the repo.
#   3. Reads 2 products as a test, with the browser window visible.
#   4. Registers a Windows scheduled task "TRI Amazon.es" that reads 80 products at 09:40 and 16:10
#      (only while you are signed in, so it never runs with the computer locked away from you).
# Remove the task at any time:  Unregister-ScheduledTask -TaskName "TRI Amazon.es" -Confirm:$false
param(
    [int]$Limit = 80,
    [string[]]$Times = @("09:40", "16:10"),
    [switch]$SkipTest
)
$ErrorActionPreference = "Stop"
$Repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $Repo

if (-not (Get-Command py -ErrorAction SilentlyContinue) -and -not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "Python 3.11+ no está instalado. Instálalo desde https://www.python.org/downloads/ (marca 'Add python.exe to PATH')."
}
$Py = if (Get-Command py -ErrorAction SilentlyContinue) { "py" } else { "python" }

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creando entorno virtual .venv ..."
    & $Py -m venv .venv
}
$VPy = Join-Path $Repo ".venv\Scripts\python.exe"
& $VPy -m pip install --quiet --upgrade pip
& $VPy -m pip install --quiet -r requirements.txt -r requirements-browser.txt
# Microsoft Edge is already installed on Windows: Playwright drives it, nothing else to download.
$Channel = "msedge"

$EnvFile = Join-Path $Repo ".env"
if (-not (Test-Path $EnvFile) -or -not (Select-String -Path $EnvFile -Pattern "^TRI_DATABASE_URL=" -Quiet)) {
    Write-Host ""
    Write-Host "Falta TRI_DATABASE_URL en .env (cadena 'Session pooler' de Supabase: Project Settings > Database)."
    $Url = Read-Host "Pega aquí la cadena de conexión (no se muestra en ningún log)" -AsSecureString
    $Plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($Url))
    Add-Content -Path $EnvFile -Value "TRI_DATABASE_URL=$Plain" -Encoding UTF8
}
& $VPy -m tri.cli db-check
if ($LASTEXITCODE -ne 0) { throw "No se pudo conectar con Supabase. Revisa TRI_DATABASE_URL en .env." }

if (-not $SkipTest) {
    Write-Host "Prueba: 2 fichas con la ventana visible ..."
    & $VPy -m tri.cli amazon-pages --limit 2 --headed --channel $Channel --min-delay 20 --max-delay 40
}

$Log = Join-Path $Repo "data\amazon_pages.log"
$Cmd = "Set-Location '$Repo'; & '$VPy' -m tri.cli amazon-pages --limit $Limit --channel $Channel *>> '$Log'"
$Action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -WindowStyle Hidden -Command `"$Cmd`""
$Triggers = $Times | ForEach-Object { New-ScheduledTaskTrigger -Daily -At $_ -RandomDelay (New-TimeSpan -Minutes 25) }
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopOnIdleEnd -ExecutionTimeLimit (New-TimeSpan -Hours 4) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "TRI Amazon.es" -Action $Action -Trigger $Triggers -Settings $Settings `
    -Description "TRI: lee fichas públicas de Amazon.es despacio y para si aparece un captcha" -Force | Out-Null
Write-Host ""
Write-Host "Listo. Tarea 'TRI Amazon.es' programada a las $($Times -join ', ') ($Limit fichas por ejecución)."
Write-Host "Registro: $Log"

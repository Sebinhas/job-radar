<#
  Sube los secretos y la base de datos a la VM y arranca (o actualiza) el radar.
  Uso, desde la carpeta del proyecto en Windows:
    powershell -ExecutionPolicy Bypass -File deploy\subir.ps1 -Servidor ubuntu@1.2.3.4 -Llave C:\ruta\llave.key
    ... -SinDB   # para no sobrescribir la radar.db del servidor (actualizaciones posteriores)
#>
param(
    [Parameter(Mandatory = $true)][string]$Servidor,
    [Parameter(Mandatory = $true)][string]$Llave,
    [string]$Dir = "job-radar",
    [switch]$SinDB
)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

foreach ($f in ".env", "perfil.yaml") {
    if (-not (Test-Path $f)) { throw "Falta $f en la carpeta del proyecto." }
}
$ssh = @("-i", $Llave, "-o", "StrictHostKeyChecking=accept-new")

Write-Host "==> Subiendo .env y perfil.yaml"
scp @ssh .env perfil.yaml "${Servidor}:${Dir}/"
if ($LASTEXITCODE -ne 0) { throw "scp falló" }

$pasos = "cd $Dir && git pull --ff-only"
if (-not $SinDB -and (Test-Path radar.db)) {
    Write-Host "==> Subiendo radar.db (para no repetir avisos de ofertas ya vistas)"
    scp @ssh radar.db "${Servidor}:${Dir}/radar.db.nueva"
    if ($LASTEXITCODE -ne 0) { throw "scp falló" }
    $pasos += " && (docker compose stop 2>/dev/null || true)" +
              " && sudo install -o 1000 -g 1000 -m 644 radar.db.nueva data/radar.db && rm radar.db.nueva"
}

Write-Host "==> Construyendo y arrancando el contenedor"
# El contenedor corre como uid 1000: data/ debe ser suyo
ssh @ssh $Servidor "$pasos && sudo chown -R 1000:1000 data && docker compose up -d --build && docker compose ps"
if ($LASTEXITCODE -ne 0) { throw "El arranque remoto falló" }

Write-Host ""
Write-Host "Listo. Debe llegarte 'Radar encendido' a Telegram."
Write-Host "IMPORTANTE: apaga el radar de este PC (scripts\windows\detener_radar.bat) y quita su acceso"
Write-Host "directo de shell:startup, o te llegarán avisos duplicados."

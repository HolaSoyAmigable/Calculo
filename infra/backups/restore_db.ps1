<#
.SYNOPSIS
    Restaura un archivo .sql o .zip generado por backup_db.ps1 en el contenedor PostGIS.
.EXAMPLE
    .\infra\backups\restore_db.ps1 -BackupPath .\backups\hidroagro_backup_20261202_020000.zip
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$BackupPath,
    [string]$ContainerName = "hidroagro_db",
    [string]$DbUser = "hidroagro",
    [string]$DbName = "hidroagro"
)

$ErrorActionPreference = "Stop"
if (-not (Test-Path $BackupPath)) {
    throw "No se encontró el respaldo: $BackupPath"
}

$TempDir = Join-Path $env:TEMP ("hidroagro_restore_" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $TempDir | Out-Null

try {
    if ($BackupPath.EndsWith(".zip")) {
        Expand-Archive -Path $BackupPath -DestinationPath $TempDir -Force
        $SqlFile = Get-ChildItem -Path $TempDir -Filter "*.sql" | Select-Object -First 1
        if (-not $SqlFile) { throw "El archivo ZIP no contiene un dump .sql." }
        Get-Content $SqlFile.FullName -Raw | docker exec -i $ContainerName psql -U $DbUser -d $DbName
        $StorageSrc = Join-Path $TempDir "storage"
        if (Test-Path $StorageSrc) {
            Copy-Item -Path "$StorageSrc\*" -Destination ".\data\storage" -Recurse -Force
        }
    } else {
        Get-Content $BackupPath -Raw | docker exec -i $ContainerName psql -U $DbUser -d $DbName
    }
    Write-Host "Restauración completada correctamente desde $BackupPath"
} finally {
    Remove-Item -Path $TempDir -Recurse -Force -ErrorAction SilentlyContinue
}

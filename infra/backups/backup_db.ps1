<#
.SYNOPSIS
    Respaldo automatizado de PostgreSQL/PostGIS y rasters locales de HidroAgro (Windows).
.EXAMPLE
    .\infra\backups\backup_db.ps1 -RetentionDays 7
#>
param(
    [string]$BackupDir = ".\backups",
    [int]$RetentionDays = 7,
    [string]$ContainerName = "hidroagro_db",
    [string]$DbUser = "hidroagro",
    [string]$DbName = "hidroagro"
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null

$Timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$SqlFile = Join-Path $BackupDir "hidroagro_db_$Timestamp.sql"
$ZipFile = Join-Path $BackupDir "hidroagro_backup_$Timestamp.zip"

Write-Host "[1/3] Ejecutando pg_dump en contenedor $ContainerName..."
docker exec $ContainerName pg_dump -U $DbUser -d $DbName --clean --if-exists > $SqlFile

Write-Host "[2/3] Empaquetando respaldo SQL y almacenamiento de rasters/reportes..."
$Items = @($SqlFile)
if (Test-Path ".\data\storage") {
    $Items += ".\data\storage"
}
Compress-Archive -Path $Items -DestinationPath $ZipFile -Force
Remove-Item $SqlFile -Force

Write-Host "[3/3] Aplicando retención de $RetentionDays días..."
Get-ChildItem -Path $BackupDir -Filter "hidroagro_backup_*.zip" |
    Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-$RetentionDays) } |
    Remove-Item -Force

Write-Host "Respaldo completado: $ZipFile"

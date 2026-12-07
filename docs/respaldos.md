# Estrategia de Respaldos y Restauración (RF-11)

## 1. Qué se respalda
1. **Base de datos PostgreSQL + PostGIS** (`hidroagro_db`): usuarios, parcelas, geometrías, atributos agrícolas, lluvias, simulaciones y auditoría.
2. **Almacenamiento de rasters y reportes** (`./data/storage/`): GeoTIFFs de DEMs, rasters D8/acumulación, overlays PNG y reportes PDF/Excel.

## 2. Ejecución manual de respaldo

### Windows (PowerShell)
```powershell
.\infra\backups\backup_db.ps1 -BackupDir .\backups -RetentionDays 7
```
Genera un archivo comprimido `backups\hidroagro_backup_YYYYMMDD_HHMMSS.zip` con el dump SQL y `./data/storage/`, eliminando automáticamente copias con más de 7 días.

### Linux / macOS (Bash)
```bash
chmod +x infra/backups/backup_db.sh
./infra/backups/backup_db.sh
```

## 3. Automatización periódica

- **Windows (Programador de tareas):** programar una tarea diaria a las 02:00 h ejecutando:
  `powershell.exe -ExecutionPolicy Bypass -File "C:\ruta\Calculo\infra\backups\backup_db.ps1"`
- **Linux (`crontab -e`):**
  `0 2 * * * cd /ruta/Calculo && ./infra/backups/backup_db.sh >> /var/log/hidroagro_backup.log 2>&1`

## 4. Restauración verificada

### Windows (PowerShell)
```powershell
.\infra\backups\restore_db.ps1 -BackupPath .\backups\hidroagro_backup_YYYYMMDD_HHMMSS.zip
```
*(El script también admite archivos `.sql` sin comprimir.)*

### Linux / macOS
```bash
gunzip -c backups/hidroagro_db_YYYYMMDD_HHMMSS.sql.gz | docker exec -i hidroagro_db psql -U hidroagro -d hidroagro
tar -xzf backups/hidroagro_storage_YYYYMMDD_HHMMSS.tar.gz -C ./data
```

#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups}"
RETENTION_DAYS="${RETENTION_DAYS:-7}"
CONTAINER_NAME="${CONTAINER_NAME:-hidroagro_db}"
DB_USER="${POSTGRES_USER:-hidroagro}"
DB_NAME="${POSTGRES_DB:-hidroagro}"

mkdir -p "$BACKUP_DIR"
STAMP="$(date +%Y%m%d_%H%M%S)"
DUMP_FILE="${BACKUP_DIR}/hidroagro_db_${STAMP}.sql.gz"
ARCHIVE_FILE="${BACKUP_DIR}/hidroagro_storage_${STAMP}.tar.gz"

echo "[1/3] Respaldando PostgreSQL + PostGIS -> ${DUMP_FILE}"
docker exec "$CONTAINER_NAME" pg_dump -U "$DB_USER" -d "$DB_NAME" --clean --if-exists | gzip > "$DUMP_FILE"

if [ -d "./data/storage" ]; then
  echo "[2/3] Respaldando rasters y reportes -> ${ARCHIVE_FILE}"
  tar -czf "$ARCHIVE_FILE" -C ./data storage
fi

echo "[3/3] Limpiando respaldos mayores a ${RETENTION_DAYS} días..."
find "$BACKUP_DIR" -type f -name "hidroagro_*" -mtime "+${RETENTION_DAYS}" -delete
echo "Respaldo finalizado correctamente."

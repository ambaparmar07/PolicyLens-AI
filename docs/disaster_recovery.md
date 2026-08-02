# PolicyLens AI — Disaster Recovery & Backup Plan

## Overview
This document outlines standard operational procedures for disaster recovery, data restore, worker pool crash recovery, and Redis/Weaviate failover handling.

---

## 1. Database Backup & Restore

### PostgreSQL Backup
Daily automated backups are performed via `pg_dump`:
```bash
python scripts/backup_postgres.py --output-dir /var/backups/policylens
```

### PostgreSQL Restore
To restore from a SQL dump:
```bash
pg_restore -h localhost -U policylens -d policylens_db /var/backups/policylens/policylens_pg_backup_YYYYMMDD_HHMMSS.sql
```

---

## 2. Weaviate Vector Database Backup & Restore

### Weaviate Backup
Initiate a snapshot using the native Weaviate REST API or maintenance script:
```bash
python scripts/backup_weaviate.py --weaviate-url http://weaviate:8080 --backend filesystem
```

### Weaviate Restore
Post-PostgreSQL restoration, run document re-indexing script to verify or rebuild vector collections:
```bash
python scripts/reprocess_workspace.py <WORKSPACE_UUID>
```

---

## 3. Worker Pool Crash Recovery Procedure

1. If a worker container or node crashes unexpectedly while processing documents:
   - Redis retains task message states.
   - Pending jobs remain in active states (`EMBEDDING`, `INDEXING`, etc.) with stalled heartbeats.
2. Run the stale job recovery daemon to auto-detect and reschedule orphaned jobs:
   ```bash
   python scripts/recover_stale_document_jobs.py --timeout-seconds 600
   ```
3. Eligible jobs are transitioned to `RETRYING` and re-queued. Exhausted jobs move to the `DocumentDeadLetter` queue for audit.

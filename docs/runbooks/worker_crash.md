# SRE Runbook: Celery Worker Pool Crash Recovery

## Symptoms
- Alert `WorkerDown` or `QueueBacklog` firing.
- Document processing jobs stuck in `EMBEDDING` or `INDEXING` state indefinitely.
- Health check shows `worker: unavailable`.

## Mitigation & Recovery Steps
1. **Restart Worker Deployment**:
   ```bash
   kubectl rollout restart deployment/policylens-worker
   ```
2. **Execute Stale Job Recovery**:
   Run the automated recovery service to transition orphaned worker jobs back to `RETRYING` or `FAILED`:
   ```bash
   python scripts/recover_stale_document_jobs.py --timeout-seconds 600
   ```
3. **Verify Processing Queue Depth**:
   Ensure active jobs resume stage progression until `COMPLETED`.

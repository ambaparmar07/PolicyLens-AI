# SRE Runbook: Redis Outage & Failure Recovery

## Symptoms
- Alert `RedisUnavailable` firing.
- API returns `500 Internal Server Error` or background job submission delays.
- Worker logs show `redis.exceptions.ConnectionError`.

## Diagnostics
1. Check Redis pod status:
   ```bash
   kubectl get pods -l app=redis
   ```
2. Inspect Redis logs:
   ```bash
   kubectl logs -l app=redis --tail=100
   ```
3. Test connectivity via Redis CLI:
   ```bash
   redis-cli -h redis-service.default.svc.cluster.local -p 6379 ping
   ```

## Mitigation & Recovery Steps
1. **Restart Redis StatefulSet**:
   ```bash
   kubectl rollout restart statefulset/redis
   ```
2. **Re-trigger Outbox Retry**:
   Once Redis is healthy, flush pending outbox events using the maintenance script:
   ```bash
   python scripts/retry_outbox.py --limit 500
   ```
3. **Verify Worker Consumer Status**:
   Ensure Celery workers re-establish connection and resume task consumption.

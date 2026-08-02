# SRE Runbook: Weaviate Vector Database Outage

## Symptoms
- Alert `WeaviateUnavailable` firing.
- Stage 5 indexing fails in worker logs with `WeaviateConnectionError`.

## Mitigation & Recovery Steps
1. **Restart Weaviate Deployment**:
   ```bash
   kubectl rollout restart deployment/weaviate
   ```
2. **Re-index Affected Workspace Documents**:
   ```bash
   python scripts/reprocess_workspace.py <WORKSPACE_UUID>
   ```

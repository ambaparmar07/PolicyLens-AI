#!/usr/bin/env bash
set -eo pipefail

DEPLOYMENT_NAME="policylens-api"
NAMESPACE="default"
NEW_COLOR="$1"

if [[ -z "$NEW_COLOR" ]]; then
  echo "Usage: $0 <blue|green>"
  exit 1
fi

echo "=================================================="
echo "Starting Blue/Green Deployment to: $NEW_COLOR"
echo "=================================================="

# 1. Apply Deployment for new color
kubectl apply -f deploy/kubernetes/api-deployment.yaml -n "$NAMESPACE"

# 2. Verify health of new deployment
echo "Verifying deployment health..."
python scripts/verify_deployment.py --base-url "http://localhost:8000"

# 3. Switch traffic
echo "Switching service selector to $NEW_COLOR..."
kubectl patch service policylens-api -p "{\"spec\":{\"selector\":{\"version\":\"$NEW_COLOR\"}}}" -n "$NAMESPACE"

echo "Blue/Green deployment completed successfully!"

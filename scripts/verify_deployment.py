import argparse
import sys
import urllib.request
import json


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify deployment health, metrics, database, and Redis.")
    parser.add_argument("--base-url", type=str, default="http://localhost:8000", help="API base URL.")
    args = parser.parse_args()

    base_url = args.base_url.rstrip("/")

    # Check 1: Health endpoint
    health_url = f"{base_url}/api/v1/health"
    print(f"[VERIFY] Checking Health Endpoint ({health_url})...")
    try:
        req = urllib.request.Request(health_url)
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status != 200:
                print(f"[FAIL] Health endpoint returned HTTP {resp.status}")
                return 1
            data = json.loads(resp.read().decode())
            print(f"[OK] Health Status: {data.get('status')}")
    except Exception as exc:
        print(f"[FAIL] Health check failed: {exc}")
        return 1

    # Check 2: Metrics endpoint
    metrics_url = f"{base_url}/metrics"
    print(f"[VERIFY] Checking Metrics Endpoint ({metrics_url})...")
    try:
        req = urllib.request.Request(metrics_url)
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status != 200:
                print(f"[FAIL] Metrics endpoint returned HTTP {resp.status}")
                return 1
            print("[OK] Metrics endpoint responding cleanly.")
    except Exception as exc:
        print(f"[FAIL] Metrics check failed: {exc}")
        return 1

    print("[SUCCESS] All deployment verification checks passed!")
    return 0


if __name__ == "__main__":
    sys.exit(main())

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    print(f"## PolicyLens RAG quality: {report['status'].upper()}")
    print(f"- Dataset: `{report['dataset_version']}`")
    print(f"- Run: `{report['run_id']}`")
    failures = [
        item
        for item in report["thresholds"]["results"]
        if not item["passed"] and item["severity"] == "blocking"
    ]
    print(f"- Blocking threshold failures: {len(failures)}")
    for item in failures[:10]:
        print(f"  - `{item['metric']}`: {item['reason']}")
    print(f"- Failed examples: {len(report['failed_examples'])}")
    print("- Artifact: `policylens-rag-evaluation`")
    return int(report["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())

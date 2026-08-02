import argparse
from pathlib import Path

from app.core.config import get_settings
from app.evaluation.dataset import validate_dataset


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate the PolicyLens golden dataset")
    parser.add_argument(
        "--dataset-path",
        type=Path,
        default=get_settings().eval_dataset_path,
    )
    args = parser.parse_args()
    result = validate_dataset(args.dataset_path)
    print(f"examples={result.example_count} sha256={result.dataset_hash}")
    if result.valid:
        print("Golden evaluation dataset is valid")
        return 0
    for error in result.errors:
        print(f"ERROR: {error}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

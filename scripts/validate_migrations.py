import sys
from pathlib import Path

# Add apps/api to path
sys.path.insert(0, str(Path(__file__).parents[1] / "apps" / "api"))

from alembic.config import Config
from alembic.script import ScriptDirectory


def main() -> int:
    alembic_cfg = Config("apps/api/alembic.ini")
    script = ScriptDirectory.from_config(alembic_cfg)

    heads = script.get_heads()
    print(f"[MIGRATION CHECK] Migration heads found: {heads}")

    if len(heads) > 1:
        print(f"[ERROR] Multiple Alembic migration heads detected! ({heads})")
        return 1

    print("[SUCCESS] Single migration head validated cleanly.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

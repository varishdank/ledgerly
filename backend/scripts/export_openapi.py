from __future__ import annotations

import json
import sys
from pathlib import Path

# Allow running as `python scripts/export_openapi.py` without PYTHONPATH set
# (CI does exactly that; it used to fail with ModuleNotFoundError: app).
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import create_app

OUTPUT = Path(__file__).resolve().parents[1] / "openapi.json"


def main() -> None:
    app = create_app()
    OUTPUT.write_text(json.dumps(app.openapi(), indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    main()
